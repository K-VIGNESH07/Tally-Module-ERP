import csv
import io
from datetime import date
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.models.admin import User
from app.models.operations import PurchaseInvoice, SalesInvoice
from app.services.accounting_service import d2
from app.services.permission_service import has_function_permission
from app.services.report_service import (
    get_balance_sheet,
    get_cash_flow,
    get_dashboard_summary,
    get_day_book,
    get_general_ledger,
    get_profit_and_loss,
    get_stock_reports,
    get_trial_balance,
)

router = APIRouter(prefix="/api/reports", tags=["Reports"])


@router.get("/dashboard")
def dashboard_kpis(
    company_id: int = Query(1),
    financial_year_id: Optional[int] = Query(None),
    current_user: User = Depends(require_permission("dashboard", "view")),
    db: Session = Depends(get_db),
):
    return get_dashboard_summary(db, company_id, financial_year_id, current_user)


@router.get("/trial-balance")
def trial_balance(
    company_id: int = Query(1),
    as_of_date: Optional[date] = Query(None),
    financial_year_id: Optional[int] = Query(None),
    current_user: User = Depends(require_permission("trial_balance", "view")),
    db: Session = Depends(get_db),
):
    return get_trial_balance(db, company_id, as_of_date=as_of_date, financial_year_id=financial_year_id)


@router.get("/profit-loss")
def profit_and_loss(
    company_id: int = Query(1),
    as_of_date: Optional[date] = Query(None),
    financial_year_id: Optional[int] = Query(None),
    current_user: User = Depends(require_permission("profit_loss", "view")),
    db: Session = Depends(get_db),
):
    return get_profit_and_loss(db, company_id, as_of_date=as_of_date, financial_year_id=financial_year_id)


@router.get("/balance-sheet")
def balance_sheet(
    company_id: int = Query(1),
    as_of_date: Optional[date] = Query(None),
    financial_year_id: Optional[int] = Query(None),
    current_user: User = Depends(require_permission("balance_sheet", "view")),
    db: Session = Depends(get_db),
):
    return get_balance_sheet(db, company_id, as_of_date=as_of_date, financial_year_id=financial_year_id)


@router.get("/cash-flow")
def cash_flow(
    company_id: int = Query(1),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    financial_year_id: Optional[int] = Query(None),
    current_user: User = Depends(require_permission("cash_flow", "view")),
    db: Session = Depends(get_db),
):
    return get_cash_flow(db, company_id, start_date=start_date, end_date=end_date, financial_year_id=financial_year_id)


@router.get("/day-book")
def day_book(
    company_id: int = Query(1),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    voucher_type_code: Optional[str] = Query(None),
    user_id: Optional[int] = Query(None),
    financial_year_id: Optional[int] = Query(None),
    current_user: User = Depends(require_permission("registers", "view")),
    db: Session = Depends(get_db),
):
    return get_day_book(
        db,
        company_id,
        start_date=start_date,
        end_date=end_date,
        voucher_type_code=voucher_type_code,
        user_id=user_id,
        financial_year_id=financial_year_id,
    )


@router.get("/general-ledger")
def general_ledger(
    ledger_id: int = Query(...),
    company_id: int = Query(1),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    financial_year_id: Optional[int] = Query(None),
    current_user: User = Depends(require_permission("registers", "view")),
    db: Session = Depends(get_db),
):
    return get_general_ledger(
        db, company_id, ledger_id=ledger_id, start_date=start_date, end_date=end_date, financial_year_id=financial_year_id
    )


@router.get("/outstanding")
def outstanding_reports(
    company_id: int = Query(1),
    current_user: User = Depends(require_permission("registers", "view")),
    db: Session = Depends(get_db),
):
    sales_unpaid = (
        db.query(SalesInvoice)
        .filter(SalesInvoice.company_id == company_id, SalesInvoice.status == "posted", SalesInvoice.is_return == False)
        .all()
    )
    purch_unpaid = (
        db.query(PurchaseInvoice)
        .filter(PurchaseInvoice.company_id == company_id, PurchaseInvoice.status == "posted", PurchaseInvoice.is_return == False)
        .all()
    )
    receivables = [
        {
            "invoice_number": s.invoice_number,
            "date": s.invoice_date.isoformat(),
            "due_date": s.due_date.isoformat() if s.due_date else None,
            "party_name": s.customer.name if s.customer else "",
            "total_amount": float(s.total_amount),
            "paid_amount": float(s.paid_amount),
            "outstanding": float(d2(s.total_amount) - d2(s.paid_amount)),
        }
        for s in sales_unpaid
        if d2(s.total_amount) > d2(s.paid_amount)
    ]
    payables = [
        {
            "invoice_number": p.invoice_number,
            "date": p.invoice_date.isoformat(),
            "due_date": p.due_date.isoformat() if p.due_date else None,
            "party_name": p.supplier.name if p.supplier else "",
            "total_amount": float(p.total_amount),
            "paid_amount": float(p.paid_amount),
            "outstanding": float(d2(p.total_amount) - d2(p.paid_amount)),
        }
        for p in purch_unpaid
        if d2(p.total_amount) > d2(p.paid_amount)
    ]
    return {"receivables": receivables, "payables": payables}


