from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_permission
from app.core.audit import record_audit_log
from app.core.database import get_db
from app.models.accounting import Ledger, LedgerGroup, Voucher
from app.models.admin import User
from app.models.operations import Customer, InvoiceItem, SalesInvoice, SalesOrder
from app.models.workflow import ApprovalRequest
from app.schemas.operations import (
    CustomerCreate,
    CustomerUpdate,
    InvoicePaymentCreate,
    SalesInvoiceCreate,
    SalesOrderCreate,
)
from app.services.accounting_service import (
    create_voucher_record,
    d2,
    reverse_and_cancel_voucher,
    validate_financial_year,
)
from app.services.operations_service import compute_invoice_lines, post_sales_invoice
from app.services.permission_service import has_function_permission
from app.services.workflow_service import (
    find_matching_workflow,
    process_approval_action,
    submit_for_approval,
)

router = APIRouter(prefix="/api/sales", tags=["Sales"])


@router.get("/customers")
def list_customers(
    company_id: int = Query(1),
    current_user: User = Depends(require_permission("customer_management", "view")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Customer)
        .filter(Customer.company_id == company_id, Customer.is_archived == False)
        .order_by(Customer.name)
        .all()
    )
    return [
        {
            "id": c.id,
            "name": c.name,
            "code": c.code,
            "email": c.email,
            "phone": c.phone,
            "gstin": c.gstin,
            "billing_address": c.billing_address,
            "shipping_address": c.shipping_address,
            "state": c.state,
            "ledger_id": c.ledger_id,
            "credit_limit": float(c.credit_limit),
        }
        for c in rows
    ]


@router.post("/customers")
def create_customer(
    payload: CustomerCreate,
    request: Request,
    current_user: User = Depends(require_permission("customer_management", "create")),
    db: Session = Depends(get_db),
):
    if db.query(Customer).filter(Customer.company_id == payload.company_id, Customer.name == payload.name).first():
        raise HTTPException(status_code=400, detail="Customer already exists")

    debtors_group = (
        db.query(LedgerGroup)
        .filter(LedgerGroup.company_id == payload.company_id, LedgerGroup.code == "SUNDRY_DEBTORS")
        .first()
    )
    if not debtors_group:
        raise HTTPException(status_code=400, detail="Sundry Debtors ledger group missing")

    ledger = db.query(Ledger).filter(Ledger.company_id == payload.company_id, Ledger.name == payload.name).first()
    if not ledger:
        ledger = Ledger(
            company_id=payload.company_id,
            name=payload.name,
            code=payload.code,
            group_id=debtors_group.id,
            gstin=payload.gstin,
            state=payload.state,
            credit_limit=d2(payload.credit_limit),
        )
        db.add(ledger)
        db.flush()

    c = Customer(
        company_id=payload.company_id,
        name=payload.name,
        code=payload.code,
        email=payload.email,
        phone=payload.phone,
        gstin=payload.gstin,
        billing_address=payload.billing_address,
        shipping_address=payload.shipping_address,
        state=payload.state,
        ledger_id=ledger.id,
        credit_limit=d2(payload.credit_limit),
    )
    db.add(c)
    db.flush()
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CREATE",
        module="customer_management",
        record_id=c.id,
        record_type="customer",
        updated_values={"name": c.name},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": c.id, "name": c.name, "ledger_id": c.ledger_id}


