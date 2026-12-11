import asyncio
import io
import re
import uuid
from functools import cache
from pathlib import Path
from typing import Protocol

from PIL import Image, ImageOps

from app.core.config import get_settings

MAX_BYTES = 8 * 1024 * 1024
MAX_SIDE = 1600
DEFAULT_ROOT = Path(__file__).resolve().parents[3] / "uploads"
_root: Path | None = None
# what save()/save_file() produce: folders of letters, digits, _ or -, then a uuid name; no dots, so no "..", "quotes." tricks
_URL = re.compile(r"/uploads/((?:[A-Za-z0-9_-]+/)+[0-9a-f]{32}\.(?:webp|pdf))")
CONTENT_TYPES = {".webp": "image/webp", ".pdf": "application/pdf"}


def upload_key(url: str) -> str | None:
    """The storage key of an upload URL this app made, or None for anything else."""
    m = _URL.fullmatch(url)
    return m.group(1) if m else None


def set_root(path: Path | None) -> None:  # tests point this at tmp_path
    global _root
    _root = path


class Storage(Protocol):
    async def save(self, data: bytes, prefix: str) -> str: ...
    async def save_file(self, data: bytes, prefix: str, ext: str) -> str: ...
    async def read(self, url: str) -> bytes | None: ...
    async def delete(self, url: str) -> None: ...


class LocalStorage:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()

    async def save(self, data: bytes, prefix: str) -> str:
        return await self.save_file(data, prefix, ".webp")

    async def save_file(self, data: bytes, prefix: str, ext: str) -> str:
        """Store generated (non-image) bytes such as PDFs; ext is chosen by code, never by the client."""
        folder = self.root / prefix
        folder.mkdir(parents=True, exist_ok=True)
        name = f"{uuid.uuid4().hex}{ext}"  # never the client's filename
        (folder / name).write_bytes(data)
        return f"/uploads/{prefix}/{name}"

    async def read(self, url: str) -> bytes | None:
        """Bytes of a stored upload, or None; only files under the storage root are ever read."""
        path = (self.root / url.removeprefix("/uploads/")).resolve()
        if not url.startswith("/uploads/") or not path.is_relative_to(self.root) or not path.is_file():
            return None
        return path.read_bytes()

    async def delete(self, url: str) -> None:
        path = (self.root / url.removeprefix("/uploads/")).resolve()
        if not url.startswith("/uploads/") or not path.is_relative_to(self.root):
            raise ValueError("url outside storage root")
        path.unlink(missing_ok=True)


class R2Storage:
    """Cloudflare R2 through its S3 API. boto3 is blocking, so every call runs in a worker thread."""

    def __init__(self, client, bucket: str):
        self.client, self.bucket = client, bucket

    async def save(self, data: bytes, prefix: str) -> str:
        return await self.save_file(data, prefix, ".webp")

    async def save_file(self, data: bytes, prefix: str, ext: str) -> str:
        key = f"{prefix}/{uuid.uuid4().hex}{ext}"
        await asyncio.to_thread(self.client.put_object, Bucket=self.bucket, Key=key, Body=data,
                                ContentType=CONTENT_TYPES[ext])
        return f"/uploads/{key}"

    async def read(self, url: str) -> bytes | None:
        from botocore.exceptions import ClientError
        if not (key := upload_key(url)):
            return None
        try:
            obj = await asyncio.to_thread(self.client.get_object, Bucket=self.bucket, Key=key)
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
                return None
            raise
        return await asyncio.to_thread(obj["Body"].read)

    async def delete(self, url: str) -> None:
        if not (key := upload_key(url)):
            raise ValueError("not an upload url")
        await asyncio.to_thread(self.client.delete_object, Bucket=self.bucket, Key=key)


@cache
def _r2_client(account_id: str, key_id: str, secret: str):
    import boto3
    return boto3.client("s3", endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
                        aws_access_key_id=key_id, aws_secret_access_key=secret, region_name="auto")


def get_storage() -> Storage:
    s = get_settings()
    r2 = [v.strip() for v in (s.r2_account_id, s.r2_access_key_id, s.r2_secret_access_key, s.r2_bucket)]
    if _root is None and all(r2):  # tests set a root: they never touch the bucket
        return R2Storage(_r2_client(*r2[:3]), r2[3])
    return LocalStorage(_root or DEFAULT_ROOT)


def validate_document(data: bytes) -> tuple[bytes, str]:
    """Supplier documents: an image (normalised to WebP) or a PDF kept as-is. Returns (bytes, extension)."""
    if len(data) > MAX_BYTES:
        raise ValueError("too_large")
    if data.startswith(b"%PDF-"):
        return data, ".pdf"
    try:
        return validate_and_process_image(data), ".webp"
    except ValueError:
        raise ValueError("bad_document") from None


def validate_and_process_image(data: bytes) -> bytes:
    if len(data) > MAX_BYTES:
        raise ValueError("too_large")
    if not (data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")) or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")):
        raise ValueError("bad_type")
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
        img.load()
    except (Image.DecompressionBombError, OSError, ValueError, SyntaxError):
        raise ValueError("bad_type") from None
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA" if img.mode in ("LA", "PA") or "transparency" in img.info else "RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    img.save(out, "WEBP", quality=80)
    return out.getvalue()
