import io
from datetime import date

from pypdf import PdfReader

from app.services import contract_service as cs
from app.services.pdf_service import contract_pdf
from tests.test_contract_service import COMPANY, LEAD, PRODUCT, QUOTE

TODAY = date(2026, 12, 10)


def text(pdf: bytes) -> str:
    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)


def sales(**over):
    return {**cs.fields_from_records("sales_contract", COMPANY, LEAD, QUOTE, PRODUCT, TODAY), "incoterm_place": "Mersin", "delivery_weeks": 6, **over}


def render(kind="sales_contract", fields=None, langs=("tr", "en"), final=False, reviewed=False):
    return " ".join(text(contract_pdf(cs.load_templates()[kind], fields or sales(), langs, final, reviewed)).split())  # ignore line wraps


def test_draft_header_and_unreviewed_note():
    t = render()
    assert "TASLAK — imzalamadan önce kontrol edin" in t and "DRAFT — check before signing" in t
    assert "Şablon henüz hukukçu tarafından onaylanmadı." in t and "This template has not yet been reviewed by a lawyer." in t
    assert "4.112,92 EUR" in t and "4,112.92 EUR" in t and "3,333 EUR" in t  # amounts per language, unit price not rounded
    assert "FOB Mersin" in t and "%30" in t


def test_final_reviewed_has_neither():
    t = render(final=True, reviewed=True)
    assert "TASLAK" not in t and "DRAFT" not in t and "hukukçu" not in t and "lawyer" not in t


def test_de_buyer_gets_german_text():
    t = render(langs=("tr", "de"))
    assert "ENTWURF — vor der Unterschrift prüfen" in t and "Diese Vorlage wurde noch nicht anwaltlich geprüft." in t
    assert "Exportkaufvertrag" in t and "Export Sales Contract" not in t


def test_fields_escaped():
    t = render(fields=sales(buyer_name="A & <B>"))
    assert "A & <B>" in t


def test_nda_empty_purpose_uses_default():
    t = render("nda", cs.fields_from_records("nda", COMPANY, LEAD, None, None, TODAY))
    assert "Karşılıklı Gizlilik Sözleşmesi" in t and "2 yıl" in t and "olası bir tedarik" in t


def test_country_names_units_and_turkish_law_text():
    t = render(fields=sales(unit="adet"), langs=("tr", "de"))
    assert "Almanya merkezli" in t and "Sitz in Deutschland" in t and "Stk." in t
    t = render("nda", {**cs.fields_from_records("nda", COMPANY, LEAD, None, None, TODAY)})
    assert "CISG) uygulanmaz" in t


def test_delivery_counts_from_payment():
    t = render()
    assert "avans ödemenin alındığı" in t and "receipt of the advance payment" in t
