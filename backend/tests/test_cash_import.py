import asyncio
import io
from datetime import date, datetime

import openpyxl

from app.services.cash_import import guess_mapping, parse_amount, parse_currency, parse_date, read_table

MAP = {"counterparty": "Müşteri", "amount": "Tutar", "due_date": "Vade"}


def test_parse_amount_formats():
    for s, v in [("1.234,56", 1234.56), ("1,234.56", 1234.56), ("1.500", 1500.0), ("1500,5", 1500.5),
                 ("12.50", 12.5), ("₺ 2.000", 2000.0), ("1.234.567", 1234567.0), ("100 TL", 100.0),
                 ("0.500", 0.5), ("0,500", 0.5), ("1.234", 1234.0), ("1,500", 1500.0), ("1,5", 1.5),
                 ("1.234.567,89", 1234567.89)]:
        assert parse_amount(s) == v, s
    assert parse_amount("abc") is None and parse_amount("-5") is None and parse_amount("") is None
    assert parse_amount("0") == 0.0 and parse_amount("0,00") == 0.0 and parse_amount("1.2.3") is None
    assert parse_amount("1234.567") is None and parse_amount("1.2345") is None


def test_parse_date_formats():
    d = date(2027, 1, 15)
    assert parse_date("15.01.2027") == parse_date("15/01/2027") == parse_date("2027-01-15") == d
    assert parse_date(datetime(2027, 1, 15)) == d and parse_date(d) == d
    assert parse_date("31.02.2027") is None and parse_date("") is None


def test_parse_currency():
    assert parse_currency("tl", "EUR") == "TRY" and parse_currency("€", "TRY") == "EUR"
    assert parse_currency("", "USD") == "USD" and parse_currency("GBP", "TRY") is None


def test_guess_mapping_turkish_headers():
    m = guess_mapping(["Fatura No", "Cari Adı", "Vade Tarihi", "Tutar", "Para Birimi"])
    assert m["invoice_no"] == "Fatura No" and m["counterparty"] == "Cari Adı" and m["due_date"] == "Vade Tarihi"
    assert m["amount"] == "Tutar" and m["currency"] == "Para Birimi" and m["issue_date"] is None


def test_read_table_limits_and_xlsx_headers():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append([None, 5, " Tutar "])
    ws.append([None, None, None])
    ws.append(["a", "b", "1"])
    buf = io.BytesIO()
    wb.save(buf)
    headers, rows = read_table("x.xlsx", buf.getvalue())
    assert headers == ["5", "Tutar"] and len(rows) == 1  # empty header dropped, empty row skipped
    big = ("a\n" + "1\n" * 2001).encode()
    try:
        read_table("x.csv", big)
        assert False
    except ValueError as e:
        assert str(e) == "too_many_rows"


def _prev(c, name, data):
    return c.post("/api/cash/import/preview", files={"file": (name, io.BytesIO(data), "application/octet-stream")})


def _body(fid, **over):
    return {"file_id": fid, "kind": "receivable", "mapping": MAP, "default_currency": "TRY", **over}


CSV = "Müşteri;Tutar;Vade\nÖzdemir Tekstil;1.234,50;15.01.2027\nİpek Gıda;800;20.01.2027\n".encode("cp1254")


async def test_import_csv_cp1254_semicolon(producer):
    c = (await producer("Ali"))["client"]
    r = await _prev(c, "a.csv", CSV)
    assert r.status_code == 200
    p = r.json()
    assert p["total"] == 2 and p["headers"] == ["Müşteri", "Tutar", "Vade"] and len(p["rows"]) == 2
    assert p["mapping"]["counterparty"] == "Müşteri" and p["mapping"]["amount"] == "Tutar"
    r = await c.post("/api/cash/import", json=_body(p["file_id"]))
    assert r.status_code == 200 and r.json() == {"imported": 2, "skipped_duplicates": 0, "skipped_zero": 0}
    items = (await c.get("/api/cash/items")).json()
    assert [i["amount"] for i in items] == [1234.5, 800.0] and items[0]["source"] == "import"
    # imported items are editable (version counter present)
    r = await c.patch(f"/api/cash/items/{items[0]['id']}", json={"cancelled": True})
    assert r.status_code == 200
    assert (await c.post("/api/cash/import", json=_body(p["file_id"]))).status_code == 404  # consumed


