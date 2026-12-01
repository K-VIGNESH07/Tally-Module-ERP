from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_permission
from app.core.audit import record_audit_log
from app.core.database import get_db
from app.models.accounting import Ledger, LedgerGroup, Voucher
from app.models.admin import User
from app.models.operations import InvoiceItem, PurchaseInvoice, PurchaseOrder, Supplier
from app.models.workflow import ApprovalRequest
from app.schemas.operations import (
    InvoicePaymentCreate,
    PurchaseInvoiceCreate,
    PurchaseOrderCreate,
    SupplierCreate,
    SupplierUpdate,
)
from app.services.accounting_service import (
    create_voucher_record,
    d2,
    reverse_and_cancel_voucher,
    validate_financial_year,
)
from app.services.operations_service import compute_invoice_lines, post_purchase_invoice
from app.services.permission_service import has_function_permission
from app.services.workflow_service import (
    find_matching_workflow,
    process_approval_action,
    submit_for_approval,
)

router = APIRouter(prefix="/api/purchase", tags=["Purchase"])


@router.get("/suppliers")
def list_suppliers(
    company_id: int = Query(1),
    current_user: User = Depends(require_permission("supplier_management", "view")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Supplier)
        .filter(Supplier.company_id == company_id, Supplier.is_archived == False)
        .order_by(Supplier.name)
        .all()
    )
    return [
        {
            "id": s.id,
            "name": s.name,
            "code": s.code,
            "email": s.email,
            "phone": s.phone,
            "gstin": s.gstin,
            "address": s.address,
            "state": s.state,
            "ledger_id": s.ledger_id,
            "payment_terms_days": s.payment_terms_days,
        }
        for s in rows
    ]


@router.post("/suppliers")
def create_supplier(
    payload: SupplierCreate,
    request: Request,
    current_user: User = Depends(require_permission("supplier_management", "create")),
    db: Session = Depends(get_db),
):
    if db.query(Supplier).filter(Supplier.company_id == payload.company_id, Supplier.name == payload.name).first():
        raise HTTPException(status_code=400, detail="Supplier already exists")

    creditors_group = (
        db.query(LedgerGroup)
        .filter(LedgerGroup.company_id == payload.company_id, LedgerGroup.code == "SUNDRY_CREDITORS")
        .first()
    )
    if not creditors_group:
        raise HTTPException(status_code=400, detail="Sundry Creditors ledger group missing")

    ledger = db.query(Ledger).filter(Ledger.company_id == payload.company_id, Ledger.name == payload.name).first()
    if not ledger:
        ledger = Ledger(
            company_id=payload.company_id,
            name=payload.name,
            code=payload.code,
            group_id=creditors_group.id,
            gstin=payload.gstin,
            state=payload.state,
        )
        db.add(ledger)
        db.flush()

    s = Supplier(
        company_id=payload.company_id,
        name=payload.name,
        code=payload.code,
        email=payload.email,
        phone=payload.phone,
        gstin=payload.gstin,
        address=payload.address,
        state=payload.state,
        ledger_id=ledger.id,
        payment_terms_days=payload.payment_terms_days,
    )
    db.add(s)
    db.flush()
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CREATE",
        module="supplier_management",
        record_id=s.id,
        record_type="supplier",
        updated_values={"name": s.name},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": s.id, "name": s.name, "ledger_id": s.ledger_id}


