"""Excel/CSV import of receivables and payables: tolerant parsing of amounts, dates and headers."""
import re
from datetime import date, datetime
from io import BytesIO

from openpyxl import load_workbook
from pydantic import ValidationError

from app.core.csvutil import parse_csv
from app.core.text import tr_fold
from app.models.cash import MoneyItemIn

MAX_ROWS = 2000
MAX_EMPTY_RUN = 1000  # a sheet's declared size can be a million rows; stop after this many blank ones in a row
FIELDS = ("counterparty", "amount", "currency", "due_date", "issue_date", "invoice_no", "description")
ALIASES = {
    "counterparty": "cari, cari adı, müşteri, tedarikçi, firma, unvan, customer, supplier, company",
    "amount": "tutar, toplam, genel toplam, kalan, amount, total",
    "currency": "para birimi, döviz, currency",
    "due_date": "vade, vade tarihi, son ödeme, due date",
    "issue_date": "tarih, fatura tarihi, düzenleme tarihi, invoice date, date",
    "invoice_no": "fatura no, belge no, invoice no, number",
    "description": "açıklama, description",
}
_NOISE = re.compile(r"tl|try|eur|usd|[₺€$\s]", re.I)
_CURRENCY = {"TL": "TRY", "TRY": "TRY", "₺": "TRY", "EUR": "EUR", "EURO": "EUR", "€": "EUR", "USD": "USD", "$": "USD"}
_REASONS = {"counterparty": "no_counterparty", "amount": "bad_amount", "currency": "bad_currency",
            "due_date": "bad_due_date", "issue_date": "bad_issue_date"}


def parse_amount(s: str) -> float | None:
    s = _NOISE.sub("", s or "")
    if not s or s[0] in "+-":
        return None
    seps = [c for c in s if c in ".,"]
    if "." in s and "," in s:
        dec = s[max(s.rfind("."), s.rfind(",")):][0]
        s = s.replace("," if dec == "." else ".", "").replace(dec, ".")
    elif seps:
        parts = s.split(seps[0])
        first = parts[0]
        # thousands marks only if the first group is 1-3 digits without a leading 0 and the rest are exactly 3 digits
        grouped = (1 <= len(first) <= 3 and not first.startswith("0") and all(len(p) == 3 for p in parts[1:]))
        if grouped:
            s = "".join(parts)
        elif len(seps) > 1 or (first != "0" and len(parts[1]) > 2):  # several marks or >2 decimals: ambiguous
            return None
        else:
            s = ".".join(parts)
    if not re.fullmatch(r"\d+(\.\d+)?", s):
        return None
    return float(s)  # 0.0 means "already paid": the caller skips it


def parse_date(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = (v or "").strip()
    s = re.split(r"[ T]", s, maxsplit=1)[0]
    for f in ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def parse_currency(s: str, default: str) -> str | None:
    s = (s or "").strip().upper()
    return default if not s else _CURRENCY.get(s)


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float):
        return f"{v:.2f}"  # two decimals can never be mistaken for a thousands group
    return str(v).strip()


def _xlsx(data: bytes) -> tuple[list[str], list[dict]]:
    try:
        wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
    except Exception as e:  # not a real workbook (corrupt, renamed file, ...)
        raise ValueError("bad_file") from e
    try:
        it = wb.worksheets[0].iter_rows(values_only=True)
        head = [_cell(h) for h in next(it, ())]
        headers = [h for h in head if h]
        rows, empty = [], 0
        for r in it:
            row = {h: _cell(v) for h, v in zip(head, r) if h}
            if not any(row.values()):
                empty += 1
                if empty >= MAX_EMPTY_RUN:
                    break
                continue
            empty = 0
            rows.append(row)
            if len(rows) > MAX_ROWS:
                break
        return headers, rows
    finally:
        wb.close()


def read_table(filename: str, data: bytes) -> tuple[list[str], list[dict]]:
    headers, rows = _xlsx(data) if filename.lower().endswith(".xlsx") else parse_csv(data)
    rows = [r for r in rows if any(r.values())]
    if len(rows) > MAX_ROWS:
        raise ValueError("too_many_rows")
    return headers, rows


def guess_mapping(headers: list[str]) -> dict[str, str | None]:
    folded = {h: tr_fold(h.strip()) for h in headers}
    out, used = {}, set()
    for f in FIELDS:
        names = {tr_fold(a.strip()) for a in ALIASES[f].split(",")}
        hit = next((h for h, k in folded.items() if k in names and h not in used), None)
        out[f] = hit
        used.add(hit)
    return out


def parse_row(row: dict, mapping: dict, kind: str, default_currency: str) -> tuple[dict | None, str | None]:
    """One row -> (fields for a money item, None) or (None, reason code)."""
    g = {f: row.get(mapping.get(f) or "", "") for f in FIELDS}
    cur = parse_currency(g["currency"], default_currency)
    due, issued = parse_date(g["due_date"]), parse_date(g["issue_date"])
    bad = {"amount": parse_amount(g["amount"]) is None, "currency": cur is None, "due_date": due is None,
           "issue_date": bool(g["issue_date"].strip()) and issued is None}
    if not g["counterparty"].strip():
        return None, "no_counterparty"
    if len(g["counterparty"].strip()) > 200:
        return None, "counterparty_too_long"
    if parse_amount(g["amount"]) == 0:
        return None, "zero_amount"
    for f, is_bad in bad.items():
        if is_bad:
            return None, _REASONS[f]
    try:  # reuse the manual-entry bounds (amount <= 1e9, field lengths)
        m = MoneyItemIn(kind=kind, counterparty=g["counterparty"].strip(), amount=round(parse_amount(g["amount"]), 2),
                        currency=cur, due_date=due, issue_date=issued, invoice_no=g["invoice_no"].strip() or None,
                        description=g["description"].strip())
    except ValidationError as e:
        return None, _REASONS.get(e.errors()[0]["loc"][0], "invalid_row")
    return {k: v.isoformat() if isinstance(v, date) else v for k, v in m.model_dump().items()}, None
