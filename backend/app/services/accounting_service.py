from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Tuple
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.audit import record_audit_log
from app.models.accounting import (
    FinancialYear,
    Ledger,
    LedgerGroup,
    Voucher,
    VoucherEntry,
    VoucherType,
)

Q2 = Decimal("0.01")


def d2(val) -> Decimal:
    return Decimal(str(val or 0)).quantize(Q2, rounding=ROUND_HALF_UP)


VOUCHER_TYPE_TO_MODULE = {
    "payment": "payment_vouchers",
    "receipt": "receipt_vouchers",
    "contra": "contra_vouchers",
    "journal": "journal_entries",
    "debit_note": "journal_entries",
    "credit_note": "journal_entries",
    "sales": "sales_invoice",
    "purchase": "purchase_invoice",
}


def validate_voucher_entries(entries: List[dict]) -> Tuple[Decimal, Decimal]:
    if not entries or len(entries) < 2:
        raise HTTPException(status_code=400, detail="A double-entry voucher requires at least 2 entries")
    total_dr = Decimal("0.00")
    total_cr = Decimal("0.00")
    for e in entries:
        amt = d2(e["amount"])
        if amt <= Decimal("0.00"):
            raise HTTPException(status_code=400, detail="Entry amount must be greater than zero")
        etype = e["entry_type"]
        if etype == "Dr":
            total_dr += amt
        elif etype == "Cr":
            total_cr += amt
        else:
            raise HTTPException(status_code=400, detail=f"Invalid entry_type '{etype}'. Must be Dr or Cr.")

    total_dr = d2(total_dr)
    total_cr = d2(total_cr)
    if total_dr != total_cr:
        raise HTTPException(
            status_code=400,
            detail=f"Double-entry validation failed: Total Debit ({total_dr}) != Total Credit ({total_cr})",
        )
    if total_dr <= Decimal("0.00"):
        raise HTTPException(status_code=400, detail="Voucher total must be greater than zero")
    return total_dr, total_cr


def generate_voucher_number(db: Session, vtype: VoucherType) -> str:
    num_str = f"{vtype.prefix}-{vtype.next_number:05d}"
    vtype.next_number += 1
    db.flush()
    return num_str


def validate_financial_year(db: Session, company_id: int, fy_id: int, txn_date: date) -> FinancialYear:
    fy = (
        db.query(FinancialYear)
        .filter(FinancialYear.id == fy_id, FinancialYear.company_id == company_id)
        .first()
    )
    if not fy:
        raise HTTPException(status_code=404, detail="Financial year not found")
    if fy.is_closed:
        raise HTTPException(status_code=400, detail=f"Financial year '{fy.name}' is closed")
    if not (fy.start_date <= txn_date <= fy.end_date):
        raise HTTPException(
            status_code=400,
            detail=f"Transaction date {txn_date} is outside financial year '{fy.name}' ({fy.start_date} to {fy.end_date})",
        )
    return fy


def create_voucher_record(
    db: Session,
    *,
    company_id: int,
    financial_year_id: int,
    voucher_type_code: str,
    voucher_date: date,
    entries: List[dict],
    user_id: int,
    username: str,
    reference_number: Optional[str] = None,
    narration: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    initial_status: str = "draft",
    ip_address: Optional[str] = None,
) -> Voucher:
    if idempotency_key:
        existing = db.query(Voucher).filter(Voucher.idempotency_key == idempotency_key).first()
        if existing:
            return existing

    validate_financial_year(db, company_id, financial_year_id, voucher_date)
    vtype = db.query(VoucherType).filter(VoucherType.code == voucher_type_code, VoucherType.is_active == True).first()
    if not vtype:
        raise HTTPException(status_code=404, detail=f"Voucher type '{voucher_type_code}' not found")

    total_dr, _ = validate_voucher_entries(entries)

    # Verify all ledgers exist and belong to company
    ledger_ids = {e["ledger_id"] for e in entries}
    ledgers = db.query(Ledger).filter(Ledger.id.in_(ledger_ids), Ledger.company_id == company_id, Ledger.is_archived == False).all()
    if len(ledgers) != len(ledger_ids):
        raise HTTPException(status_code=400, detail="One or more ledgers are invalid or archived")

    vnum = generate_voucher_number(db, vtype)
    voucher = Voucher(
        company_id=company_id,
        financial_year_id=financial_year_id,
        voucher_type_id=vtype.id,
        voucher_number=vnum,
        voucher_date=voucher_date,
        reference_number=reference_number,
        narration=narration,
        total_amount=total_dr,
        status=initial_status,
        idempotency_key=idempotency_key,
        created_by=user_id,
    )
    if initial_status == "posted":
        voucher.posted_by = user_id
        voucher.posted_at = datetime.now(timezone.utc)
        voucher.approved_by = user_id

    db.add(voucher)
    db.flush()

    for e in entries:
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

    record_audit_log(
        db,
        user_id=user_id,
        username=username,
        action="CREATE_VOUCHER",
        module=VOUCHER_TYPE_TO_MODULE.get(voucher_type_code, "accounting"),
        record_id=voucher.id,
        record_type="voucher",
        updated_values={"voucher_number": vnum, "total_amount": str(total_dr), "status": initial_status},
        ip_address=ip_address,
    )
    db.flush()
    return voucher