@router.put("/suppliers/{supplier_id}")
def update_supplier(
    supplier_id: int,
    payload: SupplierUpdate,
    current_user: User = Depends(require_permission("supplier_management", "edit")),
    db: Session = Depends(get_db),
):
    s = db.query(Supplier).filter(Supplier.id == supplier_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Supplier not found")
    for f, v in payload.model_dump(exclude_unset=True).items():
        setattr(s, f, v)
    db.commit()
    return {"id": s.id, "name": s.name}


@router.delete("/suppliers/{supplier_id}")
def archive_supplier(
    supplier_id: int,
    current_user: User = Depends(require_permission("supplier_management", "delete")),
    db: Session = Depends(get_db),
):
    s = db.query(Supplier).filter(Supplier.id == supplier_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Supplier not found")
    s.is_archived = True
    db.commit()
    return {"ok": True}


# --- Purchase Orders ---

@router.get("/orders")
def list_purchase_orders(
    company_id: int = Query(1),
    current_user: User = Depends(require_permission("purchase_order", "view")),
    db: Session = Depends(get_db),
):
    rows = db.query(PurchaseOrder).filter(PurchaseOrder.company_id == company_id).order_by(PurchaseOrder.id.desc()).all()
    return [
        {
            "id": o.id,
            "order_number": o.order_number,
            "order_date": o.order_date.isoformat(),
            "supplier_id": o.supplier_id,
            "supplier_name": o.supplier.name if o.supplier else "",
            "status": o.status,
            "total_amount": float(o.total_amount),
            "notes": o.notes,
            "items": [
                {
                    "id": it.id,
                    "stock_item_id": it.stock_item_id,
                    "description": it.description,
                    "quantity": float(it.quantity),
                    "rate": float(it.rate),
                    "gst_rate": float(it.gst_rate),
                    "line_total": float(it.line_total),
                }
                for it in o.items
            ],
        }
        for o in rows
    ]


@router.post("/orders")
def create_purchase_order(
    payload: PurchaseOrderCreate,
    current_user: User = Depends(require_permission("purchase_order", "create")),
    db: Session = Depends(get_db),
):
    count = db.query(PurchaseOrder).filter(PurchaseOrder.company_id == payload.company_id).count()
    lines, _, _, _, total = compute_invoice_lines([i.model_dump() for i in payload.items])
    order = PurchaseOrder(
        company_id=payload.company_id,
        financial_year_id=payload.financial_year_id,
        order_number=f"PO-{count + 1:05d}",
        order_date=payload.order_date,
        supplier_id=payload.supplier_id,
        status="confirmed",
        total_amount=total,
        notes=payload.notes,
        created_by=current_user.id,
    )
    db.add(order)
    db.flush()
    for l in lines:
        db.add(InvoiceItem(purchase_order_id=order.id, **l))
    db.commit()
    return {"id": order.id, "order_number": order.order_number, "total_amount": float(order.total_amount)}


# --- Purchase Invoices & Returns ---

def _serialize_purchase_invoice(inv: PurchaseInvoice) -> dict:
    return {
        "id": inv.id,
        "invoice_number": inv.invoice_number,
        "invoice_date": inv.invoice_date.isoformat(),
        "due_date": inv.due_date.isoformat() if inv.due_date else None,
        "supplier_id": inv.supplier_id,
        "supplier_name": inv.supplier.name if inv.supplier else "",
        "is_return": inv.is_return,
        "subtotal": float(inv.subtotal),
        "discount_total": float(inv.discount_total),
        "tax_total": float(inv.tax_total),
        "total_amount": float(inv.total_amount),
        "paid_amount": float(inv.paid_amount),
        "outstanding_amount": float(d2(inv.total_amount) - d2(inv.paid_amount)),
        "status": inv.status,
        "voucher_id": inv.voucher_id,
        "godown_id": inv.godown_id,
        "notes": inv.notes,
        "items": [
            {
                "id": it.id,
                "stock_item_id": it.stock_item_id,
                "description": it.description,
                "quantity": float(it.quantity),
                "rate": float(it.rate),
                "discount_percent": float(it.discount_percent),
                "discount_amount": float(it.discount_amount),
                "gst_rate": float(it.gst_rate),
                "tax_amount": float(it.tax_amount),
                "line_total": float(it.line_total),
            }
            for it in inv.items
        ],
    }


@router.get("/invoices")
def list_purchase_invoices(
    company_id: int = Query(1),
    is_return: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mod_code = "purchase_returns" if is_return else "purchase_invoice"
    if not has_function_permission(db, current_user, mod_code, f"view_{mod_code}", "view"):
        raise HTTPException(status_code=403, detail=f"Permission denied: {mod_code}.view")

    rows = (
        db.query(PurchaseInvoice)
        .filter(PurchaseInvoice.company_id == company_id, PurchaseInvoice.is_return == is_return)
        .order_by(PurchaseInvoice.invoice_date.desc(), PurchaseInvoice.id.desc())
        .all()
    )
    return [_serialize_purchase_invoice(inv) for inv in rows]


@router.post("/invoices")
def create_purchase_invoice(
    payload: PurchaseInvoiceCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mod_code = "purchase_returns" if payload.is_return else "purchase_invoice"
    if not has_function_permission(db, current_user, mod_code, f"create_{mod_code}", "create"):
        raise HTTPException(status_code=403, detail=f"Permission denied: {mod_code}.create")

    validate_financial_year(db, payload.company_id, payload.financial_year_id, payload.invoice_date)
    supplier = db.query(Supplier).filter(Supplier.id == payload.supplier_id).first()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")

    lines, subtotal, disc_total, tax_total, grand_total = compute_invoice_lines(
        [i.model_dump() for i in payload.items]
    )
    prefix = "PR" if payload.is_return else "PINV"
    count = db.query(PurchaseInvoice).filter(PurchaseInvoice.company_id == payload.company_id, PurchaseInvoice.is_return == payload.is_return).count()
    inv_num = f"{prefix}-{count + 1:05d}"

    inv = PurchaseInvoice(
        company_id=payload.company_id,
        financial_year_id=payload.financial_year_id,
        invoice_number=inv_num,
        invoice_date=payload.invoice_date,
        due_date=payload.due_date,
        supplier_id=payload.supplier_id,
        purchase_order_id=payload.purchase_order_id,
        is_return=payload.is_return,
        original_invoice_id=payload.original_invoice_id,
        subtotal=subtotal,
        discount_total=disc_total,
        tax_total=tax_total,
        total_amount=grand_total,
        paid_amount=0,
        status="draft",
        godown_id=payload.godown_id,
        notes=payload.notes,
        created_by=current_user.id,
    )
    db.add(inv)
    db.flush()
    for l in lines:
        db.add(InvoiceItem(purchase_invoice_id=inv.id, **l))
    db.flush()

    ip = get_client_ip(request)
    wf = find_matching_workflow(db, mod_code, "purchase_invoice", grand_total)
    can_approve = has_function_permission(db, current_user, mod_code, f"approve_{mod_code}", "approve")

    if payload.post_immediately and not wf and can_approve:
        post_purchase_invoice(db, inv, current_user, ip)
    elif payload.submit_for_approval or (payload.post_immediately and (wf or not can_approve)):
        inv.status = "pending_approval"
        if wf:
            submit_for_approval(
                db,
                workflow=wf,
                module_code=mod_code,
                document_type="purchase_invoice",
                document_id=inv.id,
                document_number=inv.invoice_number,
                amount=inv.total_amount,
                requested_by=current_user.id,
            )

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CREATE",
        module=mod_code,
        record_id=inv.id,
        record_type="purchase_invoice",
        updated_values={"invoice_number": inv.invoice_number, "total_amount": str(grand_total), "status": inv.status},
        ip_address=ip,
    )
    db.commit()
    db.refresh(inv)
    return _serialize_purchase_invoice(inv)


@router.post("/invoices/{invoice_id}/submit")
def submit_purchase_invoice(
    invoice_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = db.query(PurchaseInvoice).filter(PurchaseInvoice.id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    mod_code = "purchase_returns" if inv.is_return else "purchase_invoice"
    if not has_function_permission(db, current_user, mod_code, f"edit_{mod_code}", "edit"):
        raise HTTPException(status_code=403, detail=f"Permission denied: {mod_code}.edit")
    if inv.status not in ("draft", "rejected"):
        raise HTTPException(status_code=400, detail="Only draft/rejected invoices can be submitted")

    inv.status = "pending_approval"
    wf = find_matching_workflow(db, mod_code, "purchase_invoice", inv.total_amount)
    if wf:
        submit_for_approval(
            db,
            workflow=wf,
            module_code=mod_code,
            document_type="purchase_invoice",
            document_id=inv.id,
            document_number=inv.invoice_number,
            amount=inv.total_amount,
            requested_by=current_user.id,
        )
    db.commit()
    db.refresh(inv)
    return _serialize_purchase_invoice(inv)


@router.post("/invoices/{invoice_id}/approve")
def approve_purchase_invoice(
    invoice_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = db.query(PurchaseInvoice).filter(PurchaseInvoice.id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    mod_code = "purchase_returns" if inv.is_return else "purchase_invoice"
    if not has_function_permission(db, current_user, mod_code, f"approve_{mod_code}", "approve"):
        raise HTTPException(status_code=403, detail=f"Permission denied: {mod_code}.approve")

    ip = get_client_ip(request)
    req = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.document_type == "purchase_invoice",
            ApprovalRequest.document_id == inv.id,
            ApprovalRequest.status == "pending",
        )
        .first()
    )
    if req:
        res = process_approval_action(db, req=req, user=current_user, action="approve", ip_address=ip)
        if res["fully_approved"]:
            inv.status = "approved"
            if res["should_post"]:
                post_purchase_invoice(db, inv, current_user, ip)
    else:
        post_purchase_invoice(db, inv, current_user, ip)
    db.commit()
    db.refresh(inv)
    return _serialize_purchase_invoice(inv)


@router.post("/invoices/{invoice_id}/reject")
def reject_purchase_invoice(
    invoice_id: int,
    request: Request,
    reason: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = db.query(PurchaseInvoice).filter(PurchaseInvoice.id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    mod_code = "purchase_returns" if inv.is_return else "purchase_invoice"
    if not has_function_permission(db, current_user, mod_code, f"reject_{mod_code}", "reject"):
        raise HTTPException(status_code=403, detail=f"Permission denied: {mod_code}.reject")
    req = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.document_type == "purchase_invoice",
            ApprovalRequest.document_id == inv.id,
            ApprovalRequest.status == "pending",
        )
        .first()
    )
    if req:
        process_approval_action(db, req=req, user=current_user, action="reject", comments=reason, ip_address=get_client_ip(request))
    inv.status = "rejected"
    db.commit()
    db.refresh(inv)
    return _serialize_purchase_invoice(inv)


@router.post("/invoices/{invoice_id}/cancel")
def cancel_purchase_invoice(
    invoice_id: int,
    request: Request,
    current_user: User = Depends(require_permission("purchase_invoice", "cancel")),
    db: Session = Depends(get_db),
):
    inv = db.query(PurchaseInvoice).filter(PurchaseInvoice.id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if inv.voucher_id:
        v = db.query(Voucher).filter(Voucher.id == inv.voucher_id).first()
        if v and v.status != "cancelled":
            reverse_and_cancel_voucher(db, v, current_user.id, current_user.username, reason=f"Cancelled Purchase Invoice {inv.invoice_number}", ip_address=get_client_ip(request))
    inv.status = "cancelled"
    db.commit()
    db.refresh(inv)
    return _serialize_purchase_invoice(inv)


@router.post("/invoices/{invoice_id}/record-payment")
def record_purchase_payment(
    invoice_id: int,
    payload: InvoicePaymentCreate,
    request: Request,
    current_user: User = Depends(require_permission("payment_vouchers", "create")),
    db: Session = Depends(get_db),
):
    inv = db.query(PurchaseInvoice).filter(PurchaseInvoice.id == invoice_id).first()
    if not inv or inv.status != "posted":
        raise HTTPException(status_code=400, detail="Only posted purchase invoices can be paid")
    amt = d2(payload.amount)
    outstanding = d2(inv.total_amount) - d2(inv.paid_amount)
    if amt <= 0 or amt > outstanding:
        raise HTTPException(status_code=400, detail=f"Payment amount must be between 0.01 and {outstanding}")

    supplier = db.query(Supplier).filter(Supplier.id == inv.supplier_id).first()
    voucher = create_voucher_record(
        db,
        company_id=inv.company_id,
        financial_year_id=inv.financial_year_id,
        voucher_type_code="payment",
        voucher_date=payload.payment_date,
        entries=[
            {"ledger_id": supplier.ledger_id, "entry_type": "Dr", "amount": amt, "narration": f"Payment for {inv.invoice_number}"},
            {"ledger_id": payload.bank_or_cash_ledger_id, "entry_type": "Cr", "amount": amt, "narration": f"Paid {inv.invoice_number}"},
        ],
        user_id=current_user.id,
        username=current_user.username,
        reference_number=inv.invoice_number,
        narration=payload.narration or f"Supplier payment against {inv.invoice_number}",
        initial_status="posted",
        ip_address=get_client_ip(request),
    )
    inv.paid_amount = d2(inv.paid_amount) + amt
    db.commit()
    return {"voucher_id": voucher.id, "voucher_number": voucher.voucher_number, "paid_amount": float(inv.paid_amount)}
