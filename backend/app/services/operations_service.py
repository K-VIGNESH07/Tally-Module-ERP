from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Tuple
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.audit import record_audit_log
from app.models.accounting import Ledger, LedgerGroup
from app.models.admin import User
from app.models.inventory import Godown
from app.models.operations import (
    Customer,
    InvoiceItem,
    PurchaseInvoice,
    SalesInvoice,
    Supplier,
)
from app.services.accounting_service import create_voucher_record, d2
from app.services.inventory_service import d4, record_stock_movement

Q2 = Decimal("0.01")


def compute_invoice_lines(items_input: List[dict]) -> Tuple[List[dict], Decimal, Decimal, Decimal, Decimal]:
    subtotal = Decimal("0.00")
    discount_total = Decimal("0.00")
    tax_total = Decimal("0.00")
    computed_lines = []

    for item in items_input:
        qty = d4(item["quantity"])
        rate = d2(item["rate"])
        disc_pct = Decimal(str(item.get("discount_percent") or 0))
        gst_rate = Decimal(str(item.get("gst_rate") or 0))

        gross = d2(qty * rate)
        disc_amt = d2(gross * disc_pct / Decimal("100"))
        taxable = d2(gross - disc_amt)
        tax_amt = d2(taxable * gst_rate / Decimal("100"))
        line_total = d2(taxable + tax_amt)

        subtotal += gross
        discount_total += disc_amt
        tax_total += tax_amt
        computed_lines.append(
            {
                "stock_item_id": item.get("stock_item_id"),
                "description": item["description"],
                "quantity": qty,
                "rate": rate,
                "discount_percent": disc_pct,
                "discount_amount": disc_amt,
                "gst_rate": gst_rate,
                "tax_amount": tax_amt,
                "line_total": line_total,
            }
        )

    grand_total = d2(subtotal - discount_total + tax_total)
    return computed_lines, subtotal, discount_total, tax_total, grand_total


def _get_ledger_by_code_or_group(db: Session, company_id: int, code: str, fallback_group_code: str) -> Ledger:
    l = db.query(Ledger).filter(Ledger.company_id == company_id, Ledger.code == code, Ledger.is_archived == False).first()
    if l:
        return l
    grp = db.query(LedgerGroup).filter(LedgerGroup.company_id == company_id, LedgerGroup.code == fallback_group_code).first()
    if grp:
        l = db.query(Ledger).filter(Ledger.company_id == company_id, Ledger.group_id == grp.id, Ledger.is_archived == False).first()
        if l:
            return l
    raise HTTPException(status_code=400, detail=f"Required system ledger ({code}) is missing")


def post_sales_invoice(
    db: Session,
    invoice: SalesInvoice,
    user: User,
    ip_address: Optional[str] = None,
) -> SalesInvoice:
    if invoice.status == "posted" and invoice.voucher_id:
        return invoice  # Idempotent: never duplicate accounting entries
    if invoice.status == "cancelled":
        raise HTTPException(status_code=400, detail="Cancelled invoice cannot be posted")

    customer = db.query(Customer).filter(Customer.id == invoice.customer_id).first()
    if not customer or not customer.ledger_id:
        raise HTTPException(status_code=400, detail="Customer ledger not linked")

    sales_ledger = _get_ledger_by_code_or_group(db, invoice.company_id, "SAL-001", "SALES_ACCOUNTS")
    tax_ledger = _get_ledger_by_code_or_group(db, invoice.company_id, "TAX-OUT", "DUTIES_TAXES")

    net_sales = d2(d2(invoice.subtotal) - d2(invoice.discount_total))
    tax_total = d2(invoice.tax_total)
    total = d2(invoice.total_amount)

    if not invoice.is_return:
        entries = [
            {"ledger_id": customer.ledger_id, "entry_type": "Dr", "amount": total, "narration": f"Sales Invoice {invoice.invoice_number}"},
            {"ledger_id": sales_ledger.id, "entry_type": "Cr", "amount": net_sales, "narration": f"Sales Revenue {invoice.invoice_number}"},
        ]
        if tax_total > Decimal("0.00"):
            entries.append({"ledger_id": tax_ledger.id, "entry_type": "Cr", "amount": tax_total, "narration": "Output GST"})
        vtype_code = "sales"
    else:
        entries = [
            {"ledger_id": sales_ledger.id, "entry_type": "Dr", "amount": net_sales, "narration": f"Sales Return {invoice.invoice_number}"},
            {"ledger_id": customer.ledger_id, "entry_type": "Cr", "amount": total, "narration": f"Sales Return {invoice.invoice_number}"},
        ]
        if tax_total > Decimal("0.00"):
            entries.append({"ledger_id": tax_ledger.id, "entry_type": "Dr", "amount": tax_total, "narration": "Output GST Reversal"})
        vtype_code = "credit_note"

    voucher = create_voucher_record(
        db,
        company_id=invoice.company_id,
        financial_year_id=invoice.financial_year_id,
        voucher_type_code=vtype_code,
        voucher_date=invoice.invoice_date,
        entries=entries,
        user_id=user.id,
        username=user.username,
        reference_number=invoice.invoice_number,
        narration=f"Auto-posted from Sales {'Return' if invoice.is_return else 'Invoice'} {invoice.invoice_number}",
        idempotency_key=f"sales_inv_{invoice.id}",
        initial_status="posted",
        ip_address=ip_address,
    )

    invoice.voucher_id = voucher.id
    invoice.status = "posted"
    invoice.approved_by = user.id

    # Update inventory if godown_id provided and items link to stock_items
    target_godown = invoice.godown_id
    if target_godown:
        for line in invoice.items:
            if line.stock_item_id:
                mv_type = "inward" if invoice.is_return else "outward"
                record_stock_movement(
                    db,
                    user=user,
                    company_id=invoice.company_id,
                    financial_year_id=invoice.financial_year_id,
                    movement_type=mv_type,
                    stock_item_id=line.stock_item_id,
                    source_godown_id=None if invoice.is_return else target_godown,
                    destination_godown_id=target_godown if invoice.is_return else None,
                    quantity=line.quantity,
                    unit_cost=line.rate,
                    movement_date=invoice.invoice_date,
                    reference_voucher_id=voucher.id,
                    reference_type="sales_invoice",
                    reference_number=invoice.invoice_number,
                    ip_address=ip_address,
                )

    record_audit_log(
        db,
        user_id=user.id,
        username=user.username,
        action="POST_SALES_INVOICE",
        module="sales_invoice",
        record_id=invoice.id,
        record_type="sales_invoice",
        updated_values={"invoice_number": invoice.invoice_number, "voucher_id": voucher.id},
        ip_address=ip_address,
    )
    db.flush()
    return invoice


