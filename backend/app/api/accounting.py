from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_permission
from app.core.audit import record_audit_log
from app.core.database import get_db
from app.models.accounting import (
    Company,
    CostCentre,
    FinancialYear,
    Ledger,
    LedgerGroup,
    Voucher,
    VoucherEntry,
    VoucherType,
)
from app.models.admin import User
from app.models.workflow import ApprovalRequest
from app.schemas.accounting import (
    CompanyCreate,
    CostCentreCreate,
    FinancialYearCreate,
    LedgerCreate,
    LedgerGroupCreate,
    LedgerGroupUpdate,
    LedgerUpdate,
    VoucherCreate,
    VoucherUpdate,
)
from app.services.accounting_service import (
    VOUCHER_TYPE_TO_MODULE,
    compute_ledger_balances,
    create_voucher_record,
    d2,
    post_voucher,
    reverse_and_cancel_voucher,
    validate_voucher_entries,
)
from app.services.permission_service import get_field_permissions, has_function_permission
from app.services.workflow_service import (
    find_matching_workflow,
    process_approval_action,
    submit_for_approval,
)

router = APIRouter(prefix="/api/accounting", tags=["Accounting"])


def _require_voucher_perm(db: Session, user: User, vtype_code: str, action: str):
    mod_code = VOUCHER_TYPE_TO_MODULE.get(vtype_code, "journal_entries")
    fn_code = f"{action}_{mod_code}"
    if not has_function_permission(db, user, mod_code, fn_code, action):
        raise HTTPException(status_code=403, detail=f"Permission denied: {mod_code}.{action}")


# --- Companies & Financial Years ---

@router.get("/companies")
def list_companies(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Company).filter(Company.is_active == True).order_by(Company.id).all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "legal_name": c.legal_name,
            "gstin": c.gstin,
            "pan": c.pan,
            "address": c.address,
            "state": c.state,
            "currency_symbol": c.currency_symbol,
        }
        for c in rows
    ]


@router.post("/companies")
def create_company(
    payload: CompanyCreate,
    request: Request,
    current_user: User = Depends(require_permission("system_settings", "edit")),
    db: Session = Depends(get_db),
):
    if db.query(Company).filter(Company.name == payload.name).first():
        raise HTTPException(status_code=400, detail="Company name already exists")
    c = Company(**payload.model_dump())
    db.add(c)
    db.flush()
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CREATE",
        module="system_settings",
        record_id=c.id,
        record_type="company",
        updated_values={"name": c.name},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": c.id, "name": c.name}


