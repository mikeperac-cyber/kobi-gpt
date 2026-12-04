"""Postgres document store exposing the subset of the Motor collection API the app uses.

One `(id text primary key, doc jsonb)` table per collection. Postgres only narrows
candidate rows (`prefilter`, always a superset of the true matches); filtering, update
operators, sort and projection run in Python via `app.core.docstore`.
"""
import asyncio
import json
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg
from asyncpg.exceptions import DuplicateTableError, UniqueViolationError
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.core.docstore import (apply_update, decode, encode, matches, normalize_sort, project,
                               sort_docs, upsert_seed)

_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
_FIELD = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


# --- connection helpers ----------------------------------------------------

def normalize_dsn(url: str) -> str:
    parts = urlsplit(url)
    scheme = "postgresql" if parts.scheme == "postgres" else parts.scheme
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != "channel_binding"])
    return urlunsplit((scheme, parts.netloc, parts.path, query, parts.fragment))


def pool_kwargs() -> dict:
    # statement_cache_size=0: Neon's PgBouncer pooled endpoint cannot keep prepared statements.
    return {"min_size": 0, "max_size": 5, "max_inactive_connection_lifetime": 60,
            "statement_cache_size": 0, "command_timeout": 30}


def _json_encode(value: Any) -> str:
    # Prefilter args are already-serialized JSON strings; documents are always dicts.
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


async def _init_conn(conn) -> None:
    await conn.set_type_codec("jsonb", schema="pg_catalog", encoder=_json_encode, decoder=json.loads)


def id_text(value: Any) -> str:
    return str(value)  # str(ObjectId) is its 24-char hex


def prefilter(flt: dict) -> tuple[str, list]:
    """SQL WHERE text + args that narrow candidates. Always a superset of the true matches."""
    conds: list[str] = []
    args: list = []
    for key, cond in flt.items():
        if key == "_id":
            if isinstance(cond, dict):
                if set(cond) == {"$in"} and isinstance(cond["$in"], (list, tuple)):
                    args.append([id_text(v) for v in cond["$in"]])
                    conds.append(f"id = ANY(${len(args)}::text[])")
            elif cond is not None:
                args.append(id_text(cond))
                conds.append(f"id = ${len(args)}")
        elif isinstance(cond, str) and _FIELD.fullmatch(key):
            args.append(json.dumps(encode(cond)))
            conds.append(f"doc->'{key}' @> ${len(args)}::jsonb")
    return (" AND ".join(conds) or "TRUE"), args


def changed(a: Any, b: Any) -> bool:
    """Type-strict inequality of two encoded docs (plain `!=` treats True == 1 == 1.0)."""
    return json.dumps(a, sort_keys=True) != json.dumps(b, sort_keys=True)


def _dup(e: UniqueViolationError) -> DuplicateKeyError:
    return DuplicateKeyError(str(e))


# --- results ---------------------------------------------------------------

@dataclass
class InsertOneResult:
    inserted_id: Any


@dataclass
class InsertManyResult:
    inserted_ids: list


@dataclass
class UpdateResult:
    matched_count: int
    modified_count: int
    upserted_id: Any = None


@dataclass
class DeleteResult:
    deleted_count: int


# --- database --------------------------------------------------------------

class PgDatabase:
    def __init__(self, dsn: str):
        self._dsn = dsn
        self._pool: asyncpg.Pool | None = None
        self._pool_lock = asyncio.Lock()
        self._collections: dict[str, "PgCollection"] = {}

    def __getitem__(self, name: str) -> "PgCollection":
        if name not in self._collections:
            if not _NAME.fullmatch(name):
                raise ValueError(f"Invalid collection name: {name!r}")
            self._collections[name] = PgCollection(self, name)
        return self._collections[name]

    def __getattr__(self, name: str) -> "PgCollection":
        if name.startswith("_"):  # keep copy/pickle/hasattr probes on the normal protocol
            raise AttributeError(name)
        return self[name]

    async def pool(self) -> asyncpg.Pool:
        if self._pool is None:
            async with self._pool_lock:
                if self._pool is None:
                    self._pool = await asyncpg.create_pool(normalize_dsn(self._dsn), init=_init_conn, **pool_kwargs())
        return self._pool

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    async def truncate_all(self) -> None:
        """Empty every table in the current schema. For tests only."""
        pool = await self.pool()
        names = await pool.fetch("SELECT tablename FROM pg_tables WHERE schemaname = current_schema()")
        if names:
            await pool.execute("TRUNCATE " + ", ".join('"%s"' % r["tablename"] for r in names))


