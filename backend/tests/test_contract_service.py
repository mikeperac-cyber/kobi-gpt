from datetime import date

import pytest

from app.models.contract import TermsOut
from app.services import contract_service as cs

TODAY = date(2026, 12, 10)
COMPANY = {"_id": "c1", "name": "Bozkurt Gıda", "city": "Gaziantep"}
LEAD = {"_id": "l1", "company_name": "Müller GmbH", "country": "DE"}
PRODUCT = {"_id": "p1", "name_tr": "Antep fıstığı", "hs_code_confirmed": "080251"}
QUOTE = {"_id": "q1", "quantity": 1234.0, "unit": "kg", "unit_price": 3.333, "currency": "EUR", "incoterm": "FOB",
         "payment_terms": "advance_30_70", "valid_until": "2026-12-31", "status": "sent"}


def sales(**over):
    f = cs.fields_from_records("sales_contract", COMPANY, LEAD, QUOTE, PRODUCT, TODAY)
    return {**f, "incoterm_place": "Mersin", "delivery_weeks": 6, **over}


def failing(checks):
    return [(c["code"], c["field"]) for c in checks if not c["ok"]]


def test_fields_from_quote_total_to_the_cent():
    f = cs.fields_from_records("sales_contract", COMPANY, LEAD, QUOTE, PRODUCT, TODAY)
    assert f["total"] == 4112.92 and f["hs_code"] == "080251" and f["seller_name"] == "Bozkurt Gıda" and f["buyer_name"] == "Müller GmbH"
    assert f["governing_law"] == "cisg_tr" and f["forum"] == "istac" and f["contract_date"] == "2026-12-10"
    assert f["incoterm"] == "FOB" and f["payment_terms"] == "advance_30_70" and "price_floor" not in f
    nda = cs.fields_from_records("nda", COMPANY, LEAD, None, None, TODAY)
    assert nda["term_years"] == 2 and set(nda) == set(cs.load_templates()["nda"]["fields"])


def test_clean_terms_drops_numbers_not_in_notes():
    out = TermsOut(delivery_weeks=8, term_years=3, payment_terms="lc", purpose="2 yıllık iş birliği")
    assert cs.clean_terms(out, "teslim 6 hafta, akreditif") == {"payment_terms": "lc"}
    assert cs.clean_terms(TermsOut(delivery_weeks=6), "teslim 6 hafta") == {"delivery_weeks": 6}


def test_clean_terms_keeps_place_in_notes():
    assert cs.clean_terms(TermsOut(incoterm="FOB", incoterm_place="Mersin"), "FOB MERSİN limanı") == {"incoterm": "FOB", "incoterm_place": "Mersin"}
    assert cs.clean_terms(TermsOut(incoterm_place="Hamburg"), "FOB Mersin") == {}


def test_all_pass_for_clean_quote():
    checks = cs.check("sales_contract", sales(), COMPANY, LEAD, QUOTE, TODAY)
    assert failing(checks) == [] and cs.passed(checks)
    nda = cs.check("nda", cs.fields_from_records("nda", COMPANY, LEAD, None, None, TODAY), COMPANY, LEAD, None, TODAY)
    assert failing(nda) == []


@pytest.mark.parametrize("over,quote,expected", [
    ({"hs_code": ""}, QUOTE, ("required", "hs_code")),
    ({"total": 4112.93}, QUOTE, ("total_matches", None)),
    ({}, {**QUOTE, "valid_until": "2026-12-09"}, ("quote_valid", None)),
    ({"buyer_name": "Müller AG"}, QUOTE, ("buyer_matches", None)),
    ({"delivery_weeks": 60}, QUOTE, ("delivery_range", None)),
    ({"incoterm": "XYZ"}, QUOTE, ("incoterm_known", None)),
    ({"delivery_weeks": None}, QUOTE, ("required", "delivery_weeks")),
])
def test_check_flags_each_failure(over, quote, expected):
    checks = cs.check("sales_contract", sales(**over), COMPANY, LEAD, quote, TODAY)
    assert expected in failing(checks) and not cs.passed(checks)


def test_float_total_does_not_drift():
    q = {**QUOTE, "quantity": 3, "unit_price": 7.1}
    f = {**cs.fields_from_records("sales_contract", COMPANY, LEAD, q, PRODUCT, TODAY), "incoterm_place": "Mersin", "delivery_weeks": 6}
    assert f["total"] == 21.3 and cs.passed(cs.check("sales_contract", f, COMPANY, LEAD, q, TODAY))
