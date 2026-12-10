import re
import unicodedata

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

EMAIL_ANY = re.compile(r"[^@\s<>(),;:\"']+@[^@\s<>(),;:\"']+\.[^@\s<>(),;:\"'.]+")  # emails inside free text

_TR = {**dict(zip("şŞğĞıIİöÖüÜçÇäÄ", "ssggiiioouuccaa")), "ß": "ss"}
_TR = str.maketrans(_TR)


def tr_fold(s: str) -> str:
    """Turkish-aware fold: map special letters before lowercasing (Python's "İ".lower() is i + combining dot)."""
    s = unicodedata.normalize("NFKD", s.translate(_TR).lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def normalize_phone(raw: str) -> str:
    """'' for empty input; else '+' and digits (a '(0)' trunk marker and a leading 00 are dropped).
    Raises ValueError when the number is not 8-15 digits, or is national ("040 ...") with no country code:
    guessing the country would open WhatsApp chats with the wrong person."""
    s = (raw or "").strip().replace("(0)", "")
    if not s:
        return ""
    digits = re.sub(r"\D", "", s)
    if not s.startswith("+") and digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("0") and not s.startswith("+"):
        raise ValueError("phone needs its country code")
    if not 8 <= len(digits) <= 15:
        raise ValueError("phone must have 8-15 digits")
    return "+" + digits