def post_purchase_invoice(
    db: Session,
    invoice: PurchaseInvoice,
    user: User,
    ip_address: Optional[str] = None,
) -> PurchaseInvoice:
    if invoice.status == "posted" and invoice.voucher_id:
        return invoice  # Idempotent
    if invoice.status == "cancelled":
        raise HTTPException(status_code=400, detail="Cancelled invoice cannot be posted")

    supplier = db.query(Supplier).filter(Supplier.id == invoice.supplier_id).first()
    if not supplier or not supplier.ledger_id:
        raise HTTPException(status_code=400, detail="Supplier ledger not linked")

    purchase_ledger = _get_ledger_by_code_or_group(db, invoice.company_id, "PUR-001", "PURCHASE_ACCOUNTS")
    tax_ledger = _get_ledger_by_code_or_group(db, invoice.company_id, "TAX-IN", "DUTIES_TAXES")

    net_purchase = d2(d2(invoice.subtotal) - d2(invoice.discount_total))
    tax_total = d2(invoice.tax_total)
    total = d2(invoice.total_amount)

    if not invoice.is_return:
        entries = [
            {"ledger_id": purchase_ledger.id, "entry_type": "Dr", "amount": net_purchase, "narration": f"Purchase {invoice.invoice_number}"},
            {"ledger_id": supplier.ledger_id, "entry_type": "Cr", "amount": total, "narration": f"Purchase Bill {invoice.invoice_number}"},
        ]
        if tax_total > Decimal("0.00"):
            entries.append({"ledger_id": tax_ledger.id, "entry_type": "Dr", "amount": tax_total, "narration": "Input GST"})
        vtype_code = "purchase"
    else:
        entries = [
            {"ledger_id": supplier.ledger_id, "entry_type": "Dr", "amount": total, "narration": f"Purchase Return {invoice.invoice_number}"},
            {"ledger_id": purchase_ledger.id, "entry_type": "Cr", "amount": net_purchase, "narration": f"Purchase Return {invoice.invoice_number}"},
        ]
        if tax_total > Decimal("0.00"):
            entries.append({"ledger_id": tax_ledger.id, "entry_type": "Cr", "amount": tax_total, "narration": "Input GST Reversal"})
        vtype_code = "debit_note"

    voucher = create_voucher_record(
        db,
        company_id=invoice.company_id,
        financial_year_id=invoice.financial_year_id,
        voucher_type_code=vtype_code,
        voucher_date=invoice.invoice_date,
        entries=entries,
        user_id=user.id,
        username=user.username,
        reference_number=invoice.invoice_number,
        narration=f"Auto-posted from Purchase {'Return' if invoice.is_return else 'Invoice'} {invoice.invoice_number}",
        idempotency_key=f"purchase_inv_{invoice.id}",
        initial_status="posted",
        ip_address=ip_address,
    )

    invoice.voucher_id = voucher.id
    invoice.status = "posted"
    invoice.approved_by = user.id

    target_godown = invoice.godown_id
    if target_godown:
        for line in invoice.items:
            if line.stock_item_id:
                mv_type = "outward" if invoice.is_return else "inward"
                record_stock_movement(
                    db,
                    user=user,
                    company_id=invoice.company_id,
                    financial_year_id=invoice.financial_year_id,
                    movement_type=mv_type,
                    stock_item_id=line.stock_item_id,
                    source_godown_id=target_godown if invoice.is_return else None,
                    destination_godown_id=None if invoice.is_return else target_godown,
                    quantity=line.quantity,
                    unit_cost=line.rate,
                    movement_date=invoice.invoice_date,
                    reference_voucher_id=voucher.id,
                    reference_type="purchase_invoice",
                    reference_number=invoice.invoice_number,
                    ip_address=ip_address,
                )

    record_audit_log(
        db,
        user_id=user.id,
        username=user.username,
        action="POST_PURCHASE_INVOICE",
        module="purchase_invoice",
        record_id=invoice.id,
        record_type="purchase_invoice",
        updated_values={"invoice_number": invoice.invoice_number, "voucher_id": voucher.id},
        ip_address=ip_address,
    )
    db.flush()
    return invoice