@router.put("/customers/{customer_id}")
def update_customer(
    customer_id: int,
    payload: CustomerUpdate,
    request: Request,
    current_user: User = Depends(require_permission("customer_management", "edit")),
    db: Session = Depends(get_db),
):
    c = db.query(Customer).filter(Customer.id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    for f, v in payload.model_dump(exclude_unset=True).items():
        setattr(c, f, d2(v) if f == "credit_limit" else v)
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="UPDATE",
        module="customer_management",
        record_id=c.id,
        record_type="customer",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": c.id, "name": c.name}


@router.delete("/customers/{customer_id}")
def archive_customer(
    customer_id: int,
    current_user: User = Depends(require_permission("customer_management", "delete")),
    db: Session = Depends(get_db),
):
    c = db.query(Customer).filter(Customer.id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    c.is_archived = True
    db.commit()
    return {"ok": True}


# --- Sales Orders ---

@router.get("/orders")
def list_sales_orders(
    company_id: int = Query(1),
    current_user: User = Depends(require_permission("sales_order", "view")),
    db: Session = Depends(get_db),
):
    rows = db.query(SalesOrder).filter(SalesOrder.company_id == company_id).order_by(SalesOrder.id.desc()).all()
    return [
        {
            "id": o.id,
            "order_number": o.order_number,
            "order_date": o.order_date.isoformat(),
            "customer_id": o.customer_id,
            "customer_name": o.customer.name if o.customer else "",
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
def create_sales_order(
    payload: SalesOrderCreate,
    current_user: User = Depends(require_permission("sales_order", "create")),
    db: Session = Depends(get_db),
):
    count = db.query(SalesOrder).filter(SalesOrder.company_id == payload.company_id).count()
    lines, _, _, _, total = compute_invoice_lines([i.model_dump() for i in payload.items])
    order = SalesOrder(
        company_id=payload.company_id,
        financial_year_id=payload.financial_year_id,
        order_number=f"SO-{count + 1:05d}",
        order_date=payload.order_date,
        customer_id=payload.customer_id,
        status="confirmed",
        total_amount=total,
        notes=payload.notes,
        created_by=current_user.id,
    )
    db.add(order)
    db.flush()
    for l in lines:
        db.add(InvoiceItem(sales_order_id=order.id, **l))
    db.commit()
    return {"id": order.id, "order_number": order.order_number, "total_amount": float(order.total_amount)}


# --- Sales Invoices & Returns ---

def _serialize_sales_invoice(inv: SalesInvoice) -> dict:
    return {
        "id": inv.id,
        "invoice_number": inv.invoice_number,
        "invoice_date": inv.invoice_date.isoformat(),
        "due_date": inv.due_date.isoformat() if inv.due_date else None,
        "customer_id": inv.customer_id,
        "customer_name": inv.customer.name if inv.customer else "",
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
def list_sales_invoices(
    company_id: int = Query(1),
    is_return: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mod_code = "sales_returns" if is_return else "sales_invoice"
    if not has_function_permission(db, current_user, mod_code, f"view_{mod_code}", "view"):
        raise HTTPException(status_code=403, detail=f"Permission denied: {mod_code}.view")

    rows = (
        db.query(SalesInvoice)
        .filter(SalesInvoice.company_id == company_id, SalesInvoice.is_return == is_return)
        .order_by(SalesInvoice.invoice_date.desc(), SalesInvoice.id.desc())
        .all()
    )
    return [_serialize_sales_invoice(inv) for inv in rows]


@router.post("/invoices")
def create_sales_invoice(
    payload: SalesInvoiceCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mod_code = "sales_returns" if payload.is_return else "sales_invoice"
    if not has_function_permission(db, current_user, mod_code, f"create_{mod_code}", "create"):
        raise HTTPException(status_code=403, detail=f"Permission denied: {mod_code}.create")

    validate_financial_year(db, payload.company_id, payload.financial_year_id, payload.invoice_date)
    customer = db.query(Customer).filter(Customer.id == payload.customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    lines, subtotal, disc_total, tax_total, grand_total = compute_invoice_lines(
        [i.model_dump() for i in payload.items]
    )
    prefix = "SR" if payload.is_return else "INV"
    count = db.query(SalesInvoice).filter(SalesInvoice.company_id == payload.company_id, SalesInvoice.is_return == payload.is_return).count()
    inv_num = f"{prefix}-{count + 1:05d}"

    inv = SalesInvoice(
        company_id=payload.company_id,
        financial_year_id=payload.financial_year_id,
        invoice_number=inv_num,
        invoice_date=payload.invoice_date,
        due_date=payload.due_date,
        customer_id=payload.customer_id,
        sales_order_id=payload.sales_order_id,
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
        db.add(InvoiceItem(sales_invoice_id=inv.id, **l))
    db.flush()

    ip = get_client_ip(request)
    wf = find_matching_workflow(db, mod_code, "sales_invoice", grand_total)
    can_approve = has_function_permission(db, current_user, mod_code, f"approve_{mod_code}", "approve")

    if payload.post_immediately and not wf and can_approve:
        post_sales_invoice(db, inv, current_user, ip)
    elif payload.submit_for_approval or (payload.post_immediately and (wf or not can_approve)):
        inv.status = "pending_approval"
        if wf:
            submit_for_approval(
                db,
                workflow=wf,
                module_code=mod_code,
                document_type="sales_invoice",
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
        record_type="sales_invoice",
        updated_values={"invoice_number": inv.invoice_number, "total_amount": str(grand_total), "status": inv.status},
        ip_address=ip,
    )
    db.commit()
    db.refresh(inv)
    return _serialize_sales_invoice(inv)


@router.post("/invoices/{invoice_id}/approve")
def approve_sales_invoice(
    invoice_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = db.query(SalesInvoice).filter(SalesInvoice.id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    mod_code = "sales_returns" if inv.is_return else "sales_invoice"
    if not has_function_permission(db, current_user, mod_code, f"approve_{mod_code}", "approve"):
        raise HTTPException(status_code=403, detail=f"Permission denied: {mod_code}.approve")

    ip = get_client_ip(request)
    req = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.document_type == "sales_invoice",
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
                post_sales_invoice(db, inv, current_user, ip)
    else:
        post_sales_invoice(db, inv, current_user, ip)
    db.commit()
    db.refresh(inv)
    return _serialize_sales_invoice(inv)


@router.post("/invoices/{invoice_id}/reject")
def reject_sales_invoice(
    invoice_id: int,
    request: Request,
    reason: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = db.query(SalesInvoice).filter(SalesInvoice.id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    mod_code = "sales_returns" if inv.is_return else "sales_invoice"
    if not has_function_permission(db, current_user, mod_code, f"reject_{mod_code}", "reject"):
        raise HTTPException(status_code=403, detail=f"Permission denied: {mod_code}.reject")
    req = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.document_type == "sales_invoice",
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
    return _serialize_sales_invoice(inv)


@router.post("/invoices/{invoice_id}/cancel")
def cancel_sales_invoice(
    invoice_id: int,
    request: Request,
    current_user: User = Depends(require_permission("sales_invoice", "cancel")),
    db: Session = Depends(get_db),
):
    inv = db.query(SalesInvoice).filter(SalesInvoice.id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if inv.voucher_id:
        v = db.query(Voucher).filter(Voucher.id == inv.voucher_id).first()
        if v and v.status != "cancelled":
            reverse_and_cancel_voucher(db, v, current_user.id, current_user.username, reason=f"Cancelled Sales Invoice {inv.invoice_number}", ip_address=get_client_ip(request))
    inv.status = "cancelled"
    db.commit()
    db.refresh(inv)
    return _serialize_sales_invoice(inv)


@router.post("/invoices/{invoice_id}/record-receipt")
def record_sales_receipt(
    invoice_id: int,
    payload: InvoicePaymentCreate,
    request: Request,
    current_user: User = Depends(require_permission("receipt_vouchers", "create")),
    db: Session = Depends(get_db),
):
    inv = db.query(SalesInvoice).filter(SalesInvoice.id == invoice_id).first()
    if not inv or inv.status != "posted":
        raise HTTPException(status_code=400, detail="Only posted invoices can receive payments")
    amt = d2(payload.amount)
    outstanding = d2(inv.total_amount) - d2(inv.paid_amount)
    if amt <= 0 or amt > outstanding:
        raise HTTPException(status_code=400, detail=f"Receipt amount must be between 0.01 and {outstanding}")

    customer = db.query(Customer).filter(Customer.id == inv.customer_id).first()
    voucher = create_voucher_record(
        db,
        company_id=inv.company_id,
        financial_year_id=inv.financial_year_id,
        voucher_type_code="receipt",
        voucher_date=payload.payment_date,
        entries=[
            {"ledger_id": payload.bank_or_cash_ledger_id, "entry_type": "Dr", "amount": amt, "narration": f"Receipt for {inv.invoice_number}"},
            {"ledger_id": customer.ledger_id, "entry_type": "Cr", "amount": amt, "narration": f"Against {inv.invoice_number}"},
        ],
        user_id=current_user.id,
        username=current_user.username,
        reference_number=inv.invoice_number,
        narration=payload.narration or f"Customer receipt against {inv.invoice_number}",
        initial_status="posted",
        ip_address=get_client_ip(request),
    )
    inv.paid_amount = d2(inv.paid_amount) + amt
    db.commit()
    return {"voucher_id": voucher.id, "voucher_number": voucher.voucher_number, "paid_amount": float(inv.paid_amount)}
