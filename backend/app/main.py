from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app.api import (
    accounting,
    admin,
    auth,
    backup,
    banking,
    import_export,
    inventory,
    modules,
    purchase,
    reports,
    sales,
    workflows,
)
from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine, get_db
from app.models.accounting import Ledger, Voucher
from app.models.admin import User
from app.models.inventory import StockItem
from app.models.operations import Customer, PurchaseInvoice, SalesInvoice, Supplier
from app.services.seed_service import seed_initial_data


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Modular Tally-like Accounting & Business Management System",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allows local LAN browsers to access API seamlessly
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(modules.router)
app.include_router(admin.router)
app.include_router(accounting.router)
app.include_router(sales.router)
app.include_router(purchase.router)
app.include_router(banking.router)
app.include_router(inventory.router)
app.include_router(workflows.router)
app.include_router(reports.router)
app.include_router(import_export.router)
app.include_router(backup.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "app": settings.APP_NAME}


@app.get("/api/search")
def global_search(
    q: str = Query(..., min_length=1),
    company_id: int = Query(1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    term = f"%{q.strip()}%"
    results = []
    for l in db.query(Ledger).filter(Ledger.company_id == company_id, Ledger.name.ilike(term), Ledger.is_archived == False).limit(5).all():
        results.append({"type": "Ledger", "title": l.name, "subtitle": l.group.name if l.group else "", "route": "/accounting/ledgers"})
    for v in db.query(Voucher).filter(Voucher.company_id == company_id, Voucher.voucher_number.ilike(term)).limit(5).all():
        results.append({"type": "Voucher", "title": v.voucher_number, "subtitle": f"₹{v.total_amount} ({v.status})", "route": "/accounting/vouchers"})
    for c in db.query(Customer).filter(Customer.company_id == company_id, Customer.name.ilike(term), Customer.is_archived == False).limit(5).all():
        results.append({"type": "Customer", "title": c.name, "subtitle": c.phone or "", "route": "/sales/customers"})
    for s in db.query(Supplier).filter(Supplier.company_id == company_id, Supplier.name.ilike(term), Supplier.is_archived == False).limit(5).all():
        results.append({"type": "Supplier", "title": s.name, "subtitle": s.phone or "", "route": "/purchase/suppliers"})
    for it in db.query(StockItem).filter(StockItem.company_id == company_id, (StockItem.name.ilike(term) | StockItem.sku.ilike(term)), StockItem.is_archived == False).limit(5).all():
        results.append({"type": "Stock Item", "title": it.name, "subtitle": f"SKU: {it.sku}", "route": "/inventory/items"})
    for si in db.query(SalesInvoice).filter(SalesInvoice.company_id == company_id, SalesInvoice.invoice_number.ilike(term)).limit(5).all():
        results.append({"type": "Sales Invoice", "title": si.invoice_number, "subtitle": f"₹{si.total_amount}", "route": "/sales/invoices"})
    for pi in db.query(PurchaseInvoice).filter(PurchaseInvoice.company_id == company_id, PurchaseInvoice.invoice_number.ilike(term)).limit(5).all():
        results.append({"type": "Purchase Invoice", "title": pi.invoice_number, "subtitle": f"₹{pi.total_amount}", "route": "/purchase/invoices"})
    return results
