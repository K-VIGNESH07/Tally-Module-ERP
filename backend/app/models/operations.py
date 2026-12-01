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


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_company_customer_name"),)

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(160), nullable=False)
    code = Column(String(64), nullable=True, index=True)
    email = Column(String(128), nullable=True)
    phone = Column(String(32), nullable=True)
    gstin = Column(String(32), nullable=True)
    billing_address = Column(Text, nullable=True)
    shipping_address = Column(Text, nullable=True)
    state = Column(String(64), nullable=True)
    ledger_id = Column(Integer, ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=True)
    credit_limit = Column(Numeric(18, 2), default=0, nullable=False)
    is_archived = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    ledger = relationship("Ledger")


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_company_supplier_name"),)

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(160), nullable=False)
    code = Column(String(64), nullable=True, index=True)
    email = Column(String(128), nullable=True)
    phone = Column(String(32), nullable=True)
    gstin = Column(String(32), nullable=True)
    address = Column(Text, nullable=True)
    state = Column(String(64), nullable=True)
    ledger_id = Column(Integer, ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=True)
    payment_terms_days = Column(Integer, default=30, nullable=False)
    is_archived = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    ledger = relationship("Ledger")


class SalesOrder(Base):
    __tablename__ = "sales_orders"
    __table_args__ = (UniqueConstraint("company_id", "order_number", name="uq_company_so_number"),)

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    financial_year_id = Column(Integer, ForeignKey("financial_years.id", ondelete="RESTRICT"), nullable=False)
    order_number = Column(String(64), nullable=False, index=True)
    order_date = Column(Date, nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True)
    status = Column(String(32), default="draft", nullable=False)
    total_amount = Column(Numeric(18, 2), default=0, nullable=False)
    notes = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    customer = relationship("Customer")
    items = relationship("InvoiceItem", back_populates="sales_order", cascade="all, delete-orphan")


class SalesInvoice(Base):
    __tablename__ = "sales_invoices"
    __table_args__ = (UniqueConstraint("company_id", "invoice_number", name="uq_company_si_number"),)

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    financial_year_id = Column(Integer, ForeignKey("financial_years.id", ondelete="RESTRICT"), nullable=False)
    invoice_number = Column(String(64), nullable=False, index=True)
    invoice_date = Column(Date, nullable=False, index=True)
    due_date = Column(Date, nullable=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True)
    sales_order_id = Column(Integer, ForeignKey("sales_orders.id", ondelete="SET NULL"), nullable=True)
    is_return = Column(Boolean, default=False, nullable=False)
    original_invoice_id = Column(Integer, ForeignKey("sales_invoices.id", ondelete="SET NULL"), nullable=True)
    subtotal = Column(Numeric(18, 2), default=0, nullable=False)
    discount_total = Column(Numeric(18, 2), default=0, nullable=False)
    tax_total = Column(Numeric(18, 2), default=0, nullable=False)
    total_amount = Column(Numeric(18, 2), default=0, nullable=False)
    paid_amount = Column(Numeric(18, 2), default=0, nullable=False)
    status = Column(String(32), default="draft", nullable=False, index=True)
    voucher_id = Column(Integer, ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True)
    godown_id = Column(Integer, ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True)
    notes = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    customer = relationship("Customer")
    items = relationship("InvoiceItem", back_populates="sales_invoice", cascade="all, delete-orphan")


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (UniqueConstraint("company_id", "order_number", name="uq_company_po_number"),)

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    financial_year_id = Column(Integer, ForeignKey("financial_years.id", ondelete="RESTRICT"), nullable=False)
    order_number = Column(String(64), nullable=False, index=True)
    order_date = Column(Date, nullable=False)
    supplier_id = Column(Integer, ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False, index=True)
    status = Column(String(32), default="draft", nullable=False)
    total_amount = Column(Numeric(18, 2), default=0, nullable=False)
    notes = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    supplier = relationship("Supplier")
    items = relationship("InvoiceItem", back_populates="purchase_order", cascade="all, delete-orphan")