async def test_import_xlsx(producer):
    c = (await producer("Ali"))["client"]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Tedarikçi", "Toplam", "Vade", "Para Birimi"])
    ws.append(["Acme", 250.5, datetime(2027, 2, 1), "EUR"])
    ws.append(["Beta", "1.000,00 TL", "03.02.2027", ""])
    buf = io.BytesIO()
    wb.save(buf)
    p = (await _prev(c, "a.xlsx", buf.getvalue())).json()
    m = p["mapping"]
    assert m["counterparty"] == "Tedarikçi" and m["currency"] == "Para Birimi"
    r = await c.post("/api/cash/import", json=_body(p["file_id"], kind="payable", mapping=m))
    assert r.json()["imported"] == 2
    items = (await c.get("/api/cash/items?kind=payable")).json()
    assert [(i["due_date"], i["currency"], i["amount"]) for i in items] == [("2027-02-01", "EUR", 250.5),
                                                                            ("2027-02-03", "TRY", 1000.0)]


async def test_import_all_or_nothing(producer):
    c = (await producer("Ali"))["client"]
    data = "Müşteri;Tutar;Vade\nA;100;15.01.2027\nB;x;15.01.2027\n;5;15.01.2027\nC;5;99.99.2027\n".encode()
    fid = (await _prev(c, "a.csv", data)).json()["file_id"]
    r = await c.post("/api/cash/import", json=_body(fid))
    d = r.json()["detail"]
    assert r.status_code == 422 and d["code"] == "import_rows_invalid" and d["message_key"] == "errors.import_rows_invalid"
    assert d["rows"] == [{"row": 3, "reason": "bad_amount"}, {"row": 4, "reason": "no_counterparty"},
                         {"row": 5, "reason": "bad_due_date"}]
    assert (await c.get("/api/cash/items")).json() == []


async def test_reimport_skips_duplicates(producer):
    c = (await producer("Ali"))["client"]
    data = ("Fatura No;Müşteri;Tutar;Vade\nF1;Özdemir;100;15.01.2027\nF2;İpek;200;15.01.2027\n"
            "F2;IPEK;200;15.01.2027\n;X;5;15.01.2027\n;X;5;15.01.2027\n").encode()
    mp = MAP | {"invoice_no": "Fatura No"}
    # an exact repeat of an invoice row is skipped; two identical invoice-less rows are both real
    for imported, skipped in [(4, 1), (0, 5)]:
        p = (await _prev(c, "a.csv", data)).json()
        r = await c.post("/api/cash/import", json=_body(p["file_id"], mapping=mp))
        assert r.json() == {"imported": imported, "skipped_duplicates": skipped, "skipped_zero": 0}


async def test_import_validation_and_limits(producer):
    c = (await producer("Ali"))["client"]
    fid = (await _prev(c, "a.csv", CSV)).json()["file_id"]
    r = await c.post("/api/cash/import", json=_body(fid, mapping={"counterparty": "Müşteri", "amount": "Tutar"}))
    assert r.status_code == 422
    r = await c.post("/api/cash/import", json=_body(fid, mapping=MAP | {"amount": "Yok"}))
    assert r.status_code == 422 and r.json()["detail"]["code"] == "validation_error"
    r = await c.post("/api/cash/import", json=_body(fid, default_currency="GBP"))
    assert r.status_code == 422
    assert (await _prev(c, "a.csv", b"x" * (2 * 1024 * 1024 + 1))).json()["detail"]["code"] == "file_too_large"
    r = await _prev(c, "a.csv", ("a\n" + "1\n" * 2001).encode())
    assert r.status_code == 422 and r.json()["detail"]["code"] == "too_many_rows"
    other = (await producer("Veli"))["client"]
    assert (await other.post("/api/cash/import", json=_body(fid))).status_code == 404


async def test_dedup_scoped_by_kind(producer):
    c = (await producer("Ali"))["client"]
    data = "Fatura No;Müşteri;Tutar;Vade\nF1;Özdemir;100;15.01.2027\n".encode()
    mp = MAP | {"invoice_no": "Fatura No"}
    for kind, imported in [("receivable", 1), ("payable", 1), ("payable", 0)]:
        p = (await _prev(c, "a.csv", data)).json()
        r = await c.post("/api/cash/import", json=_body(p["file_id"], kind=kind, mapping=mp))
        assert r.json()["imported"] == imported, kind


