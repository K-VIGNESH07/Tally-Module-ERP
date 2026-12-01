from datetime import date
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, Field


class CompanyCreate(BaseModel):
    name: str
    legal_name: Optional[str] = None
    gstin: Optional[str] = None
    pan: Optional[str] = None
    address: Optional[str] = None
    state: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    currency_symbol: str = "₹"


class FinancialYearCreate(BaseModel):
    company_id: int
    name: str
    start_date: date
    end_date: date
    is_active: bool = True


class LedgerGroupCreate(BaseModel):
    company_id: int = 1
    name: str
    code: str
    nature: str  # assets, liabilities, income, expenses, equity
    parent_id: Optional[int] = None
    affects_gross_profit: bool = False


class LedgerGroupUpdate(BaseModel):
    name: Optional[str] = None
    nature: Optional[str] = None
    parent_id: Optional[int] = None
    affects_gross_profit: Optional[bool] = None
    is_archived: Optional[bool] = None


class LedgerCreate(BaseModel):
    company_id: int = 1
    name: str
    code: Optional[str] = None
    group_id: int
    opening_balance: Decimal = Decimal("0.00")
    opening_balance_type: str = "Dr"
    gstin: Optional[str] = None
    pan: Optional[str] = None
    state: Optional[str] = None
    credit_limit: Decimal = Decimal("0.00")
    is_bank_account: bool = False
    is_cash_account: bool = False


class LedgerUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    group_id: Optional[int] = None
    opening_balance: Optional[Decimal] = None
    opening_balance_type: Optional[str] = None
    gstin: Optional[str] = None
    pan: Optional[str] = None
    state: Optional[str] = None
    credit_limit: Optional[Decimal] = None
    is_bank_account: Optional[bool] = None
    is_cash_account: Optional[bool] = None
    is_archived: Optional[bool] = None


class CostCentreCreate(BaseModel):
    company_id: int = 1
    name: str
    code: str
    parent_id: Optional[int] = None


class VoucherEntryInput(BaseModel):
    ledger_id: int
    cost_centre_id: Optional[int] = None
    entry_type: str  # Dr | Cr
    amount: Decimal
    narration: Optional[str] = None


class VoucherCreate(BaseModel):
    company_id: int = 1
    financial_year_id: int = 1
    voucher_type_code: str  # payment, receipt, contra, journal, sales, purchase, debit_note, credit_note
    voucher_date: date
    reference_number: Optional[str] = None
    narration: Optional[str] = None
    idempotency_key: Optional[str] = None
    submit_for_approval: bool = False
    post_immediately: bool = False
    entries: List[VoucherEntryInput] = Field(min_length=2)


class VoucherUpdate(BaseModel):
    voucher_date: Optional[date] = None
    reference_number: Optional[str] = None
    narration: Optional[str] = None
    entries: Optional[List[VoucherEntryInput]] = None
