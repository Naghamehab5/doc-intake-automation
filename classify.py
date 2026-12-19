"""Decide what kind of document this is: invoice, receipt, form or other.

Rule based and explainable on purpose: when the classification is wrong you can
read the reason in the audit log instead of staring at a confusion matrix.
"""

from __future__ import annotations

import re

KEYWORDS = {
    "invoice": ("invoice", "bill to", "amount due", "vat", "فاتورة"),
    "receipt": ("receipt", "cash", "change due", "thank you", "إيصال"),
    "form": ("form", "please complete", "date of birth", "signature", "application"),
}


def classify(text: str) -> tuple[str, float, dict]:
    """Return (doc_type, confidence, scores). Confidence is the winning share of hits."""
    lowered = text.lower()
    scores = {}
    for doc_type, words in KEYWORDS.items():
        hits = sum(1 for word in words if word in lowered)
        scores[doc_type] = hits
    has_amount = bool(re.search(r"\b\d+[.,]\d{2}\b", lowered))
    if scores["invoice"] and has_amount:
        scores["invoice"] += 1
    if scores["receipt"] and has_amount:
        scores["receipt"] += 1

    best = max(scores, key=lambda key: scores[key])
    if scores[best] == 0:
        return "other", 0.0, scores
    total = sum(scores.values())
    return best, round(scores[best] / total, 3), scores
