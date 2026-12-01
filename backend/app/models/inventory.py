from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class StockGroup(Base):
    __tablename__ = "stock_groups"
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_company_stock_group"),)

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(128), nullable=False)
    parent_id = Column(Integer, ForeignKey("stock_groups.id", ondelete="SET NULL"), nullable=True)
    is_archived = Column(Boolean, default=False, nullable=False)


class Unit(Base):
    __tablename__ = "units"
    __table_args__ = (UniqueConstraint("company_id", "symbol", name="uq_company_unit_symbol"),)

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(64), nullable=False)
    symbol = Column(String(16), nullable=False)
    decimal_places = Column(Integer, default=2, nullable=False)
    is_archived = Column(Boolean, default=False, nullable=False)


class Godown(Base):
    __tablename__ = "godowns"
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_company_godown_name"),)

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(128), nullable=False)
    code = Column(String(32), nullable=False, index=True)
    location = Column(String(200), nullable=True)
    manager_name = Column(String(128), nullable=True)
    is_archived = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class UserGodownAssignment(Base):
    __tablename__ = "user_godown_assignments"
    __table_args__ = (UniqueConstraint("user_id", "godown_id", name="uq_user_godown"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    godown_id = Column(Integer, ForeignKey("godowns.id", ondelete="CASCADE"), nullable=False, index=True)
    can_manage = Column(Boolean, default=True, nullable=False)

    user = relationship("User", back_populates="godown_assignments")
    godown = relationship("Godown")


class StockItem(Base):
    __tablename__ = "stock_items"
    __table_args__ = (UniqueConstraint("company_id", "sku", name="uq_company_item_sku"),)

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(160), nullable=False)
    sku = Column(String(64), nullable=False, index=True)
    stock_group_id = Column(Integer, ForeignKey("stock_groups.id", ondelete="SET NULL"), nullable=True)
    unit_id = Column(Integer, ForeignKey("units.id", ondelete="RESTRICT"), nullable=False)
    hsn_code = Column(String(32), nullable=True)
    gst_rate = Column(Numeric(5, 2), default=18, nullable=False)
    opening_qty = Column(Numeric(18, 4), default=0, nullable=False)
    opening_rate = Column(Numeric(18, 2), default=0, nullable=False)
    standard_cost = Column(Numeric(18, 2), default=0, nullable=False)
    selling_price = Column(Numeric(18, 2), default=0, nullable=False)
    reorder_level = Column(Numeric(18, 4), default=0, nullable=False)
    track_batches = Column(Boolean, default=False, nullable=False)
    track_expiry = Column(Boolean, default=False, nullable=False)
    is_archived = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    stock_group = relationship("StockGroup")
    unit = relationship("Unit")


class StockBatch(Base):
    __tablename__ = "stock_batches"

    id = Column(Integer, primary_key=True, index=True)
    stock_item_id = Column(Integer, ForeignKey("stock_items.id", ondelete="CASCADE"), nullable=False, index=True)
    godown_id = Column(Integer, ForeignKey("godowns.id", ondelete="CASCADE"), nullable=False, index=True)
    batch_number = Column(String(64), nullable=False, index=True)
    expiry_date = Column(Date, nullable=True)
    quantity_on_hand = Column(Numeric(18, 4), default=0, nullable=False)
    unit_cost = Column(Numeric(18, 2), default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    stock_item = relationship("StockItem")
    godown = relationship("Godown")


class StockMovement(Base):
    __tablename__ = "stock_movements"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    financial_year_id = Column(Integer, ForeignKey("financial_years.id", ondelete="RESTRICT"), nullable=False)
    movement_type = Column(String(32), nullable=False, index=True)  # inward, outward, transfer, adjustment, verification
    stock_item_id = Column(Integer, ForeignKey("stock_items.id", ondelete="RESTRICT"), nullable=False, index=True)
    batch_id = Column(Integer, ForeignKey("stock_batches.id", ondelete="SET NULL"), nullable=True)
    source_godown_id = Column(Integer, ForeignKey("godowns.id", ondelete="RESTRICT"), nullable=True, index=True)
    destination_godown_id = Column(Integer, ForeignKey("godowns.id", ondelete="RESTRICT"), nullable=True, index=True)
    quantity = Column(Numeric(18, 4), nullable=False)
    unit_cost = Column(Numeric(18, 2), default=0, nullable=False)
    total_value = Column(Numeric(18, 2), default=0, nullable=False)
    movement_date = Column(Date, nullable=False, index=True)
    reference_voucher_id = Column(Integer, ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True)
    reference_type = Column(String(64), nullable=True)
    reference_number = Column(String(64), nullable=True)
    notes = Column(Text, nullable=True)
    status = Column(String(32), default="posted", nullable=False)  # pending, approved, posted, rejected
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    stock_item = relationship("StockItem")
    source_godown = relationship("Godown", foreign_keys=[source_godown_id])
    destination_godown = relationship("Godown", foreign_keys=[destination_godown_id])