@router.get("/stock")
def stock_reports(
    company_id: int = Query(1),
    current_user: User = Depends(require_permission("stock_reports", "view")),
    db: Session = Depends(get_db),
):
    return get_stock_reports(db, company_id, current_user)


def _export_table_response(title: str, headers: List[str], rows: List[List], fmt: str, filename: str):
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(headers)
        for r in rows:
            writer.writerow(r)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}.csv"'},
        )
    if fmt == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = title[:31]
        ws.append(headers)
        for r in rows:
            ws.append(r)
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}.xlsx"'},
        )
    if fmt == "pdf":
        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=landscape(A4))
        styles = getSampleStyleSheet()
        elements = [Paragraph(title, styles["Title"]), Spacer(1, 12)]
        table_data = [headers] + [[str(c) for c in r] for r in rows]
        t = Table(table_data)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                ]
            )
        )
        elements.append(t)
        doc.build(elements)
        buf.seek(0)
        return StreamingResponse(
            buf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}.pdf"'},
        )
    raise HTTPException(status_code=400, detail="Unsupported format. Use xlsx, csv, or pdf")


@router.get("/export/{report_name}")
def export_report(
    report_name: str,
    fmt: str = Query("xlsx"),
    company_id: int = Query(1),
    financial_year_id: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    perm_map = {
        "trial_balance": "trial_balance",
        "profit_loss": "profit_loss",
        "balance_sheet": "balance_sheet",
        "day_book": "registers",
        "stock_summary": "stock_reports",
    }
    mod = perm_map.get(report_name)
    if not mod:
        raise HTTPException(status_code=404, detail="Unknown report")
    if not has_function_permission(db, current_user, mod, f"export_{mod}", "export"):
        raise HTTPException(status_code=403, detail=f"Permission denied: {mod}.export")

    if report_name == "trial_balance":
        tb = get_trial_balance(db, company_id, financial_year_id=financial_year_id)
        headers = ["Ledger", "Group", "Nature", "Opening", "Period Dr", "Period Cr", "Closing Dr", "Closing Cr"]
        rows = [
            [r["ledger_name"], r["group_name"], r["nature"], f"{r['opening_balance']} {r['opening_type']}", r["period_debit"], r["period_credit"], r["closing_debit"], r["closing_credit"]]
            for r in tb["rows"]
        ]
        rows.append(["TOTAL", "", "", "", "", "", tb["total_debit"], tb["total_credit"]])
        return _export_table_response("Trial Balance", headers, rows, fmt, "trial_balance")

    if report_name == "profit_loss":
        pnl = get_profit_and_loss(db, company_id, financial_year_id=financial_year_id)
        headers = ["Category", "Ledger", "Group", "Amount"]
        rows = []
        for r in pnl["direct_income"]:
            rows.append(["Direct Income", r["ledger_name"], r["group_name"], r["amount"]])
        for r in pnl["direct_expenses"]:
            rows.append(["Direct Expense", r["ledger_name"], r["group_name"], r["amount"]])
        rows.append(["SUMMARY", "Gross Profit", "", pnl["gross_profit"]])
        for r in pnl["indirect_income"]:
            rows.append(["Indirect Income", r["ledger_name"], r["group_name"], r["amount"]])
        for r in pnl["indirect_expenses"]:
            rows.append(["Indirect Expense", r["ledger_name"], r["group_name"], r["amount"]])
        rows.append(["SUMMARY", "Net Profit", "", pnl["net_profit"]])
        return _export_table_response("Profit & Loss Statement", headers, rows, fmt, "profit_loss")

    if report_name == "balance_sheet":
        bs = get_balance_sheet(db, company_id, financial_year_id=financial_year_id)
        headers = ["Side", "Ledger", "Group", "Amount"]
        rows = [["Asset", r["ledger_name"], r["group_name"], r["amount"]] for r in bs["assets"]]
        rows += [["Liability/Equity", r["ledger_name"], r["group_name"], r["amount"]] for r in bs["liabilities"]]
        rows.append(["TOTAL ASSETS", "", "", bs["total_assets"]])
        rows.append(["TOTAL LIABILITIES", "", "", bs["total_liabilities"]])
        return _export_table_response("Balance Sheet", headers, rows, fmt, "balance_sheet")

    if report_name == "day_book":
        dbk = get_day_book(db, company_id, financial_year_id=financial_year_id)
        headers = ["Date", "Voucher #", "Type", "Reference", "Amount", "Narration"]
        rows = [[r["date"], r["voucher_number"], r["voucher_type"], r["reference_number"] or "", r["total_amount"], r["narration"] or ""] for r in dbk]
        return _export_table_response("Day Book", headers, rows, fmt, "day_book")

    sr = get_stock_reports(db, company_id, current_user)
    headers = ["Item", "SKU", "Unit", "Qty On Hand", "Standard Cost", "Stock Value"]
    rows = [[r["name"], r["sku"], r["unit"], r["quantity_on_hand"], r["standard_cost"], r["stock_value"]] for r in sr["stock_summary"]]
    return _export_table_response("Stock Summary", headers, rows, fmt, "stock_summary")
