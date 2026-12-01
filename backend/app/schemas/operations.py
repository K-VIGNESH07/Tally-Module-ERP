from datetime import date
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, Field


class CustomerCreate(BaseModel):
    company_id: int = 1
    name: str
    code: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    gstin: Optional[str] = None
    billing_address: Optional[str] = None
    shipping_address: Optional[str] = None
    state: Optional[str] = None
    credit_limit: Decimal = Decimal("0.00")


class CustomerUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    gstin: Optional[str] = None
    billing_address: Optional[str] = None
    shipping_address: Optional[str] = None
    state: Optional[str] = None
    credit_limit: Optional[Decimal] = None
    is_archived: Optional[bool] = None


class SupplierCreate(BaseModel):
    company_id: int = 1
    name: str
    code: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    gstin: Optional[str] = None
    address: Optional[str] = None
    state: Optional[str] = None
    payment_terms_days: int = 30


class SupplierUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    gstin: Optional[str] = None
    address: Optional[str] = None
    state: Optional[str] = None
    payment_terms_days: Optional[int] = None
    is_archived: Optional[bool] = None


class InvoiceItemInput(BaseModel):
    stock_item_id: Optional[int] = None
    description: str
    quantity: Decimal
    rate: Decimal
    discount_percent: Decimal = Decimal("0.00")
    gst_rate: Decimal = Decimal("0.00")


class SalesOrderCreate(BaseModel):
    company_id: int = 1
    financial_year_id: int = 1
    order_date: date
    customer_id: int
    notes: Optional[str] = None
    items: List[InvoiceItemInput] = Field(min_length=1)


class SalesInvoiceCreate(BaseModel):
    company_id: int = 1
    financial_year_id: int = 1
    invoice_date: date
    due_date: Optional[date] = None
    customer_id: int
    sales_order_id: Optional[int] = None
    is_return: bool = False
    original_invoice_id: Optional[int] = None
    godown_id: Optional[int] = None
    notes: Optional[str] = None
    submit_for_approval: bool = False
    post_immediately: bool = False
    items: List[InvoiceItemInput] = Field(min_length=1)


class PurchaseOrderCreate(BaseModel):
    company_id: int = 1
    financial_year_id: int = 1
    order_date: date
    supplier_id: int
    notes: Optional[str] = None
    items: List[InvoiceItemInput] = Field(min_length=1)


class PurchaseInvoiceCreate(BaseModel):
    company_id: int = 1
    financial_year_id: int = 1
    invoice_date: date
    due_date: Optional[date] = None
    supplier_id: int
    purchase_order_id: Optional[int] = None
    is_return: bool = False
    original_invoice_id: Optional[int] = None
    godown_id: Optional[int] = None
    notes: Optional[str] = None
    submit_for_approval: bool = False
    post_immediately: bool = False
    items: List[InvoiceItemInput] = Field(min_length=1)


class InvoicePaymentCreate(BaseModel):
    payment_date: date
    amount: Decimal
    bank_or_cash_ledger_id: int
    narration: Optional[str] = None


class BankAccountCreate(BaseModel):
    company_id: int = 1
    bank_name: str
    account_number: str
    ifsc_code: Optional[str] = None
    branch: Optional[str] = None
    account_type: str = "Current"
    opening_balance: Decimal = Decimal("0.00")


class ReconcileEntryInput(BaseModel):
    voucher_entry_id: int
    reconciled_date: date
    is_reconciled: bool = True


class ChequeCreate(BaseModel):
    company_id: int = 1
    bank_account_id: int
    cheque_number: str
    cheque_date: date
    payee_or_payer: str
    amount: Decimal
    direction: str  # issued | received
    notes: Optional[str] = None


class ChequeStatusUpdate(BaseModel):
    status: str  # pending | cleared | bounced | cancelled
