"""Guards for the Turkish copy: one term per concept, no machine-translation tells, placeholders and fixed phrases intact."""
import json
import re
from pathlib import Path

import pytest

from tests.test_i18n import flat, load

APP = Path(__file__).resolve().parents[1] / "app"
CODE = ["services/finance_service.py", "services/business_service.py", "services/ad_service.py", "routers/cash.py"]
TR_LETTERS = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
LEGAL = ("terms", "privacy", "refund")


def _pdf_tr() -> dict:
    out = {}

    def walk(o, p, in_tr):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, f"{p}.{k}", in_tr or k == "tr")
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{p}.{i}", in_tr)
        elif in_tr and isinstance(o, str):
            out[p] = o

    walk(json.loads((APP / "pdf_strings.json").read_text(encoding="utf-8")), "pdf", False)
    return out


def _code_tr() -> dict:
    return {f"code.{f}:{i}": s for f in CODE
            for i, s in enumerate(re.findall(r'"([^"\n]*)"', (APP / f).read_text(encoding="utf-8"))) if TR_LETTERS.search(s)}


def turkish() -> dict:
    ui = {f"tr.{k}": v for k, v in flat(load("tr")).items() if not k.startswith("landing.samples.")}  # samples are buyer-language
    return {**ui, **_pdf_tr(), **_code_tr()}


def group(key: str) -> str:
    return key.split(".")[1] if key.startswith("tr.") else key.split(".")[0]


GROUPS = sorted({group(k) for k in turkish()})
BANNED = {  # pattern -> what to write instead
    r"\b[Mm]ektu[bp]": "e-posta / tanıtım e-postası",
    r"\b[Ll]ead": "alıcı adayı",
    r"\b[Mm]ail\b": "e-posta",
    r"[Tt]eklif isteğ": "teklif talebi",
    r"\b[Ss]kor": "puan",
    r"\b[Aa]jan(ı|lar|\b)": "the feature's plain name",
    r"Komuta Merkez": "İşletmem",
    r"Mevzuat Bekçi": "Uyum ve GTİP",
    r"Dijital Vitrin": "Vitrin",
    r"[Yy]edek kullan": "hazır şablon kullanıldı",
    r"[Hh]içbir şey kaybolmadı": "Bilgileriniz duruyor",
    r"ve daha fazlası": "drop it",
    r"[Yy]apay zeka\b": "yapay zekâ",
    r"[Mm]uhasebeci": "mali müşavir",
    r"[Aa]nlaşma kazanıl": "satış gerçekleşti",
    r"[İi]lk temas mesaj": "tanıtım e-postası",
}


def _in(name: str) -> dict:
    return {k: v for k, v in turkish().items() if group(k) == name}


@pytest.mark.parametrize("name", GROUPS)
def test_glossary(name):
    hits = [(k, v, use) for k, v in _in(name).items() for pat, use in BANNED.items() if re.search(pat, v)]
    assert not hits, hits


@pytest.mark.parametrize("name", GROUPS)
def test_no_semicolon_chains_or_dashes(name):
    if name in LEGAL:
        return
    bad = [(k, v) for k, v in _in(name).items()
           if v.count(";") > 1 or (re.search(r"\S — \S", v) and not re.match(r"^[\w.]+ — ", v))]
    assert not bad, bad


def test_same_placeholders_as_english():
    en = flat(load("en"))
    ph = lambda s: set(re.findall(r"\{\{\s*(\w+)", s))  # noqa: E731
    assert [k for k, v in flat(load("tr")).items() if ph(v) != ph(en[k])] == []


FIXED = ["Onayla ve Gönder", "GTİP (ürününüzün gümrük kodu)", "gümrük müşaviri", "tahmini", "son doğrulama",
         "Siz onaylamadan hiçbir şey gitmez.", "E-posta", "Şifre", "Giriş yap", "İhracat Panosu"]


def test_fixed_phrases_kept():
    text = "\n".join(flat(load("tr")).values())
    assert [p for p in FIXED if p not in text] == []


def test_menu_labels_fit():
    assert [(k, v) for k, v in flat(load("tr")).items() if k.split(".")[0] in ("nav", "menu") and len(v) > 24] == []


def test_credit_expiry_matches_terms():
    tr = flat(load("tr"))
    assert "Aylık plan kredileri ay sonunda sona erer. Ek kredilerin süresi dolmaz." in tr["billing.how"]
    assert "hiç bitmez" not in tr["billing.how"] and "süresizdir" in tr["terms.sections.4.body"]


def test_errors_do_not_blame_and_say_what_next():
    errors = load("tr")["errors"]
    assert errors["bad_photo"] == "Bu fotoğraf bulunamadı. Lütfen yeniden yükleyin."
    assert not [k for k, v in errors.items() if "size ait değil" in v]


def test_style_block_keeps_translations_faithful():
    from app.services.llm_service import render_prompt
    out = render_prompt("admin_ping", {})
    assert "When you translate, stay faithful to the source" in out


CLAIMS = {  # wording must not claim more than the code checks or does
    "leads.reply.flags.domain_mismatch": "Yanıtta, bu alıcı adayının kayıtlı alan adından farklı bir e-posta adresi geçiyor. Biri alıcıyı taklit ediyor olabilir.",
    "command.profile.intro": "Bu profil, ileride yapay zekânın hazırlayacağı mesaj ve metin taslaklarına temel olacak. Kaydet'e basmadığınız sürece hiçbir değişiklik kaydedilmez.",
    "pipeline.stage.handed_off": "E-posta uygulamanıza ya da WhatsApp'a aktarılan",
    "pipeline.stage.accepted": "E-posta servisinin kabul ettiği",
    "pipeline.stage.delivered": "Alıcının e-posta sunucusuna ulaşan",
    "pipeline.stage.bounced": "Geri dönen (adres kabul etmedi)",
    "leads.detail.confirmSent": "Gönderdim",
    "command.pulse.metrics.messages_sent_7d": "Aktarılan mesaj (7 gün)",
    "landing.trust.items.1.t": "Uydurma kural yok",
    "landing.trust.items.2.t": "Verileriniz sizindir",
    "leads.finder.steps.qualify.explain": "Her firmanın ürününüze uyup uymadığı, sitesindeki bilgilere göre kontrol edilir.",
    "leads.status.do_not_contact": "İletişime kapalı",
}


@pytest.mark.parametrize("key", sorted(CLAIMS))
def test_claims_match_what_the_code_does(key):
    assert flat(load("tr"))[key] == CLAIMS[key]


def test_no_contact_label_does_not_claim_the_buyer_refused():
    tr = flat(load("tr"))
    assert not [k for k, v in tr.items() if "İletişim istemiyor" in v or "iletişimi reddetti" in v]
