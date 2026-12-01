from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.audit import record_audit_log
from app.models.admin import SystemSetting, User
from app.models.inventory import Godown, StockBatch, StockItem, StockMovement
from app.services.accounting_service import d2
from app.services.permission_service import check_godown_access, get_allowed_godown_ids

Q4 = Decimal("0.0001")


def d4(val) -> Decimal:
    return Decimal(str(val or 0)).quantize(Q4, rounding=ROUND_HALF_UP)


def is_negative_stock_allowed(db: Session) -> bool:
    s = db.query(SystemSetting).filter(SystemSetting.key == "allow_negative_stock").first()
    return bool(s and str(s.value).lower() in ("true", "1", "yes"))


def compute_item_godown_stock(
    db: Session,
    company_id: int,
    stock_item_id: Optional[int] = None,
    allowed_godown_ids: Optional[List[int]] = None,
) -> Dict[tuple, Decimal]:
    """Returns {(stock_item_id, godown_id): Decimal_qty} across posted movements."""
    q = db.query(StockMovement).filter(
        StockMovement.company_id == company_id,
        StockMovement.status == "posted",
    )
    if stock_item_id is not None:
        q = q.filter(StockMovement.stock_item_id == stock_item_id)

    balances: Dict[tuple, Decimal] = {}
    for m in q.all():
        qty = d4(m.quantity)
        if m.movement_type == "inward" and m.destination_godown_id:
            if allowed_godown_ids is None or m.destination_godown_id in allowed_godown_ids:
                k = (m.stock_item_id, m.destination_godown_id)
                balances[k] = balances.get(k, Decimal("0.0000")) + qty
        elif m.movement_type == "outward" and m.source_godown_id:
            if allowed_godown_ids is None or m.source_godown_id in allowed_godown_ids:
                k = (m.stock_item_id, m.source_godown_id)
                balances[k] = balances.get(k, Decimal("0.0000")) - qty
        elif m.movement_type == "transfer":
            if m.source_godown_id and (allowed_godown_ids is None or m.source_godown_id in allowed_godown_ids):
                ks = (m.stock_item_id, m.source_godown_id)
                balances[ks] = balances.get(ks, Decimal("0.0000")) - qty
            if m.destination_godown_id and (allowed_godown_ids is None or m.destination_godown_id in allowed_godown_ids):
                kd = (m.stock_item_id, m.destination_godown_id)
                balances[kd] = balances.get(kd, Decimal("0.0000")) + qty
        elif m.movement_type in ("adjustment", "verification"):
            if m.destination_godown_id and (allowed_godown_ids is None or m.destination_godown_id in allowed_godown_ids):
                kd = (m.stock_item_id, m.destination_godown_id)
                balances[kd] = balances.get(kd, Decimal("0.0000")) + qty
            elif m.source_godown_id and (allowed_godown_ids is None or m.source_godown_id in allowed_godown_ids):
                ks = (m.stock_item_id, m.source_godown_id)
                balances[ks] = balances.get(ks, Decimal("0.0000")) - qty
    return balances


def record_stock_movement(
    db: Session,
    *,
    user: User,
    company_id: int,
    financial_year_id: int,
    movement_type: str,
    stock_item_id: int,
    source_godown_id: Optional[int],
    destination_godown_id: Optional[int],
    quantity: Decimal,
    unit_cost: Decimal,
    movement_date: date,
    batch_number: Optional[str] = None,
    expiry_date: Optional[date] = None,
    reference_voucher_id: Optional[int] = None,
    reference_type: Optional[str] = None,
    reference_number: Optional[str] = None,
    notes: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> StockMovement:
    item = db.query(StockItem).filter(StockItem.id == stock_item_id, StockItem.is_archived == False).first()
    if not item:
        raise HTTPException(status_code=404, detail="Stock item not found")

    qty = d4(quantity)
    if qty <= Decimal("0.0000"):
        raise HTTPException(status_code=400, detail="Quantity must be greater than zero")

    # Enforce Godown access restrictions
    if source_godown_id is not None and not check_godown_access(db, user, source_godown_id):
        raise HTTPException(status_code=403, detail=f"Access denied to source godown #{source_godown_id}")
    if destination_godown_id is not None and not check_godown_access(db, user, destination_godown_id):
        raise HTTPException(status_code=403, detail=f"Access denied to destination godown #{destination_godown_id}")

    if movement_type == "inward" and not destination_godown_id:
        raise HTTPException(status_code=400, detail="Destination godown is required for inward movement")
    if movement_type == "outward" and not source_godown_id:
        raise HTTPException(status_code=400, detail="Source godown is required for outward movement")
    if movement_type == "transfer":
        if not source_godown_id or not destination_godown_id:
            raise HTTPException(status_code=400, detail="Both source and destination godowns are required for transfer")
        if source_godown_id == destination_godown_id:
            raise HTTPException(status_code=400, detail="Source and destination godowns must be different")

    # Negative stock validation for outward/transfer
    if movement_type in ("outward", "transfer") and source_godown_id and not is_negative_stock_allowed(db):
        balances = compute_item_godown_stock(db, company_id, stock_item_id=stock_item_id)
        avail = balances.get((stock_item_id, source_godown_id), Decimal("0.0000"))
        if avail < qty:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient stock for '{item.name}' in godown #{source_godown_id}. Available: {avail}, Requested: {qty}",
            )

    cost = d2(unit_cost if unit_cost > 0 else item.standard_cost)
    total_val = d2(qty * cost)

    batch_id = None
    if batch_number:
        target_gdn = destination_godown_id or source_godown_id
        batch = (
            db.query(StockBatch)
            .filter(
                StockBatch.stock_item_id == stock_item_id,
                StockBatch.godown_id == target_gdn,
                StockBatch.batch_number == batch_number,
            )
            .first()
        )
        if not batch and movement_type in ("inward", "adjustment"):
            batch = StockBatch(
                stock_item_id=stock_item_id,
                godown_id=target_gdn,
                batch_number=batch_number,
                expiry_date=expiry_date,
                quantity_on_hand=Decimal("0.0000"),
                unit_cost=cost,
            )
            db.add(batch)
            db.flush()
        if batch:
            if movement_type == "inward":
                batch.quantity_on_hand = d4(batch.quantity_on_hand) + qty
            elif movement_type == "outward":
                batch.quantity_on_hand = d4(batch.quantity_on_hand) - qty
            batch_id = batch.id

    mv = StockMovement(
        company_id=company_id,
        financial_year_id=financial_year_id,
        movement_type=movement_type,
        stock_item_id=stock_item_id,
        batch_id=batch_id,
        source_godown_id=source_godown_id,
        destination_godown_id=destination_godown_id,
        quantity=qty,
        unit_cost=cost,
        total_value=total_val,
        movement_date=movement_date,
        reference_voucher_id=reference_voucher_id,
        reference_type=reference_type,
        reference_number=reference_number,
        notes=notes,
        status="posted",
        created_by=user.id,
        approved_by=user.id,
    )
    db.add(mv)
    db.flush()

    record_audit_log(
        db,
        user_id=user.id,
        username=user.username,
        action=f"STOCK_{movement_type.upper()}",
        module="inventory",
        record_id=mv.id,
        record_type="stock_movement",
        updated_values={
            "item_id": stock_item_id,
            "qty": str(qty),
            "source_godown_id": source_godown_id,
            "destination_godown_id": destination_godown_id,
        },
        ip_address=ip_address,
    )
    return mv
