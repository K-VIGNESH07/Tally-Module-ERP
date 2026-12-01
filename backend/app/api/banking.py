from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permission
from app.core.audit import record_audit_log
from app.core.database import get_db
from app.models.accounting import Ledger, LedgerGroup, Voucher, VoucherEntry
from app.models.admin import User
from app.models.operations import BankAccount, Cheque
from app.schemas.operations import (
    BankAccountCreate,
    ChequeCreate,
    ChequeStatusUpdate,
    ReconcileEntryInput,
)
from app.services.accounting_service import compute_ledger_balances, d2

router = APIRouter(prefix="/api/banking", tags=["Banking"])


@router.get("/accounts")
def list_bank_accounts(
    company_id: int = Query(1),
    current_user: User = Depends(require_permission("bank_accounts", "view")),
    db: Session = Depends(get_db),
):
    balances = compute_ledger_balances(db, company_id)
    rows = (
        db.query(BankAccount)
        .filter(BankAccount.company_id == company_id, BankAccount.is_archived == False)
        .all()
    )
    return [
        {
            "id": b.id,
            "ledger_id": b.ledger_id,
            "bank_name": b.bank_name,
            "account_number": b.account_number,
            "ifsc_code": b.ifsc_code,
            "branch": b.branch,
            "account_type": b.account_type,
            "balance": float(balances.get(b.ledger_id, {}).get("closing_balance", 0)),
            "balance_type": balances.get(b.ledger_id, {}).get("closing_balance_type", "Dr"),
        }
        for b in rows
    ]


@router.post("/accounts")
def create_bank_account(
    payload: BankAccountCreate,
    request: Request,
    current_user: User = Depends(require_permission("bank_accounts", "create")),
    db: Session = Depends(get_db),
):
    bank_group = (
        db.query(LedgerGroup)
        .filter(LedgerGroup.company_id == payload.company_id, LedgerGroup.code == "BANK_ACCOUNTS")
        .first()
    )
    if not bank_group:
        raise HTTPException(status_code=400, detail="Bank Accounts group missing")

    ledger = Ledger(
        company_id=payload.company_id,
        name=f"{payload.bank_name} ({payload.account_number[-4:]})",
        group_id=bank_group.id,
        opening_balance=d2(payload.opening_balance),
        opening_balance_type="Dr",
        is_bank_account=True,
    )
    db.add(ledger)
    db.flush()

    acct = BankAccount(
        company_id=payload.company_id,
        ledger_id=ledger.id,
        bank_name=payload.bank_name,
        account_number=payload.account_number,
        ifsc_code=payload.ifsc_code,
        branch=payload.branch,
        account_type=payload.account_type,
    )
    db.add(acct)
    db.flush()
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CREATE",
        module="bank_accounts",
        record_id=acct.id,
        record_type="bank_account",
        updated_values={"bank_name": acct.bank_name, "account_number": acct.account_number},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": acct.id, "ledger_id": acct.ledger_id, "bank_name": acct.bank_name}


@router.get("/reconciliation")
def get_bank_reconciliation(
    ledger_id: int = Query(...),
    current_user: User = Depends(require_permission("bank_reconciliation", "view")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(VoucherEntry, Voucher)
        .join(Voucher, Voucher.id == VoucherEntry.voucher_id)
        .filter(VoucherEntry.ledger_id == ledger_id, Voucher.status == "posted")
        .order_by(Voucher.voucher_date.desc())
        .all()
    )
    return [
        {
            "voucher_entry_id": e.id,
            "voucher_id": v.id,
            "voucher_number": v.voucher_number,
            "voucher_date": v.voucher_date.isoformat(),
            "entry_type": e.entry_type,
            "amount": float(e.amount),
            "narration": e.narration or v.narration,
            "is_reconciled": e.is_reconciled,
            "reconciled_date": e.reconciled_date.isoformat() if e.reconciled_date else None,
        }
        for e, v in rows
    ]


@router.post("/reconciliation")
def mark_bank_reconciliation(
    payload: ReconcileEntryInput,
    current_user: User = Depends(require_permission("bank_reconciliation", "edit")),
    db: Session = Depends(get_db),
):
    entry = db.query(VoucherEntry).filter(VoucherEntry.id == payload.voucher_entry_id).first()
    if not entry:
        raise HTTPException(status_code=404, detail="Voucher entry not found")
    entry.is_reconciled = payload.is_reconciled
    entry.reconciled_date = payload.reconciled_date if payload.is_reconciled else None
    db.commit()
    return {"ok": True, "is_reconciled": entry.is_reconciled}


@router.get("/cheques")
def list_cheques(
    company_id: int = Query(1),
    current_user: User = Depends(require_permission("cheque_management", "view")),
    db: Session = Depends(get_db),
):
    rows = db.query(Cheque).filter(Cheque.company_id == company_id).order_by(Cheque.cheque_date.desc()).all()
    return [
        {
            "id": c.id,
            "bank_account_id": c.bank_account_id,
            "bank_name": c.bank_account.bank_name if c.bank_account else "",
            "cheque_number": c.cheque_number,
            "cheque_date": c.cheque_date.isoformat(),
            "payee_or_payer": c.payee_or_payer,
            "amount": float(c.amount),
            "direction": c.direction,
            "status": c.status,
            "notes": c.notes,
        }
        for c in rows
    ]


@router.post("/cheques")
def create_cheque(
    payload: ChequeCreate,
    current_user: User = Depends(require_permission("cheque_management", "create")),
    db: Session = Depends(get_db),
):
    c = Cheque(
        company_id=payload.company_id,
        bank_account_id=payload.bank_account_id,
        cheque_number=payload.cheque_number,
        cheque_date=payload.cheque_date,
        payee_or_payer=payload.payee_or_payer,
        amount=d2(payload.amount),
        direction=payload.direction,
        notes=payload.notes,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return {"id": c.id, "cheque_number": c.cheque_number, "status": c.status}


@router.put("/cheques/{cheque_id}/status")
def update_cheque_status(
    cheque_id: int,
    payload: ChequeStatusUpdate,
    current_user: User = Depends(require_permission("cheque_management", "edit")),
    db: Session = Depends(get_db),
):
    c = db.query(Cheque).filter(Cheque.id == cheque_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Cheque not found")
    c.status = payload.status
    db.commit()
    return {"id": c.id, "status": c.status}
