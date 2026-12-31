"""Render a simple PDF for an invoice (client-facing notes only)."""

from io import BytesIO
from pathlib import Path

from fpdf import FPDF

from app.models.coach import Coach
from app.models.invoice import Invoice

# Bundled so names, notes and dates render in any script (Latin, Persian, ...); see NOTICE.md there.
FONT_PATH = Path(__file__).resolve().parent.parent / "assets" / "fonts" / "Vazirmatn.ttf"
FONT = "Vazirmatn"

PAYMENT_METHOD_LABELS = {
    "cash": "Cash",
    "bank_transfer": "Bank transfer",
    "card_in_person": "Card (in person)",
    "online": "Online",
    "other": "Other",
}


def _new_pdf() -> FPDF:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.add_font(FONT, fname=str(FONT_PATH))
    try:
        # Joins Persian/Arabic letters and orders right-to-left runs; needs uharfbuzz.
        pdf.set_text_shaping(True)
    except ImportError:
        pass
    return pdf


def _line(pdf: FPDF, text: str, size: int = 11, height: float = 7) -> None:
    pdf.set_font(FONT, size=size)
    pdf.multi_cell(0, height, text, new_x="LMARGIN", new_y="NEXT")


def render_invoice_pdf(*, invoice: Invoice, coach: Coach, client_name: str) -> bytes:
    pdf = _new_pdf()
    _line(pdf, "Invoice", size=18, height=10)
    _line(pdf, f"From: {coach.name}")
    if coach.tagline:
        _line(pdf, coach.tagline[:200], size=9, height=5)
    pdf.ln(3)
    _line(pdf, f"Bill to: {client_name}")
    _line(pdf, f"Reference: {invoice.reference or f'#{invoice.id}'}")
    if invoice.amount is not None:
        _line(pdf, f"Amount: {invoice.amount} {invoice.currency}")
    if invoice.due_date:
        _line(pdf, f"Due: {invoice.due_date.isoformat()}")
    if invoice.invoice_period_start and invoice.invoice_period_end:
        _line(pdf, f"Period: {invoice.invoice_period_start.isoformat()} – {invoice.invoice_period_end.isoformat()}")

    pdf.ln(2)
    if invoice.status == "paid":
        paid = f"Paid on {invoice.paid_at.date().isoformat()}" if invoice.paid_at else "Paid"
        method = PAYMENT_METHOD_LABELS.get(invoice.payment_method or "")
        _line(pdf, f"{paid}{f' · {method}' if method else ''}", size=12)
    elif invoice.status == "cancelled":
        _line(pdf, "Cancelled", size=12)
    else:
        _line(pdf, "Status: unpaid", size=12)
        if coach.payment_instructions:
            pdf.ln(2)
            _line(pdf, "How to pay", size=11)
            for line in coach.payment_instructions.splitlines()[:30]:
                _line(pdf, line[:500] or " ", size=10, height=5)

    if invoice.notes:
        pdf.ln(4)
        _line(pdf, "Notes", size=11)
        for line in invoice.notes.splitlines()[:40]:
            _line(pdf, line[:500] or " ", size=10, height=5)

    out = BytesIO()
    pdf.output(out)
    return out.getvalue()
