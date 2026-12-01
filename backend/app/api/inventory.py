from datetime import date
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_permission
from app.core.audit import record_audit_log
from app.core.database import get_db
from app.models.admin import User
from app.models.inventory import (
    Godown,
    StockBatch,
    StockGroup,
    StockItem,
    StockMovement,
    Unit,
)
from app.schemas.inventory import (
    GodownCreate,
    GodownUpdate,
    StockGroupCreate,
    StockItemCreate,
    StockItemUpdate,
    StockMovementCreate,
    UnitCreate,
)
from app.services.accounting_service import d2
from app.services.inventory_service import (
    compute_item_godown_stock,
    d4,
    record_stock_movement,
)
from app.services.permission_service import (
    check_godown_access,
    get_allowed_godown_ids,
    has_function_permission,
)

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])


MOVEMENT_TO_MODULE = {
    "inward": "stock_inward",
    "outward": "stock_outward",
    "transfer": "stock_transfer",
    "adjustment": "stock_adjustment",
    "verification": "stock_adjustment",
}


# --- Stock Groups & Units ---

@router.get("/groups")
def list_stock_groups(
    company_id: int = Query(1),
    current_user: User = Depends(require_permission("stock_management", "view")),
    db: Session = Depends(get_db),
):
    rows = db.query(StockGroup).filter(StockGroup.company_id == company_id, StockGroup.is_archived == False).all()
    return [{"id": g.id, "name": g.name, "parent_id": g.parent_id} for g in rows]


@router.post("/groups")
def create_stock_group(
    payload: StockGroupCreate,
    current_user: User = Depends(require_permission("stock_management", "create")),
    db: Session = Depends(get_db),
):
    g = StockGroup(**payload.model_dump())
    db.add(g)
    db.commit()
    db.refresh(g)
    return {"id": g.id, "name": g.name}


@router.get("/units")
def list_units(
    company_id: int = Query(1),
    current_user: User = Depends(require_permission("stock_management", "view")),
    db: Session = Depends(get_db),
):
    rows = db.query(Unit).filter(Unit.company_id == company_id, Unit.is_archived == False).all()
    return [{"id": u.id, "name": u.name, "symbol": u.symbol, "decimal_places": u.decimal_places} for u in rows]


@router.post("/units")
def create_unit(
    payload: UnitCreate,
    current_user: User = Depends(require_permission("stock_management", "create")),
    db: Session = Depends(get_db),
):
    u = Unit(**payload.model_dump())
    db.add(u)
    db.commit()
    db.refresh(u)
    return {"id": u.id, "name": u.name, "symbol": u.symbol}


# --- Godowns ---

@router.get("/godowns")
def list_godowns(
    company_id: int = Query(1),
    current_user: User = Depends(require_permission("godown_management", "view")),
    db: Session = Depends(get_db),
):
    allowed = get_allowed_godown_ids(db, current_user)
    q = db.query(Godown).filter(Godown.company_id == company_id, Godown.is_archived == False)
    if allowed is not None:
        if not allowed:
            return []
        q = q.filter(Godown.id.in_(allowed))
    rows = q.order_by(Godown.id).all()
    return [
        {
            "id": g.id,
            "name": g.name,
            "code": g.code,
            "location": g.location,
            "manager_name": g.manager_name,
        }
        for g in rows
    ]


