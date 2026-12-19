from classify import classify


def test_invoice_with_amounts():
    text = "INVOICE\nBill to: Nile Office Supplies\nVAT 14%\nTOTAL 120.00 EGP"
    doc_type, confidence, _ = classify(text)
    assert doc_type == "invoice"
    assert confidence > 0.5


def test_receipt():
    doc_type, _, _ = classify("RECEIPT\nThank you for your purchase\nTOTAL 40.00")
    assert doc_type == "receipt"


def test_form():
    doc_type, _, _ = classify("SUPPLIER REGISTRATION FORM\nPlease complete all fields\nSignature: ____")
    assert doc_type == "form"


def test_other():
    doc_type, confidence, _ = classify("Internal memo about the office move")
    assert doc_type == "other"
    assert confidence == 0.0