async def test_instalments_of_one_invoice_all_import(producer):
    c = (await producer("Ali"))["client"]
    data = ("Fatura No;Müşteri;Tutar;Vade\nF1;Özdemir;100;15.01.2027\nF1;Özdemir;100;15.02.2027\n"
            "F1;Özdemir;100;15.03.2027\n").encode()
    mp = MAP | {"invoice_no": "Fatura No"}
    for imported in (3, 0):
        p = (await _prev(c, "a.csv", data)).json()
        r = await c.post("/api/cash/import", json=_body(p["file_id"], mapping=mp))
        assert r.json()["imported"] == imported
    assert len((await c.get("/api/cash/items")).json()) == 3


async def test_invoiceless_reimport_imports_nothing_but_repeats_in_one_file_import(producer):
    c = (await producer("Ali"))["client"]
    twice = "Müşteri;Tutar;Vade\nİpek;50;15.01.2027\nİpek;50;15.01.2027\n".encode()
    for csv, imported in [(twice, 2), (twice, 0), (CSV, 2), (CSV, 0)]:
        p = (await _prev(c, "a.csv", csv)).json()
        assert (await c.post("/api/cash/import", json=_body(p["file_id"]))).json()["imported"] == imported


async def test_zero_amount_rows_are_skipped_not_rejected(producer):
    c = (await producer("Ali"))["client"]
    data = "Müşteri;Tutar;Vade\nA;0;15.01.2027\nB;0,00;15.01.2027\nC;70;15.01.2027\n".encode()
    p = (await _prev(c, "a.csv", data)).json()
    r = await c.post("/api/cash/import", json=_body(p["file_id"]))
    assert r.status_code == 200 and r.json() == {"imported": 1, "skipped_duplicates": 0, "skipped_zero": 2}
    bad = "Müşteri;Tutar;Vade\nA;-5;15.01.2027\nB;abc;15.01.2027\n".encode()
    p = (await _prev(c, "a.csv", bad)).json()
    r = await c.post("/api/cash/import", json=_body(p["file_id"]))
    assert r.status_code == 422 and [x["reason"] for x in r.json()["detail"]["rows"]] == ["bad_amount", "bad_amount"]


async def test_long_counterparty_has_its_own_reason(producer):
    c = (await producer("Ali"))["client"]
    data = f"Müşteri;Tutar;Vade\n{'A' * 201};5;15.01.2027\n;5;15.01.2027\n".encode()
    p = (await _prev(c, "a.csv", data)).json()
    r = await c.post("/api/cash/import", json=_body(p["file_id"]))
    assert [x["reason"] for x in r.json()["detail"]["rows"]] == ["counterparty_too_long", "no_counterparty"]


async def test_second_confirm_of_same_file_imports_nothing(producer, monkeypatch):
    from app.routers import cash

    real = cash._create

    async def slow(*a, **k):  # lets the two confirms interleave
        await asyncio.sleep(0.01)
        return await real(*a, **k)

    monkeypatch.setattr(cash, "_create", slow)
    c = (await producer("Ali"))["client"]
    p = (await _prev(c, "a.csv", CSV)).json()
    first, second = await asyncio.gather(c.post("/api/cash/import", json=_body(p["file_id"])),
                                         c.post("/api/cash/import", json=_body(p["file_id"])))
    assert sorted([first.status_code, second.status_code]) == [200, 404]
    assert len((await c.get("/api/cash/items")).json()) == 2


def test_xlsx_stops_scanning_after_a_long_run_of_empty_rows():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Müşteri", "Tutar"])
    ws.append(["a", "1"])
    ws.cell(row=5000, column=1, value="stray")  # 4000 empty rows later: past the scan limit
    buf = io.BytesIO()
    wb.save(buf)
    headers, rows = read_table("x.xlsx", buf.getvalue())
    assert headers == ["Müşteri", "Tutar"] and rows == [{"Müşteri": "a", "Tutar": "1"}]