@router.get("/financial-years")
def list_financial_years(
    company_id: int = Query(1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(FinancialYear)
        .filter(FinancialYear.company_id == company_id)
        .order_by(FinancialYear.start_date.desc())
        .all()
    )
    return [
        {
            "id": fy.id,
            "company_id": fy.company_id,
            "name": fy.name,
            "start_date": fy.start_date.isoformat(),
            "end_date": fy.end_date.isoformat(),
            "is_active": fy.is_active,
            "is_closed": fy.is_closed,
        }
        for fy in rows
    ]


@router.post("/financial-years")
def create_financial_year(
    payload: FinancialYearCreate,
    request: Request,
    current_user: User = Depends(require_permission("system_settings", "edit")),
    db: Session = Depends(get_db),
):
    if payload.start_date >= payload.end_date:
        raise HTTPException(status_code=400, detail="start_date must be before end_date")
    fy = FinancialYear(**payload.model_dump())
    db.add(fy)
    db.flush()
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CREATE",
        module="system_settings",
        record_id=fy.id,
        record_type="financial_year",
        updated_values={"name": fy.name},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": fy.id, "name": fy.name}


@router.post("/financial-years/{fy_id}/toggle-close")
def toggle_close_fy(
    fy_id: int,
    current_user: User = Depends(require_permission("system_settings", "configure")),
    db: Session = Depends(get_db),
):
    fy = db.query(FinancialYear).filter(FinancialYear.id == fy_id).first()
    if not fy:
        raise HTTPException(status_code=404, detail="Financial year not found")
    fy.is_closed = not fy.is_closed
    db.commit()
    return {"id": fy.id, "is_closed": fy.is_closed}


# --- Ledger Groups ---

@router.get("/groups")
def list_ledger_groups(
    company_id: int = Query(1),
    current_user: User = Depends(require_permission("group_management", "view")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(LedgerGroup)
        .filter(LedgerGroup.company_id == company_id, LedgerGroup.is_archived == False)
        .order_by(LedgerGroup.id)
        .all()
    )
    return [
        {
            "id": g.id,
            "name": g.name,
            "code": g.code,
            "nature": g.nature,
            "parent_id": g.parent_id,
            "affects_gross_profit": g.affects_gross_profit,
            "is_system": g.is_system,
        }
        for g in rows
    ]


@router.post("/groups")
def create_ledger_group(
    payload: LedgerGroupCreate,
    request: Request,
    current_user: User = Depends(require_permission("group_management", "create")),
    db: Session = Depends(get_db),
):
    if (
        db.query(LedgerGroup)
        .filter(LedgerGroup.company_id == payload.company_id, LedgerGroup.name == payload.name)
        .first()
    ):
        raise HTTPException(status_code=400, detail="Ledger group already exists")
    g = LedgerGroup(**payload.model_dump())
    db.add(g)
    db.flush()
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CREATE",
        module="group_management",
        record_id=g.id,
        record_type="ledger_group",
        updated_values={"name": g.name, "nature": g.nature},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": g.id, "name": g.name, "code": g.code, "nature": g.nature}


@router.put("/groups/{group_id}")
def update_ledger_group(
    group_id: int,
    payload: LedgerGroupUpdate,
    request: Request,
    current_user: User = Depends(require_permission("group_management", "edit")),
    db: Session = Depends(get_db),
):
    g = db.query(LedgerGroup).filter(LedgerGroup.id == group_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Ledger group not found")
    for f in ["name", "nature", "parent_id", "affects_gross_profit", "is_archived"]:
        v = getattr(payload, f)
        if v is not None:
            setattr(g, f, v)
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="UPDATE",
        module="group_management",
        record_id=g.id,
        record_type="ledger_group",
        updated_values={"name": g.name, "nature": g.nature},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": g.id, "name": g.name, "nature": g.nature}


# --- Ledgers ---

@router.get("/ledgers")
def list_ledgers(
    company_id: int = Query(1),
    financial_year_id: Optional[int] = Query(None),
    current_user: User = Depends(require_permission("ledger_management", "view")),
    db: Session = Depends(get_db),
):
    balances = compute_ledger_balances(db, company_id, financial_year_id=financial_year_id)
    ledgers = (
        db.query(Ledger)
        .filter(Ledger.company_id == company_id, Ledger.is_archived == False)
        .order_by(Ledger.name)
        .all()
    )
    field_perms = get_field_permissions(db, current_user, "ledger_management", "ledger")
    res = []
    for l in ledgers:
        bal = balances.get(l.id, {})
        item = {
            "id": l.id,
            "name": l.name,
            "code": l.code,
            "group_id": l.group_id,
            "group_name": bal.get("group_name", ""),
            "nature": bal.get("nature", ""),
            "opening_balance": float(l.opening_balance),
            "opening_balance_type": l.opening_balance_type,
            "closing_balance": float(bal.get("closing_balance", 0)),
            "closing_balance_type": bal.get("closing_balance_type", l.opening_balance_type),
            "gstin": l.gstin,
            "pan": l.pan,
            "state": l.state,
            "credit_limit": float(l.credit_limit),
            "is_bank_account": l.is_bank_account,
            "is_cash_account": l.is_cash_account,
        }
        for fname, fp in field_perms.items():
            if not fp.get("can_view", True) and fname in item:
                item[fname] = None
        res.append(item)
    return res


@router.post("/ledgers")
def create_ledger(
    payload: LedgerCreate,
    request: Request,
    current_user: User = Depends(require_permission("ledger_management", "create")),
    db: Session = Depends(get_db),
):
    if (
        db.query(Ledger)
        .filter(Ledger.company_id == payload.company_id, Ledger.name == payload.name, Ledger.is_archived == False)
        .first()
    ):
        raise HTTPException(status_code=400, detail="Ledger with this name already exists")
    grp = db.query(LedgerGroup).filter(LedgerGroup.id == payload.group_id).first()
    if not grp:
        raise HTTPException(status_code=404, detail="Ledger group not found")

    l = Ledger(
        company_id=payload.company_id,
        name=payload.name,
        code=payload.code,
        group_id=payload.group_id,
        opening_balance=d2(payload.opening_balance),
        opening_balance_type=payload.opening_balance_type,
        gstin=payload.gstin,
        pan=payload.pan,
        state=payload.state,
        credit_limit=d2(payload.credit_limit),
        is_bank_account=payload.is_bank_account,
        is_cash_account=payload.is_cash_account,
    )
    db.add(l)
    db.flush()
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CREATE",
        module="ledger_management",
        record_id=l.id,
        record_type="ledger",
        updated_values={"name": l.name, "opening_balance": str(l.opening_balance)},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": l.id, "name": l.name, "group_id": l.group_id}


@router.put("/ledgers/{ledger_id}")
def update_ledger(
    ledger_id: int,
    payload: LedgerUpdate,
    request: Request,
    current_user: User = Depends(require_permission("ledger_management", "edit")),
    db: Session = Depends(get_db),
):
    l = db.query(Ledger).filter(Ledger.id == ledger_id).first()
    if not l:
        raise HTTPException(status_code=404, detail="Ledger not found")

    field_perms = get_field_permissions(db, current_user, "ledger_management", "ledger")
    data = payload.model_dump(exclude_unset=True)
    for fname, val in data.items():
        fp = field_perms.get(fname)
        if fp and not fp.get("can_edit", True):
            raise HTTPException(status_code=403, detail=f"Field '{fname}' is read-only for your account")
        if fname in ("opening_balance", "credit_limit") and val is not None:
            val = d2(val)
        setattr(l, fname, val)

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="UPDATE",
        module="ledger_management",
        record_id=l.id,
        record_type="ledger",
        updated_values={"name": l.name},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": l.id, "name": l.name, "is_archived": l.is_archived}


@router.delete("/ledgers/{ledger_id}")
def archive_ledger(
    ledger_id: int,
    request: Request,
    current_user: User = Depends(require_permission("ledger_management", "delete")),
    db: Session = Depends(get_db),
):
    l = db.query(Ledger).filter(Ledger.id == ledger_id).first()
    if not l:
        raise HTTPException(status_code=404, detail="Ledger not found")
    l.is_archived = True
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="ARCHIVE",
        module="ledger_management",
        record_id=l.id,
        record_type="ledger",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"ok": True}


# --- Cost Centres ---

@router.get("/cost-centres")
def list_cost_centres(
    company_id: int = Query(1),
    current_user: User = Depends(require_permission("cost_centres", "view")),
    db: Session = Depends(get_db),
):
    rows = db.query(CostCentre).filter(CostCentre.company_id == company_id, CostCentre.is_archived == False).all()
    return [{"id": c.id, "name": c.name, "code": c.code, "parent_id": c.parent_id} for c in rows]


@router.post("/cost-centres")
def create_cost_centre(
    payload: CostCentreCreate,
    current_user: User = Depends(require_permission("cost_centres", "create")),
    db: Session = Depends(get_db),
):
    c = CostCentre(**payload.model_dump())
    db.add(c)
    db.commit()
    db.refresh(c)
    return {"id": c.id, "name": c.name, "code": c.code}


# --- Vouchers ---

@router.get("/voucher-types")
def list_voucher_types(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(VoucherType).filter(VoucherType.is_active == True).all()
    return [
        {"id": vt.id, "name": vt.name, "code": vt.code, "prefix": vt.prefix, "requires_approval": vt.requires_approval}
        for vt in rows
    ]


def _serialize_voucher(v: Voucher) -> dict:
    return {
        "id": v.id,
        "company_id": v.company_id,
        "financial_year_id": v.financial_year_id,
        "voucher_type_code": v.voucher_type.code if v.voucher_type else "",
        "voucher_type_name": v.voucher_type.name if v.voucher_type else "",
        "voucher_number": v.voucher_number,
        "voucher_date": v.voucher_date.isoformat(),
        "reference_number": v.reference_number,
        "narration": v.narration,
        "total_amount": float(v.total_amount),
        "status": v.status,
        "reversed_voucher_id": v.reversed_voucher_id,
        "created_by": v.created_by,
        "posted_at": v.posted_at.isoformat() if v.posted_at else None,
        "entries": [
            {
                "id": e.id,
                "ledger_id": e.ledger_id,
                "ledger_name": e.ledger.name if e.ledger else "",
                "cost_centre_id": e.cost_centre_id,
                "entry_type": e.entry_type,
                "amount": float(e.amount),
                "narration": e.narration,
                "is_reconciled": e.is_reconciled,
                "reconciled_date": e.reconciled_date.isoformat() if e.reconciled_date else None,
            }
            for e in v.entries
        ],
    }


@router.get("/vouchers")
def list_vouchers(
    company_id: int = Query(1),
    financial_year_id: Optional[int] = Query(None),
    voucher_type_code: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if voucher_type_code:
        _require_voucher_perm(db, current_user, voucher_type_code, "view")
    else:
        # Must have view permission on at least one voucher module or registers
        allowed_codes = []
        for vt_code, mod_code in VOUCHER_TYPE_TO_MODULE.items():
            if has_function_permission(db, current_user, mod_code, f"view_{mod_code}", "view"):
                allowed_codes.append(vt_code)
        if not allowed_codes and not current_user.is_superuser:
            raise HTTPException(status_code=403, detail="No permission to view vouchers")

    q = db.query(Voucher).join(VoucherType).filter(Voucher.company_id == company_id)
    if financial_year_id:
        q = q.filter(Voucher.financial_year_id == financial_year_id)
    if voucher_type_code:
        q = q.filter(VoucherType.code == voucher_type_code)
    if status:
        q = q.filter(Voucher.status == status)
    rows = q.order_by(Voucher.voucher_date.desc(), Voucher.id.desc()).limit(200).all()
    return [_serialize_voucher(v) for v in rows]


@router.post("/vouchers")
def create_voucher(
    payload: VoucherCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_voucher_perm(db, current_user, payload.voucher_type_code, "create")
    mod_code = VOUCHER_TYPE_TO_MODULE.get(payload.voucher_type_code, "journal_entries")
    ip = get_client_ip(request)

    entries_data = [e.model_dump() for e in payload.entries]
    total_dr, _ = validate_voucher_entries(entries_data)

    wf = find_matching_workflow(db, mod_code, "voucher", total_dr)
    vtype = db.query(VoucherType).filter(VoucherType.code == payload.voucher_type_code).first()
    requires_app = bool(wf) or (vtype and vtype.requires_approval)

    can_approve_direct = has_function_permission(db, current_user, mod_code, f"approve_{mod_code}", "approve")

    initial_status = "draft"
    if payload.post_immediately and not requires_app and can_approve_direct:
        initial_status = "posted"
    elif payload.submit_for_approval or (payload.post_immediately and (requires_app or not can_approve_direct)):
        initial_status = "pending_approval"

    voucher = create_voucher_record(
        db,
        company_id=payload.company_id,
        financial_year_id=payload.financial_year_id,
        voucher_type_code=payload.voucher_type_code,
        voucher_date=payload.voucher_date,
        entries=entries_data,
        user_id=current_user.id,
        username=current_user.username,
        reference_number=payload.reference_number,
        narration=payload.narration,
        idempotency_key=payload.idempotency_key,
        initial_status=initial_status,
        ip_address=ip,
    )

    if initial_status == "pending_approval" and wf:
        submit_for_approval(
            db,
            workflow=wf,
            module_code=mod_code,
            document_type="voucher",
            document_id=voucher.id,
            document_number=voucher.voucher_number,
            amount=voucher.total_amount,
            requested_by=current_user.id,
        )

    db.commit()
    db.refresh(voucher)
    return _serialize_voucher(voucher)


@router.put("/vouchers/{voucher_id}")
def update_voucher(
    voucher_id: int,
    payload: VoucherUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    voucher = db.query(Voucher).filter(Voucher.id == voucher_id).first()
    if not voucher:
        raise HTTPException(status_code=404, detail="Voucher not found")

    _require_voucher_perm(db, current_user, voucher.voucher_type.code, "edit")
    if voucher.status not in ("draft", "rejected"):
        raise HTTPException(
            status_code=400,
            detail=f"Posted or pending vouchers cannot be modified directly (current status: {voucher.status}). Use reversal for posted vouchers.",
        )

    if payload.voucher_date is not None:
        voucher.voucher_date = payload.voucher_date
    if payload.reference_number is not None:
        voucher.reference_number = payload.reference_number
    if payload.narration is not None:
        voucher.narration = payload.narration
    if payload.entries is not None:
        entries_data = [e.model_dump() for e in payload.entries]
        total_dr, _ = validate_voucher_entries(entries_data)
        db.query(VoucherEntry).filter(VoucherEntry.voucher_id == voucher.id).delete()
        for e in entries_data:
            db.add(
                VoucherEntry(
                    voucher_id=voucher.id,
                    ledger_id=e["ledger_id"],
                    cost_centre_id=e.get("cost_centre_id"),
                    entry_type=e["entry_type"],
                    amount=d2(e["amount"]),
                    narration=e.get("narration"),
                )
            )
        voucher.total_amount = total_dr

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="UPDATE_VOUCHER",
        module=VOUCHER_TYPE_TO_MODULE.get(voucher.voucher_type.code, "accounting"),
        record_id=voucher.id,
        record_type="voucher",
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(voucher)
    return _serialize_voucher(voucher)


@router.post("/vouchers/{voucher_id}/submit")
def submit_voucher_for_approval(
    voucher_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    voucher = db.query(Voucher).filter(Voucher.id == voucher_id).first()
    if not voucher:
        raise HTTPException(status_code=404, detail="Voucher not found")
    _require_voucher_perm(db, current_user, voucher.voucher_type.code, "edit")
    if voucher.status not in ("draft", "rejected"):
        raise HTTPException(status_code=400, detail="Only draft or rejected vouchers can be submitted")

    mod_code = VOUCHER_TYPE_TO_MODULE.get(voucher.voucher_type.code, "journal_entries")
    wf = find_matching_workflow(db, mod_code, "voucher", voucher.total_amount)
    voucher.status = "pending_approval"
    if wf:
        submit_for_approval(
            db,
            workflow=wf,
            module_code=mod_code,
            document_type="voucher",
            document_id=voucher.id,
            document_number=voucher.voucher_number,
            amount=voucher.total_amount,
            requested_by=current_user.id,
        )
    db.commit()
    db.refresh(voucher)
    return _serialize_voucher(voucher)


@router.post("/vouchers/{voucher_id}/approve")
def approve_and_post_voucher(
    voucher_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    voucher = db.query(Voucher).filter(Voucher.id == voucher_id).first()
    if not voucher:
        raise HTTPException(status_code=404, detail="Voucher not found")
    _require_voucher_perm(db, current_user, voucher.voucher_type.code, "approve")
    ip = get_client_ip(request)

    req = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.document_type == "voucher",
            ApprovalRequest.document_id == voucher.id,
            ApprovalRequest.status == "pending",
        )
        .first()
    )
    if req:
        res = process_approval_action(db, req=req, user=current_user, action="approve", ip_address=ip)
        if res["fully_approved"]:
            voucher.status = "approved"
            voucher.approved_by = current_user.id
            if res["should_post"]:
                post_voucher(db, voucher, current_user.id, current_user.username, ip)
    else:
        if voucher.created_by == current_user.id and not current_user.is_superuser:
            # Check if workflow disallows self approval
            mod_code = VOUCHER_TYPE_TO_MODULE.get(voucher.voucher_type.code, "journal_entries")
            wf = find_matching_workflow(db, mod_code, "voucher", voucher.total_amount)
            if wf and not wf.allow_self_approval:
                raise HTTPException(status_code=403, detail="Self-approval is not permitted")
        post_voucher(db, voucher, current_user.id, current_user.username, ip)

    db.commit()
    db.refresh(voucher)
    return _serialize_voucher(voucher)


@router.post("/vouchers/{voucher_id}/reject")
def reject_voucher(
    voucher_id: int,
    request: Request,
    reason: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    voucher = db.query(Voucher).filter(Voucher.id == voucher_id).first()
    if not voucher:
        raise HTTPException(status_code=404, detail="Voucher not found")
    _require_voucher_perm(db, current_user, voucher.voucher_type.code, "reject")
    ip = get_client_ip(request)

    req = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.document_type == "voucher",
            ApprovalRequest.document_id == voucher.id,
            ApprovalRequest.status == "pending",
        )
        .first()
    )
    if req:
        process_approval_action(db, req=req, user=current_user, action="reject", comments=reason, ip_address=ip)
    voucher.status = "rejected"
    db.commit()
    db.refresh(voucher)
    return _serialize_voucher(voucher)


@router.post("/vouchers/{voucher_id}/cancel")
def cancel_voucher(
    voucher_id: int,
    request: Request,
    reason: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    voucher = db.query(Voucher).filter(Voucher.id == voucher_id).first()
    if not voucher:
        raise HTTPException(status_code=404, detail="Voucher not found")
    _require_voucher_perm(db, current_user, voucher.voucher_type.code, "cancel")
    v, rev = reverse_and_cancel_voucher(
        db, voucher, current_user.id, current_user.username, reason=reason, ip_address=get_client_ip(request)
    )
    db.commit()
    db.refresh(v)
    return {
        "voucher": _serialize_voucher(v),
        "reversal_voucher_id": rev.id if rev else None,
        "reversal_voucher_number": rev.voucher_number if rev else None,
    }