class PurchaseInvoice(Base):
    __tablename__ = "purchase_invoices"
    __table_args__ = (UniqueConstraint("company_id", "invoice_number", name="uq_company_pi_number"),)

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    financial_year_id = Column(Integer, ForeignKey("financial_years.id", ondelete="RESTRICT"), nullable=False)
    invoice_number = Column(String(64), nullable=False, index=True)
    invoice_date = Column(Date, nullable=False, index=True)
    due_date = Column(Date, nullable=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False, index=True)
    purchase_order_id = Column(Integer, ForeignKey("purchase_orders.id", ondelete="SET NULL"), nullable=True)
    is_return = Column(Boolean, default=False, nullable=False)
    original_invoice_id = Column(Integer, ForeignKey("purchase_invoices.id", ondelete="SET NULL"), nullable=True)
    subtotal = Column(Numeric(18, 2), default=0, nullable=False)
    discount_total = Column(Numeric(18, 2), default=0, nullable=False)
    tax_total = Column(Numeric(18, 2), default=0, nullable=False)
    total_amount = Column(Numeric(18, 2), default=0, nullable=False)
    paid_amount = Column(Numeric(18, 2), default=0, nullable=False)
    status = Column(String(32), default="draft", nullable=False, index=True)
    voucher_id = Column(Integer, ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True)
    godown_id = Column(Integer, ForeignKey("godowns.id", ondelete="SET NULL"), nullable=True)
    notes = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    supplier = relationship("Supplier")
    items = relationship("InvoiceItem", back_populates="purchase_invoice", cascade="all, delete-orphan")


class InvoiceItem(Base):
    __tablename__ = "invoice_items"

    id = Column(Integer, primary_key=True, index=True)
    sales_invoice_id = Column(Integer, ForeignKey("sales_invoices.id", ondelete="CASCADE"), nullable=True, index=True)
    purchase_invoice_id = Column(Integer, ForeignKey("purchase_invoices.id", ondelete="CASCADE"), nullable=True, index=True)
    sales_order_id = Column(Integer, ForeignKey("sales_orders.id", ondelete="CASCADE"), nullable=True, index=True)
    purchase_order_id = Column(Integer, ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=True, index=True)
    stock_item_id = Column(Integer, ForeignKey("stock_items.id", ondelete="SET NULL"), nullable=True)
    description = Column(String(200), nullable=False)
    quantity = Column(Numeric(18, 4), nullable=False)
    rate = Column(Numeric(18, 2), nullable=False)
    discount_percent = Column(Numeric(5, 2), default=0, nullable=False)
    discount_amount = Column(Numeric(18, 2), default=0, nullable=False)
    gst_rate = Column(Numeric(5, 2), default=0, nullable=False)
    tax_amount = Column(Numeric(18, 2), default=0, nullable=False)
    line_total = Column(Numeric(18, 2), nullable=False)

    sales_invoice = relationship("SalesInvoice", back_populates="items")
    purchase_invoice = relationship("PurchaseInvoice", back_populates="items")
    sales_order = relationship("SalesOrder", back_populates="items")
    purchase_order = relationship("PurchaseOrder", back_populates="items")


class BankAccount(Base):
    __tablename__ = "bank_accounts"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    ledger_id = Column(Integer, ForeignKey("ledgers.id", ondelete="RESTRICT"), nullable=False)
    bank_name = Column(String(128), nullable=False)
    account_number = Column(String(64), nullable=False)
    ifsc_code = Column(String(32), nullable=True)
    branch = Column(String(128), nullable=True)
    account_type = Column(String(32), default="Current", nullable=False)
    is_archived = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    ledger = relationship("Ledger")


class Cheque(Base):
    __tablename__ = "cheques"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    bank_account_id = Column(Integer, ForeignKey("bank_accounts.id", ondelete="RESTRICT"), nullable=False)
    cheque_number = Column(String(32), nullable=False, index=True)
    cheque_date = Column(Date, nullable=False)
    payee_or_payer = Column(String(160), nullable=False)
    amount = Column(Numeric(18, 2), nullable=False)
    direction = Column(String(16), nullable=False)  # issued | received
    status = Column(String(32), default="pending", nullable=False)  # pending | cleared | bounced | cancelled
    voucher_id = Column(Integer, ForeignKey("vouchers.id", ondelete="SET NULL"), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    bank_account = relationship("BankAccount")
