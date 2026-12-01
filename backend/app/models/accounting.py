from datetime import date, datetime, timezone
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


class Company(Base):
    __tablename__ = "companies"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(160), nullable=False, unique=True)
    legal_name = Column(String(200), nullable=True)
    gstin = Column(String(32), nullable=True)
    pan = Column(String(32), nullable=True)
    address = Column(Text, nullable=True)
    state = Column(String(64), nullable=True)
    phone = Column(String(32), nullable=True)
    email = Column(String(128), nullable=True)
    currency_symbol = Column(String(16), default="₹", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class FinancialYear(Base):
    __tablename__ = "financial_years"
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_company_fy_name"),)

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(64), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_closed = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    company = relationship("Company")


class LedgerGroup(Base):
    __tablename__ = "ledger_groups"
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_company_group_name"),)

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(128), nullable=False)
    code = Column(String(64), nullable=False, index=True)
    nature = Column(String(32), nullable=False)  # assets, liabilities, income, expenses, equity
    parent_id = Column(Integer, ForeignKey("ledger_groups.id", ondelete="SET NULL"), nullable=True)
    affects_gross_profit = Column(Boolean, default=False, nullable=False)
    is_system = Column(Boolean, default=False, nullable=False)
    is_archived = Column(Boolean, default=False, nullable=False)

    parent = relationship("LedgerGroup", remote_side=[id], backref="children")


class Ledger(Base):
    __tablename__ = "ledgers"
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_company_ledger_name"),)

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(160), nullable=False)
    code = Column(String(64), nullable=True, index=True)
    group_id = Column(Integer, ForeignKey("ledger_groups.id", ondelete="RESTRICT"), nullable=False, index=True)
    opening_balance = Column(Numeric(18, 2), default=0, nullable=False)
    opening_balance_type = Column(String(4), default="Dr", nullable=False)  # Dr | Cr
    gstin = Column(String(32), nullable=True)
    pan = Column(String(32), nullable=True)
    state = Column(String(64), nullable=True)
    credit_limit = Column(Numeric(18, 2), default=0, nullable=False)
    is_bank_account = Column(Boolean, default=False, nullable=False)
    is_cash_account = Column(Boolean, default=False, nullable=False)
    is_archived = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    group = relationship("LedgerGroup")


class CostCentre(Base):
    __tablename__ = "cost_centres"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(128), nullable=False)
    code = Column(String(64), nullable=False)
    parent_id = Column(Integer, ForeignKey("cost_centres.id", ondelete="SET NULL"), nullable=True)
    is_archived = Column(Boolean, default=False, nullable=False)


class VoucherType(Base):
    __tablename__ = "voucher_types"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(64), unique=True, nullable=False)
    code = Column(String(32), unique=True, nullable=False, index=True)  # payment, receipt, contra, journal, sales, purchase, debit_note, credit_note
    prefix = Column(String(16), nullable=False)
    numbering_method = Column(String(32), default="auto", nullable=False)
    next_number = Column(Integer, default=1, nullable=False)
    requires_approval = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)


class Voucher(Base):
    __tablename__ = "vouchers"
    __table_args__ = (UniqueConstraint("company_id", "voucher_number", name="uq_company_voucher_number"),)

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    financial_year_id = Column(Integer, ForeignKey("financial_years.id", ondelete="RESTRICT"), nullable=False, index=True)
    voucher_type_id = Column(Integer, ForeignKey("voucher_types.id", ondelete="RESTRICT"), nullable=False, index=True)
    voucher_number = Column(String(64), nullable=False, index=True)
    voucher_date = Column(Date, nullable=False, index=True)
    reference_number = Column(String(64), nullable=True)
    narration = Column(Text, nullable=True)
    total_amount = Column(Numeric(18, 2), default=0, nullable=False)
    status = Column(String(32), default="draft", nullable=False, index=True)  # draft, pending_approval, approved, posted, rejected, cancelled
    idempotency_key = Column(String(128), unique=True, nullable=True)
    reversed_voucher_id = Column(Integer, ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    posted_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    posted_at = Column(DateTime(timezone=True), nullable=True)
    cancelled_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    cancelled_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    voucher_type = relationship("VoucherType")
    entries = relationship("VoucherEntry", back_populates="voucher", cascade="all, delete-orphan")


class VoucherEntry(Base):
    __tablename__ = "voucher_entries"

    id = Column(Integer, primary_key=True, index=True)
    voucher_id = Column(Integer, ForeignKey("vouchers.id", ondelete="CASCADE"), nullable=False, index=True)
    ledger_id = Column(Integer, ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=False, index=True)
    cost_centre_id = Column(Integer, ForeignKey("cost_centres.id", ondelete="SET NULL"), nullable=True)
    entry_type = Column(String(4), nullable=False)  # Dr | Cr
    amount = Column(Numeric(18, 2), nullable=False)
    narration = Column(Text, nullable=True)
    is_reconciled = Column(Boolean, default=False, nullable=False)
    reconciled_date = Column(Date, nullable=True)

    voucher = relationship("Voucher", back_populates="entries")
    ledger = relationship("Ledger")
    cost_centre = relationship("CostCentre")