# --- collection ------------------------------------------------------------

class PgCollection:
    def __init__(self, db: PgDatabase, name: str):
        self._db, self._name = db, name
        self._t = f'"{name}"'
        self._ready = False
        self._ready_lock = asyncio.Lock()

    async def _ddl(self, sql: str) -> None:
        """Run idempotent DDL, tolerating a concurrent process creating the same object."""
        pool = await self._db.pool()
        try:
            await pool.execute(sql)
        except DuplicateTableError:
            pass
        except UniqueViolationError as e:  # IF NOT EXISTS race surfaces as a pg_catalog unique violation
            if not (e.constraint_name or "").startswith("pg_"):
                raise

    async def _pool(self) -> asyncpg.Pool:
        if not self._ready:
            async with self._ready_lock:
                if not self._ready:
                    await self._ddl(f"CREATE TABLE IF NOT EXISTS {self._t} (id text PRIMARY KEY, doc jsonb NOT NULL)")
                    self._ready = True
        return await self._db.pool()

    # reads

    async def _read(self, flt: dict | None) -> list[dict]:
        flt = flt or {}
        sql, args = prefilter(flt)
        rows = await (await self._pool()).fetch(f"SELECT doc FROM {self._t} WHERE {sql}", *args)
        docs = [decode(r["doc"]) for r in rows]
        return [d for d in docs if matches(d, flt)] if flt else docs

    def find(self, filter: dict | None = None, projection: dict | None = None) -> "PgCursor":
        return PgCursor(self, filter or {}, projection)

    async def find_one(self, filter: dict | None = None, projection: dict | None = None, sort=None) -> dict | None:
        cur = self.find(filter, projection).limit(1)
        if sort:
            cur.sort(sort)
        docs = await cur.to_list(None)
        return docs[0] if docs else None

    async def count_documents(self, filter: dict | None = None) -> int:
        if not filter:
            return await (await self._pool()).fetchval(f"SELECT count(*) FROM {self._t}")
        return len(await self._read(filter))

    # inserts

    async def insert_one(self, doc: dict) -> InsertOneResult:
        doc.setdefault("_id", ObjectId())
        try:
            await (await self._pool()).execute(
                f"INSERT INTO {self._t} (id, doc) VALUES ($1, $2)", id_text(doc["_id"]), encode(doc))
        except UniqueViolationError as e:
            raise _dup(e) from e
        return InsertOneResult(doc["_id"])

    async def insert_many(self, docs: list[dict]) -> InsertManyResult:
        for d in docs:
            d.setdefault("_id", ObjectId())
        pool = await self._pool()
        try:
            async with pool.acquire() as conn, conn.transaction():
                await conn.executemany(f"INSERT INTO {self._t} (id, doc) VALUES ($1, $2)",
                                       [(id_text(d["_id"]), encode(d)) for d in docs])
        except UniqueViolationError as e:
            raise _dup(e) from e
        return InsertManyResult([d["_id"] for d in docs])

    # writes: lock candidate rows in id order (no deadlocks), match in Python on the fresh row version

    async def _modify(self, flt: dict, make, make_new, many: bool, upsert: bool, retry: bool = True) -> UpdateResult:
        sql, args = prefilter(flt)
        pool = await self._pool()
        try:
            async with pool.acquire() as conn, conn.transaction():
                rows = await conn.fetch(f"SELECT id, doc FROM {self._t} WHERE {sql} ORDER BY id FOR UPDATE", *args)
                hits = [(r["id"], r["doc"], decode(r["doc"])) for r in rows]
                hits = [h for h in hits if matches(h[2], flt)]
                if not hits and upsert:
                    new = make_new()
                    await conn.execute(f"INSERT INTO {self._t} (id, doc) VALUES ($1, $2)",
                                       id_text(new["_id"]), encode(new))
                    return UpdateResult(0, 0, new["_id"])
                modified = 0
                for id_, raw, dec in hits[: None if many else 1]:
                    enc = encode(make(dec))
                    if changed(enc, raw):
                        await conn.execute(f"UPDATE {self._t} SET doc = $2 WHERE id = $1", id_, enc)
                        modified += 1
                return UpdateResult(len(hits) if many else min(len(hits), 1), modified)
        except UniqueViolationError as e:
            if upsert and retry:  # a concurrent upsert won; redo as a plain update of its row
                return await self._modify(flt, make, make_new, many, upsert, retry=False)
            raise _dup(e) from e

    def _updater(self, flt: dict, update: dict):
        def make_new():
            new = apply_update(upsert_seed(flt), update, flt, insert=True)
            return {"_id": new.pop("_id", None) or ObjectId(), **new}
        return (lambda d: apply_update(d, update, flt, insert=False)), make_new

    async def update_one(self, filter: dict, update: dict, upsert: bool = False) -> UpdateResult:
        make, make_new = self._updater(filter, update)
        return await self._modify(filter, make, make_new, False, upsert)

    async def update_many(self, filter: dict, update: dict, upsert: bool = False) -> UpdateResult:
        make, make_new = self._updater(filter, update)
        return await self._modify(filter, make, make_new, True, upsert)

    async def replace_one(self, filter: dict, replacement: dict, upsert: bool = False) -> UpdateResult:
        body = {k: v for k, v in replacement.items() if k != "_id"}
        fid = filter.get("_id")
        return await self._modify(
            filter, lambda d: {"_id": d["_id"], **body},
            lambda: {"_id": fid if fid is not None and not isinstance(fid, dict) else ObjectId(), **body},
            False, upsert)

    async def _delete(self, flt: dict, many: bool) -> DeleteResult:
        sql, args = prefilter(flt)
        pool = await self._pool()
        async with pool.acquire() as conn, conn.transaction():
            rows = await conn.fetch(f"SELECT id, doc FROM {self._t} WHERE {sql} ORDER BY id FOR UPDATE", *args)
            ids = [r["id"] for r in rows if matches(decode(r["doc"]), flt)]
            ids = ids if many else ids[:1]
            if ids:
                await conn.execute(f"DELETE FROM {self._t} WHERE id = ANY($1::text[])", ids)
            return DeleteResult(len(ids))

    async def delete_one(self, filter: dict) -> DeleteResult:
        return await self._delete(filter, False)

    async def delete_many(self, filter: dict) -> DeleteResult:
        return await self._delete(filter, True)

    async def create_index(self, keys, unique: bool = False, **_) -> str:
        fields = [keys] if isinstance(keys, str) else [k for k, _d in keys]
        for f in fields:
            if not _FIELD.fullmatch(f):
                raise ValueError(f"Unsupported index field: {f!r}")
        name = f"{self._name}__{'__'.join(fields)}" + ("__uq" if unique else "")
        if not unique:
            # shortcut: non-unique indexes are no-ops; tables are MVP-sized, add expression indexes if a query gets slow
            return name
        await self._pool()
        cols = ", ".join(f"(doc->>'{f}')" for f in fields)
        await self._ddl(f'CREATE UNIQUE INDEX IF NOT EXISTS "{name}" ON {self._t} ({cols})')
        return name


class PgCursor:
    def __init__(self, coll: PgCollection, flt: dict, projection: dict | None):
        self._coll, self._flt, self._proj = coll, flt, projection
        self._sort: list[tuple[str, int]] = []
        self._skip = 0
        self._limit = 0

    def sort(self, key_or_list, direction=None) -> "PgCursor":
        self._sort = normalize_sort(key_or_list, direction)
        return self

    def skip(self, n: int) -> "PgCursor":
        self._skip = n
        return self

    def limit(self, n: int) -> "PgCursor":
        self._limit = n
        return self

    async def to_list(self, length: int | None = None) -> list[dict]:
        docs = await self._coll._read(self._flt)
        if self._sort:
            docs = sort_docs(docs, self._sort)
        docs = docs[self._skip:]
        if self._limit:
            docs = docs[: self._limit]
        if length is not None:
            docs = docs[:length]
        return [project(d, self._proj) for d in docs]

    async def __aiter__(self):
        for d in await self.to_list(None):
            yield d
