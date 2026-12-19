"""Generate synthetic documents for the intake pipeline.

    python make_sample_docs.py --count 40

Writes PNG documents into inbox/ plus ground_truth.json with the route each one
should take. The documents are drawn by this script: they are
synthetic, not real invoices, and the README says so.
"""

from __future__ import annotations

import argparse
import io
import json
import random
from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

VENDORS = ["Nile Office Supplies", "Cairo Print House", "Delta Hardware Co",
           "Zamalek Pharmacy", "Giza Electronics", "Nour Stationery"]
UNKNOWN_VENDOR = "Sunrise Trading LLC"

ITEMS = [("A4 paper ream", 65.0, 140.0), ("Toner cartridge", 420.0, 980.0),
         ("Ballpoint pen box", 38.5, 90.0), ("Stapler heavy duty", 75.0, 180.0),
         ("Whiteboard markers", 44.0, 96.0), ("Printer service", 150.0, 350.0),
         ("Coffee beans 1kg", 240.0, 480.0), ("Envelopes pack", 22.75, 60.0)]


def font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def degrade(image: Image.Image, rng: random.Random) -> Image.Image:
    image = image.rotate(rng.uniform(-1.2, 1.2), resample=Image.BICUBIC, fillcolor="white")
    noise = Image.effect_noise(image.size, rng.uniform(8, 15)).convert("L")
    image = Image.blend(image.convert("RGB"), Image.merge("RGB", (noise, noise, noise)), alpha=0.05)
    image = image.filter(ImageFilter.GaussianBlur(radius=rng.uniform(0.2, 0.5)))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=rng.randint(60, 85))
    buffer.seek(0)
    return Image.open(buffer).convert("RGB")


def render(path: Path, lines: list[tuple[str, int]], rng: random.Random) -> None:
    padding, gap = 26, 9
    height = padding * 2 + sum(size + gap for _, size in lines)
    image = Image.new("RGB", (620, max(height, 200)), "white")
    draw = ImageDraw.Draw(image)
    y = padding
    for text, size in lines:
        if text:
            draw.text((padding, y), text, fill="black", font=font(size))
        y += size + gap
    path.parent.mkdir(parents=True, exist_ok=True)
    degrade(image, rng).save(path)


def make_invoice(rng, vendor, when, break_total=False, drop_total=False):
    items = [(name, round(rng.uniform(low, high), 2)) for name, low, high in rng.sample(ITEMS, k=rng.randint(2, 4))]
    subtotal = round(sum(amount for _, amount in items), 2)
    tax = round(subtotal * 0.14, 2)
    total = round(subtotal + tax, 2)
    shown_total = round(total + rng.uniform(50, 400), 2) if break_total else total
    lines = [("INVOICE", 32), (vendor, 24), (f"Date: {when:%d/%m/%Y}", 22), ("Currency: EGP", 22), ("", 10),
             ("Description                  Amount", 19)]
    for name, amount in items:
        lines.append((f"{name:<28}{amount:>8.2f}", 19))
    lines += [("", 8), (f"{'Subtotal':<28}{subtotal:>8.2f}", 19), (f"{'VAT 14%':<28}{tax:>8.2f}", 19)]
    if not drop_total:
        lines.append((f"{'TOTAL':<28}{shown_total:>8.2f} EGP", 23))
    truth = {"vendor": vendor, "date": when.isoformat(), "total": shown_total,
             "items": [{"description": name, "amount": amount} for name, amount in items]}
    return lines, truth


def make_receipt(rng, vendor, when):
    items = [(name, round(rng.uniform(low, high), 2)) for name, low, high in rng.sample(ITEMS, k=rng.randint(1, 3))]
    total = round(sum(amount for _, amount in items), 2)
    lines = [("RECEIPT", 30), (vendor, 22), (f"Date: {when:%d/%m/%Y}", 20), ("Thank you for your purchase", 18), ("", 8)]
    for name, amount in items:
        lines.append((f"{name:<28}{amount:>8.2f}", 19))
    lines += [("", 8), (f"{'TOTAL':<28}{total:>8.2f} EGP", 22)]
    truth = {"vendor": vendor, "date": when.isoformat(), "total": total,
             "items": [{"description": name, "amount": amount} for name, amount in items]}
    return lines, truth


def make_form(rng, vendor, when):
    lines = [("SUPPLIER REGISTRATION FORM", 26), (f"Vendor: {vendor}", 20),
             ("Please complete all fields and sign below.", 18), (f"Date: {when:%d/%m/%Y}", 18),
             ("Tax registration number: ______________", 18), ("Signature: ______________", 18)]
    return lines, {"vendor": vendor, "date": when.isoformat(), "total": None, "items": []}


def make_other(rng):
    lines = [("INTERNAL MEMO", 26), ("From: Operations", 20),
             ("Subject: office move", 20), ("The team moves to the third floor next month.", 18)]
    return lines, {"vendor": None, "date": None, "total": None, "items": []}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inbox", default="inbox")
    parser.add_argument("--count", type=int, default=40)
    parser.add_argument("--seed", type=int, default=11)
    parser.add_argument("--today", default=None, help="YYYY-MM-DD, defaults to today")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    today = date.fromisoformat(args.today) if args.today else date.today()
    inbox = Path(args.inbox)
    inbox.mkdir(parents=True, exist_ok=True)
    truth = []

    for index in range(args.count):
        kind = rng.choices(
            ["invoice", "receipt", "form", "other", "bad_total", "future_date", "unknown_vendor", "no_total"],
            weights=[40, 18, 12, 10, 8, 5, 5, 2],
        )[0]
        vendor = rng.choice(VENDORS)
        when = today - timedelta(days=rng.randint(1, 120))
        expected_status, reason = "posted", ""
        name = f"doc_{index:03d}.png"

        if kind == "invoice":
            lines, doc = make_invoice(rng, vendor, when)
        elif kind == "receipt":
            lines, doc = make_receipt(rng, vendor, when)
        elif kind == "form":
            lines, doc = make_form(rng, vendor, when)
            expected_status, reason = "queued", "required_fields"
        elif kind == "other":
            lines, doc = make_other(rng)
            expected_status, reason = "queued", "required_fields"
        elif kind == "bad_total":
            lines, doc = make_invoice(rng, vendor, when, break_total=True)
            expected_status, reason = "queued", "total_reconciles"
        elif kind == "future_date":
            lines, doc = make_invoice(rng, vendor, today + timedelta(days=rng.randint(5, 60)))
            expected_status, reason = "queued", "date_valid"
        elif kind == "unknown_vendor":
            lines, doc = make_invoice(rng, UNKNOWN_VENDOR, when)
            expected_status, reason = "queued", "vendor_known"
        else:
            lines, doc = make_invoice(rng, vendor, when, drop_total=True)
            expected_status, reason = "queued", "required_fields"

        render(inbox / name, lines, rng)
        truth.append({"file": name, "kind": kind, "expected_status": expected_status,
                      "expected_reason": reason, **doc})

    Path("ground_truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    print(f"wrote {len(truth)} documents to {inbox} (synthetic) and ground_truth.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