def post_voucher(db: Session, voucher: Voucher, user_id: int, username: str, ip_address: Optional[str] = None) -> Voucher:
    if voucher.status == "posted":
        return voucher
    if voucher.status == "cancelled":
        raise HTTPException(status_code=400, detail="Cancelled voucher cannot be posted")

    validate_financial_year(db, voucher.company_id, voucher.financial_year_id, voucher.voucher_date)
    entries = [{"entry_type": e.entry_type, "amount": e.amount} for e in voucher.entries]
    validate_voucher_entries(entries)

    voucher.status = "posted"
    voucher.posted_by = user_id
    voucher.posted_at = datetime.now(timezone.utc)
    if not voucher.approved_by:
        voucher.approved_by = user_id

    record_audit_log(
        db,
        user_id=user_id,
        username=username,
        action="POST_VOUCHER",
        module=VOUCHER_TYPE_TO_MODULE.get(voucher.voucher_type.code, "accounting"),
        record_id=voucher.id,
        record_type="voucher",
        updated_values={"status": "posted", "voucher_number": voucher.voucher_number},
        ip_address=ip_address,
    )
    db.flush()
    return voucher


def reverse_and_cancel_voucher(
    db: Session,
    voucher: Voucher,
    user_id: int,
    username: str,
    reason: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> Tuple[Voucher, Optional[Voucher]]:
    if voucher.status == "cancelled":
        raise HTTPException(status_code=400, detail="Voucher is already cancelled")

    reversal_voucher = None
    if voucher.status == "posted":
        # Create an explicit reversal voucher instead of silently deleting/editing posted records
        reversed_entries = [
            {
                "ledger_id": e.ledger_id,
                "cost_centre_id": e.cost_centre_id,
                "entry_type": "Cr" if e.entry_type == "Dr" else "Dr",
                "amount": e.amount,
                "narration": f"Reversal of {voucher.voucher_number}: {e.narration or ''}".strip(),
            }
            for e in voucher.entries
        ]
        reversal_voucher = create_voucher_record(
            db,
            company_id=voucher.company_id,
            financial_year_id=voucher.financial_year_id,
            voucher_type_code=voucher.voucher_type.code,
            voucher_date=date.today(),
            entries=reversed_entries,
            user_id=user_id,
            username=username,
            reference_number=f"REV-{voucher.voucher_number}",
            narration=f"Reversal entry for {voucher.voucher_number}. {reason or ''}".strip(),
            initial_status="posted",
            ip_address=ip_address,
        )
        reversal_voucher.reversed_voucher_id = voucher.id

    voucher.status = "cancelled"
    voucher.cancelled_by = user_id
    voucher.cancelled_at = datetime.now(timezone.utc)

    record_audit_log(
        db,
        user_id=user_id,
        username=username,
        action="CANCEL_VOUCHER",
        module=VOUCHER_TYPE_TO_MODULE.get(voucher.voucher_type.code, "accounting"),
        record_id=voucher.id,
        record_type="voucher",
        updated_values={
            "status": "cancelled",
            "reversal_voucher_id": reversal_voucher.id if reversal_voucher else None,
            "reason": reason,
        },
        ip_address=ip_address,
    )
    db.flush()
    return voucher, reversal_voucher


def compute_ledger_balances(
    db: Session,
    company_id: int,
    as_of_date: Optional[date] = None,
    financial_year_id: Optional[int] = None,
) -> Dict[int, dict]:
    """Compute accurate opening, period Dr/Cr, and closing balance for all ledgers using Decimal."""
    ledgers = (
        db.query(Ledger)
        .filter(Ledger.company_id == company_id, Ledger.is_archived == False)
        .all()
    )
    groups = {g.id: g for g in db.query(LedgerGroup).filter(LedgerGroup.company_id == company_id).all()}

    q = (
        db.query(VoucherEntry, Voucher)
        .join(Voucher, Voucher.id == VoucherEntry.voucher_id)
        .filter(Voucher.company_id == company_id, Voucher.status == "posted")
    )
    if financial_year_id:
        q = q.filter(Voucher.financial_year_id == financial_year_id)
    if as_of_date:
        q = q.filter(Voucher.voucher_date <= as_of_date)

    ledger_txns: Dict[int, Tuple[Decimal, Decimal]] = {}
    for entry, _ in q.all():
        dr, cr = ledger_txns.get(entry.ledger_id, (Decimal("0.00"), Decimal("0.00")))
        if entry.entry_type == "Dr":
            dr += d2(entry.amount)
        else:
            cr += d2(entry.amount)
        ledger_txns[entry.ledger_id] = (dr, cr)

    results: Dict[int, dict] = {}
    for l in ledgers:
        ob = d2(l.opening_balance)
        ob_signed = ob if l.opening_balance_type == "Dr" else -ob
        dr_total, cr_total = ledger_txns.get(l.id, (Decimal("0.00"), Decimal("0.00")))
        closing_signed = ob_signed + dr_total - cr_total
        closing_type = "Dr" if closing_signed >= Decimal("0.00") else "Cr"
        grp = groups.get(l.group_id)
        results[l.id] = {
            "ledger_id": l.id,
            "name": l.name,
            "code": l.code,
            "group_id": l.group_id,
            "group_name": grp.name if grp else "",
            "nature": grp.nature if grp else "",
            "affects_gross_profit": grp.affects_gross_profit if grp else False,
            "opening_balance": ob,
            "opening_balance_type": l.opening_balance_type,
            "debit_total": dr_total,
            "credit_total": cr_total,
            "closing_balance": abs(closing_signed),
            "closing_balance_type": closing_type,
            "closing_signed": closing_signed,
        }
    return results