@router.get("/godowns/{godown_id}/stock")
def get_godown_stock(
    godown_id: int,
    company_id: int = Query(1),
    current_user: User = Depends(require_permission("godown_management", "view")),
    db: Session = Depends(get_db),
):
    if not check_godown_access(db, current_user, godown_id):
        raise HTTPException(status_code=403, detail=f"Access denied to godown #{godown_id}")
    g = db.query(Godown).filter(Godown.id == godown_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Godown not found")
    balances = compute_item_godown_stock(db, company_id, allowed_godown_ids=[godown_id])
    items = db.query(StockItem).filter(StockItem.company_id == company_id, StockItem.is_archived == False).all()
    res = []
    for it in items:
        qty = balances.get((it.id, godown_id), Decimal("0.0000"))
        res.append(
            {
                "stock_item_id": it.id,
                "name": it.name,
                "sku": it.sku,
                "unit": it.unit.symbol if it.unit else "",
                "quantity": float(qty),
                "unit_cost": float(it.standard_cost),
                "stock_value": float(d2(qty * d2(it.standard_cost))),
            }
        )
    return {"godown": {"id": g.id, "name": g.name, "code": g.code}, "items": res}


@router.post("/godowns")
def create_godown(
    payload: GodownCreate,
    request: Request,
    current_user: User = Depends(require_permission("godown_management", "create")),
    db: Session = Depends(get_db),
):
    if db.query(Godown).filter(Godown.company_id == payload.company_id, Godown.name == payload.name).first():
        raise HTTPException(status_code=400, detail="Godown already exists")
    g = Godown(**payload.model_dump())
    db.add(g)
    db.flush()
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CREATE",
        module="godown_management",
        record_id=g.id,
        record_type="godown",
        updated_values={"name": g.name, "code": g.code},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": g.id, "name": g.name, "code": g.code}


@router.put("/godowns/{godown_id}")
def update_godown(
    godown_id: int,
    payload: GodownUpdate,
    current_user: User = Depends(require_permission("godown_management", "edit")),
    db: Session = Depends(get_db),
):
    if not check_godown_access(db, current_user, godown_id):
        raise HTTPException(status_code=403, detail=f"Access denied to godown #{godown_id}")
    g = db.query(Godown).filter(Godown.id == godown_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Godown not found")
    for f, v in payload.model_dump(exclude_unset=True).items():
        setattr(g, f, v)
    db.commit()
    return {"id": g.id, "name": g.name}


# --- Stock Items ---

@router.get("/items")
def list_stock_items(
    company_id: int = Query(1),
    current_user: User = Depends(require_permission("stock_management", "view")),
    db: Session = Depends(get_db),
):
    allowed = get_allowed_godown_ids(db, current_user)
    balances = compute_item_godown_stock(db, company_id, allowed_godown_ids=allowed)
    items = db.query(StockItem).filter(StockItem.company_id == company_id, StockItem.is_archived == False).order_by(StockItem.name).all()
    godowns = {g.id: g.name for g in db.query(Godown).filter(Godown.company_id == company_id).all()}

    result = []
    for it in items:
        total_qty = Decimal("0.0000")
        by_godown = []
        for (iid, gid), qty in balances.items():
            if iid == it.id and qty != Decimal("0.0000"):
                total_qty += qty
                by_godown.append({"godown_id": gid, "godown_name": godowns.get(gid, ""), "quantity": float(qty)})

        result.append(
            {
                "id": it.id,
                "name": it.name,
                "sku": it.sku,
                "stock_group_id": it.stock_group_id,
                "stock_group_name": it.stock_group.name if it.stock_group else "",
                "unit_id": it.unit_id,
                "unit_symbol": it.unit.symbol if it.unit else "",
                "hsn_code": it.hsn_code,
                "gst_rate": float(it.gst_rate),
                "standard_cost": float(it.standard_cost),
                "selling_price": float(it.selling_price),
                "reorder_level": float(it.reorder_level),
                "track_batches": it.track_batches,
                "track_expiry": it.track_expiry,
                "quantity_on_hand": float(total_qty),
                "stock_value": float(d2(total_qty * d2(it.standard_cost))),
                "below_reorder": total_qty <= d4(it.reorder_level) and d4(it.reorder_level) > 0,
                "godown_breakdown": by_godown,
            }
        )
    return result


@router.post("/items")
def create_stock_item(
    payload: StockItemCreate,
    request: Request,
    current_user: User = Depends(require_permission("stock_management", "create")),
    db: Session = Depends(get_db),
):
    if db.query(StockItem).filter(StockItem.company_id == payload.company_id, StockItem.sku == payload.sku).first():
        raise HTTPException(status_code=400, detail="SKU already exists")

    item = StockItem(
        company_id=payload.company_id,
        name=payload.name,
        sku=payload.sku,
        stock_group_id=payload.stock_group_id,
        unit_id=payload.unit_id,
        hsn_code=payload.hsn_code,
        gst_rate=d2(payload.gst_rate),
        opening_qty=d4(payload.opening_qty),
        opening_rate=d2(payload.opening_rate),
        standard_cost=d2(payload.standard_cost or payload.opening_rate),
        selling_price=d2(payload.selling_price),
        reorder_level=d4(payload.reorder_level),
        track_batches=payload.track_batches,
        track_expiry=payload.track_expiry,
    )
    db.add(item)
    db.flush()

    if d4(payload.opening_qty) > Decimal("0.0000"):
        gdn_id = payload.opening_godown_id
        if not gdn_id:
            gdn = db.query(Godown).filter(Godown.company_id == payload.company_id, Godown.is_archived == False).first()
            gdn_id = gdn.id if gdn else None
        if gdn_id:
            record_stock_movement(
                db,
                user=current_user,
                company_id=payload.company_id,
                financial_year_id=1,
                movement_type="inward",
                stock_item_id=item.id,
                source_godown_id=None,
                destination_godown_id=gdn_id,
                quantity=d4(payload.opening_qty),
                unit_cost=d2(payload.opening_rate or payload.standard_cost),
                movement_date=date.today(),
                reference_type="opening_stock",
                notes="Opening stock balance",
                ip_address=get_client_ip(request),
            )

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CREATE",
        module="stock_management",
        record_id=item.id,
        record_type="stock_item",
        updated_values={"name": item.name, "sku": item.sku},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": item.id, "name": item.name, "sku": item.sku}


@router.put("/items/{item_id}")
def update_stock_item(
    item_id: int,
    payload: StockItemUpdate,
    current_user: User = Depends(require_permission("stock_management", "edit")),
    db: Session = Depends(get_db),
):
    item = db.query(StockItem).filter(StockItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Stock item not found")
    for f, v in payload.model_dump(exclude_unset=True).items():
        setattr(item, f, v)
    db.commit()
    return {"id": item.id, "name": item.name}


@router.delete("/items/{item_id}")
def archive_stock_item(
    item_id: int,
    current_user: User = Depends(require_permission("stock_management", "delete")),
    db: Session = Depends(get_db),
):
    item = db.query(StockItem).filter(StockItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Stock item not found")
    item.is_archived = True
    db.commit()
    return {"ok": True}


# --- Stock Movements (Inward, Outward, Transfer, Adjustment, Verification) ---

@router.get("/movements")
def list_stock_movements(
    company_id: int = Query(1),
    movement_type: Optional[str] = Query(None),
    godown_id: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mod_code = MOVEMENT_TO_MODULE.get(movement_type, "stock_management") if movement_type else "stock_management"
    if not has_function_permission(db, current_user, mod_code, f"view_{mod_code}", "view"):
        # Fallback check any movement module
        allowed_any = any(
            has_function_permission(db, current_user, m, f"view_{m}", "view")
            for m in set(MOVEMENT_TO_MODULE.values()) | {"stock_management"}
        )
        if not allowed_any and not current_user.is_superuser:
            raise HTTPException(status_code=403, detail=f"Permission denied: {mod_code}.view")

    if godown_id is not None and not check_godown_access(db, current_user, godown_id):
        raise HTTPException(status_code=403, detail=f"Access denied to godown #{godown_id}")

    allowed = get_allowed_godown_ids(db, current_user)
    q = db.query(StockMovement).filter(StockMovement.company_id == company_id)
    if movement_type:
        q = q.filter(StockMovement.movement_type == movement_type)
    if godown_id is not None:
        q = q.filter(
            (StockMovement.source_godown_id == godown_id) | (StockMovement.destination_godown_id == godown_id)
        )
    elif allowed is not None:
        if not allowed:
            return []
        q = q.filter(
            (StockMovement.source_godown_id.in_(allowed)) | (StockMovement.destination_godown_id.in_(allowed))
        )

    rows = q.order_by(StockMovement.movement_date.desc(), StockMovement.id.desc()).limit(200).all()
    return [
        {
            "id": m.id,
            "movement_type": m.movement_type,
            "stock_item_id": m.stock_item_id,
            "stock_item_name": m.stock_item.name if m.stock_item else "",
            "source_godown_id": m.source_godown_id,
            "source_godown_name": m.source_godown.name if m.source_godown else None,
            "destination_godown_id": m.destination_godown_id,
            "destination_godown_name": m.destination_godown.name if m.destination_godown else None,
            "quantity": float(m.quantity),
            "unit_cost": float(m.unit_cost),
            "total_value": float(m.total_value),
            "movement_date": m.movement_date.isoformat(),
            "reference_type": m.reference_type,
            "reference_number": m.reference_number,
            "notes": m.notes,
            "status": m.status,
            "created_by": m.created_by,
            "approved_by": m.approved_by,
        }
        for m in rows
    ]


@router.post("/movements")
def create_stock_movement(
    payload: StockMovementCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mod_code = MOVEMENT_TO_MODULE.get(payload.movement_type, "stock_inward")
    if not has_function_permission(db, current_user, mod_code, f"create_{mod_code}", "create"):
        raise HTTPException(status_code=403, detail=f"Permission denied: {mod_code}.create")

    mv = record_stock_movement(
        db,
        user=current_user,
        company_id=payload.company_id,
        financial_year_id=payload.financial_year_id,
        movement_type=payload.movement_type,
        stock_item_id=payload.stock_item_id,
        source_godown_id=payload.source_godown_id,
        destination_godown_id=payload.destination_godown_id,
        quantity=payload.quantity,
        unit_cost=payload.unit_cost,
        movement_date=payload.movement_date,
        batch_number=payload.batch_number,
        expiry_date=payload.expiry_date,
        reference_type="manual_movement",
        reference_number=payload.reference_number,
        notes=payload.notes,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": mv.id, "movement_type": mv.movement_type, "quantity": float(mv.quantity), "status": mv.status}


@router.get("/batches")
def list_stock_batches(
    current_user: User = Depends(require_permission("stock_management", "view")),
    db: Session = Depends(get_db),
):
    allowed = get_allowed_godown_ids(db, current_user)
    q = db.query(StockBatch)
    if allowed is not None:
        if not allowed:
            return []
        q = q.filter(StockBatch.godown_id.in_(allowed))
    rows = q.all()
    return [
        {
            "id": b.id,
            "stock_item_id": b.stock_item_id,
            "stock_item_name": b.stock_item.name if b.stock_item else "",
            "godown_id": b.godown_id,
            "godown_name": b.godown.name if b.godown else "",
            "batch_number": b.batch_number,
            "expiry_date": b.expiry_date.isoformat() if b.expiry_date else None,
            "quantity_on_hand": float(b.quantity_on_hand),
            "unit_cost": float(b.unit_cost),
        }
        for b in rows
    ]
