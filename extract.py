"""OCR and field extraction for one document.

Same approach as the invoice extractor: clean text, find the fields with rules,
keep the warnings. Amounts and dates are read in English (Western) numerals.
"""

from __future__ import annotations

import io
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from PIL import Image, ImageOps

NUMBER = r"\d{1,3}(?:[ ,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
TOTAL_KEYWORDS = ("total", "amount due", "balance due", "المجموع", "الاجمالي")
DATE_PATTERNS = (
    re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b"),
    re.compile(r"\b(\d{4})[/.\-](\d{1,2})[/.\-](\d{1,2})\b"),
)
VENDOR_PREFIXES = ("from:", "vendor:", "seller:", "store:", "supplier:")


class TransientExtractionError(RuntimeError):
    """A failure worth retrying, such as a file still being written."""


@dataclass
class Extracted:
    vendor: str | None = None
    date: str | None = None
    currency: str | None = None
    line_items: list[dict] = field(default_factory=list)
    subtotal: float | None = None
    tax: float | None = None
    total: float | None = None
    text: str = ""

    def to_dict(self) -> dict:
        data = asdict(self)
        data.pop("text", None)
        return data


def parse_amount(raw: str) -> float | None:
    text = re.sub(r"[^\d.,\-]", "", raw or "")
    if not text:
        return None
    negative = text.startswith("-")
    text = text.lstrip("-")
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".") if re.search(r",\d{2}$", text) else text.replace(",", "")
    try:
        value = float(text)
    except ValueError:
        return None
    return -value if negative else value


def clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    return "\n".join(lines).strip()


def ocr_image(path: Path, lang: str = "eng") -> str:
    try:
        import pytesseract
    except ImportError as exc:  # pragma: no cover - depends on the machine
        raise TransientExtractionError("pytesseract is not installed") from exc
    image = Image.open(path).convert("L")
    image = image.resize((image.width * 2, image.height * 2), Image.LANCZOS)
    image = ImageOps.autocontrast(image)
    return pytesseract.image_to_string(image, lang=lang)


def read_document(path: Path, lang: str = "eng") -> str:
    """Text of a document: plain text files are read, images go through OCR."""
    path = Path(path)
    if not path.exists():
        raise TransientExtractionError(f"{path} disappeared before it could be read")
    if path.suffix.lower() in (".txt", ".md"):
        return path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
        return ocr_image(path, lang=lang)
    raise ValueError(f"unsupported file type: {path.suffix}")


def find_date(text: str) -> str | None:
    for pattern in DATE_PATTERNS:
        for match in pattern.finditer(text):
            groups = [int(part) for part in match.groups()]
            if len(str(groups[0])) == 4:
                year, month, day = groups
            else:
                day, month, year = groups
            if 1 <= month <= 12 and 1 <= day <= 31 and 1990 <= year <= 2100:
                return f"{year:04d}-{month:02d}-{day:02d}"
    return None


def find_currency(text: str) -> str | None:
    lowered = text.lower()
    for code, needles in {"EGP": ("egp", "ج.م"), "USD": ("usd", "$"), "EUR": ("eur", "€"), "GBP": ("gbp", "£")}.items():
        if any(needle in lowered for needle in needles):
            return code
    return None


def find_amount_for(lines: list[str], keywords: tuple[str, ...]) -> float | None:
    value = None
    for line in lines:
        if not any(keyword in line.lower() for keyword in keywords):
            continue
        amounts = [parse_amount(raw) for raw in re.findall(NUMBER, line)]
        amounts = [amount for amount in amounts if amount is not None]
        if amounts:
            value = amounts[-1]
    return value


def extract_fields(text: str) -> Extracted:
    text = clean(text)
    lines = [line for line in text.split("\n") if line]
    doc = Extracted(text=text)
    doc.currency = find_currency(text)
    doc.date = find_date(text)

    for line in lines[:6]:
        lowered = line.lower()
        for prefix in VENDOR_PREFIXES:
            if lowered.startswith(prefix):
                doc.vendor = line[len(prefix):].strip(" :-\t") or None
    if doc.vendor is None:
        for line in lines[:4]:
            lowered = line.lower()
            if not line or re.fullmatch(NUMBER, line):
                continue
            if any(word in lowered for word in ("invoice", "receipt", "form", "فاتورة")):
                continue
            doc.vendor = line
            break

    total_index = -1
    for index, line in enumerate(lines):
        lowered = line.lower()
        if not any(keyword in lowered for keyword in TOTAL_KEYWORDS):
            continue
        amounts = [parse_amount(raw) for raw in re.findall(NUMBER, line)]
        amounts = [amount for amount in amounts if amount is not None]
        if amounts:
            doc.total = amounts[-1]
            total_index = index

    doc.subtotal = find_amount_for(lines, ("subtotal", "sub total", "المجموع الفرعي"))
    doc.tax = find_amount_for(lines, ("tax", "vat", "ضريبة"))

    for index, line in enumerate(lines):
        if index == total_index or line.lower().startswith(("date", "currency", "invoice", "receipt", "form")):
            continue
        if any(keyword in line.lower() for keyword in TOTAL_KEYWORDS + ("subtotal", "tax", "vat")):
            continue
        match = re.search(rf"^(?P<description>.{{3,60}}?)\s+(?P<amount>{NUMBER})$", line)
        if not match or not re.search(r"[A-Za-z\u0600-\u06FF]", match.group("description")):
            continue
        amount = parse_amount(match.group("amount"))
        if amount is not None:
            doc.line_items.append({"description": match.group("description").strip(" .-"), "amount": amount})
    return doc
