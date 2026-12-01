from datetime import date
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel


class StockGroupCreate(BaseModel):
    company_id: int = 1
    name: str
    parent_id: Optional[int] = None


class UnitCreate(BaseModel):
    company_id: int = 1
    name: str
    symbol: str
    decimal_places: int = 2


class GodownCreate(BaseModel):
    company_id: int = 1
    name: str
    code: str
    location: Optional[str] = None
    manager_name: Optional[str] = None


class GodownUpdate(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    manager_name: Optional[str] = None
    is_archived: Optional[bool] = None


class StockItemCreate(BaseModel):
    company_id: int = 1
    name: str
    sku: str
    stock_group_id: Optional[int] = None
    unit_id: int
    hsn_code: Optional[str] = None
    gst_rate: Decimal = Decimal("18.00")
    opening_qty: Decimal = Decimal("0.0000")
    opening_rate: Decimal = Decimal("0.00")
    standard_cost: Decimal = Decimal("0.00")
    selling_price: Decimal = Decimal("0.00")
    reorder_level: Decimal = Decimal("0.0000")
    track_batches: bool = False
    track_expiry: bool = False
    opening_godown_id: Optional[int] = None


class StockItemUpdate(BaseModel):
    name: Optional[str] = None
    stock_group_id: Optional[int] = None
    unit_id: Optional[int] = None
    hsn_code: Optional[str] = None
    gst_rate: Optional[Decimal] = None
    standard_cost: Optional[Decimal] = None
    selling_price: Optional[Decimal] = None
    reorder_level: Optional[Decimal] = None
    track_batches: Optional[bool] = None
    track_expiry: Optional[bool] = None
    is_archived: Optional[bool] = None


class StockMovementCreate(BaseModel):
    company_id: int = 1
    financial_year_id: int = 1
    movement_type: str  # inward | outward | transfer | adjustment | verification
    stock_item_id: int
    source_godown_id: Optional[int] = None
    destination_godown_id: Optional[int] = None
    quantity: Decimal
    unit_cost: Decimal = Decimal("0.00")
    movement_date: date
    batch_number: Optional[str] = None
    expiry_date: Optional[date] = None
    reference_number: Optional[str] = None
    notes: Optional[str] = None
