from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.accounting import Ledger, LedgerGroup, Voucher, VoucherEntry, VoucherType
from app.models.admin import User
from app.models.inventory import Godown, StockItem, StockMovement
from app.models.operations import PurchaseInvoice, SalesInvoice
from app.models.workflow import ApprovalRequest
from app.services.accounting_service import compute_ledger_balances, d2
from app.services.inventory_service import compute_item_godown_stock, d4
from app.services.permission_service import get_allowed_godown_ids


def get_dashboard_summary(db: Session, company_id: int, financial_year_id: Optional[int], user: User) -> dict:
    balances = compute_ledger_balances(db, company_id, financial_year_id=financial_year_id)
    ledgers = {l.id: l for l in db.query(Ledger).filter(Ledger.company_id == company_id).all()}

    cash_bal = Decimal("0.00")
    bank_bal = Decimal("0.00")
    receivables = Decimal("0.00")
    payables = Decimal("0.00")

    for lid, b in balances.items():
        l = ledgers.get(lid)
        if not l:
            continue
        signed = b["closing_signed"]
        if l.is_cash_account:
            cash_bal += signed
        if l.is_bank_account:
            bank_bal += signed
        if b["group_name"] == "Sundry Debtors" and signed > 0:
            receivables += signed
        if b["group_name"] == "Sundry Creditors" and signed < 0:
            payables += abs(signed)

    sq = db.query(SalesInvoice).filter(
        SalesInvoice.company_id == company_id,
        SalesInvoice.status == "posted",
        SalesInvoice.is_return == False,
    )
    pq = db.query(PurchaseInvoice).filter(
        PurchaseInvoice.company_id == company_id,
        PurchaseInvoice.status == "posted",
        PurchaseInvoice.is_return == False,
    )
    if financial_year_id:
        sq = sq.filter(SalesInvoice.financial_year_id == financial_year_id)
        pq = pq.filter(PurchaseInvoice.financial_year_id == financial_year_id)

    total_sales = sum((d2(s.total_amount) for s in sq.all()), Decimal("0.00"))
    total_purchases = sum((d2(p.total_amount) for p in pq.all()), Decimal("0.00"))

    allowed_gdns = get_allowed_godown_ids(db, user)
    stock_bal = compute_item_godown_stock(db, company_id, allowed_godown_ids=allowed_gdns)
    items = {it.id: it for it in db.query(StockItem).filter(StockItem.company_id == company_id, StockItem.is_archived == False).all()}
    stock_value = Decimal("0.00")
    for (iid, _), qty in stock_bal.items():
        it = items.get(iid)
        if it:
            stock_value += d2(qty * d2(it.standard_cost))

    vq = db.query(Voucher).filter(Voucher.company_id == company_id)
    if financial_year_id:
        vq = vq.filter(Voucher.financial_year_id == financial_year_id)
    recent_vouchers = vq.order_by(Voucher.voucher_date.desc(), Voucher.id.desc()).limit(10).all()
    pending_approvals = db.query(ApprovalRequest).filter(ApprovalRequest.status == "pending").count()

    return {
        "total_sales": float(total_sales),
        "total_purchases": float(total_purchases),
        "receivables": float(receivables),
        "payables": float(payables),
        "cash_balance": float(cash_bal),
        "bank_balance": float(bank_bal),
        "stock_value": float(stock_value),
        "pending_approvals": pending_approvals,
        "recent_transactions": [
            {
                "id": v.id,
                "voucher_number": v.voucher_number,
                "voucher_type": v.voucher_type.name if v.voucher_type else "",
                "voucher_date": v.voucher_date.isoformat(),
                "total_amount": float(v.total_amount),
                "status": v.status,
                "narration": v.narration,
            }
            for v in recent_vouchers
        ],
    }


def get_trial_balance(
    db: Session,
    company_id: int,
    as_of_date: Optional[date] = None,
    financial_year_id: Optional[int] = None,
) -> dict:
    balances = compute_ledger_balances(db, company_id, as_of_date=as_of_date, financial_year_id=financial_year_id)
    rows = []
    total_dr = Decimal("0.00")
    total_cr = Decimal("0.00")

    for b in sorted(balances.values(), key=lambda x: (x["group_name"], x["name"])):
        dr_close = b["closing_balance"] if b["closing_balance_type"] == "Dr" else Decimal("0.00")
        cr_close = b["closing_balance"] if b["closing_balance_type"] == "Cr" else Decimal("0.00")
        if dr_close == 0 and cr_close == 0 and b["debit_total"] == 0 and b["credit_total"] == 0:
            continue
        total_dr += dr_close
        total_cr += cr_close
        rows.append(
            {
                "ledger_id": b["ledger_id"],
                "ledger_name": b["name"],
                "group_name": b["group_name"],
                "nature": b["nature"],
                "opening_balance": float(b["opening_balance"]),
                "opening_type": b["opening_balance_type"],
                "period_debit": float(b["debit_total"]),
                "period_credit": float(b["credit_total"]),
                "closing_debit": float(dr_close),
                "closing_credit": float(cr_close),
            }
        )
    return {
        "rows": rows,
        "total_debit": float(total_dr),
        "total_credit": float(total_cr),
        "is_balanced": total_dr == total_cr,
    }


def get_profit_and_loss(
    db: Session,
    company_id: int,
    as_of_date: Optional[date] = None,
    financial_year_id: Optional[int] = None,
) -> dict:
    balances = compute_ledger_balances(db, company_id, as_of_date=as_of_date, financial_year_id=financial_year_id)
    direct_income = []
    direct_expenses = []
    indirect_income = []
    indirect_expenses = []

    tot_di = Decimal("0.00")
    tot_de = Decimal("0.00")
    tot_ii = Decimal("0.00")
    tot_ie = Decimal("0.00")

    for b in balances.values():
        nature = b["nature"]
        if nature not in ("income", "expenses"):
            continue
        # Income normally has Cr (-signed), Expenses normally have Dr (+signed)
        if nature == "income":
            amt = -b["closing_signed"]
            if amt == 0:
                continue
            item = {"ledger_name": b["name"], "group_name": b["group_name"], "amount": float(amt)}
            if b["affects_gross_profit"]:
                direct_income.append(item)
                tot_di += amt
            else:
                indirect_income.append(item)
                tot_ii += amt
        else:
            amt = b["closing_signed"]
            if amt == 0:
                continue
            item = {"ledger_name": b["name"], "group_name": b["group_name"], "amount": float(amt)}
            if b["affects_gross_profit"]:
                direct_expenses.append(item)
                tot_de += amt
            else:
                indirect_expenses.append(item)
                tot_ie += amt

    gross_profit = tot_di - tot_de
    net_profit = gross_profit + tot_ii - tot_ie

    return {
        "direct_income": direct_income,
        "direct_expenses": direct_expenses,
        "indirect_income": indirect_income,
        "indirect_expenses": indirect_expenses,
        "total_direct_income": float(tot_di),
        "total_direct_expenses": float(tot_de),
        "gross_profit": float(gross_profit),
        "total_indirect_income": float(tot_ii),
        "total_indirect_expenses": float(tot_ie),
        "net_profit": float(net_profit),
    }


def get_balance_sheet(
    db: Session,
    company_id: int,
    as_of_date: Optional[date] = None,
    financial_year_id: Optional[int] = None,
) -> dict:
    balances = compute_ledger_balances(db, company_id, as_of_date=as_of_date, financial_year_id=financial_year_id)
    pnl = get_profit_and_loss(db, company_id, as_of_date=as_of_date, financial_year_id=financial_year_id)
    net_profit = d2(pnl["net_profit"])

    assets = []
    liabilities = []
    total_assets = Decimal("0.00")
    total_liabilities = Decimal("0.00")

    for b in balances.values():
        nature = b["nature"]
        if nature not in ("assets", "liabilities", "equity"):
            continue
        signed = b["closing_signed"]
        if signed == 0:
            continue
        if nature == "assets":
            # Positive is asset, negative could be overdraft
            if signed >= 0:
                assets.append({"ledger_name": b["name"], "group_name": b["group_name"], "amount": float(signed)})
                total_assets += signed
            else:
                liabilities.append({"ledger_name": b["name"], "group_name": b["group_name"], "amount": float(abs(signed))})
                total_liabilities += abs(signed)
        else:
            cr_amt = -signed
            if cr_amt >= 0:
                liabilities.append({"ledger_name": b["name"], "group_name": b["group_name"], "amount": float(cr_amt)})
                total_liabilities += cr_amt
            else:
                assets.append({"ledger_name": b["name"], "group_name": b["group_name"], "amount": float(abs(cr_amt))})
                total_assets += abs(cr_amt)

    if net_profit >= 0:
        liabilities.append({"ledger_name": "Net Profit (Current Period)", "group_name": "Profit & Loss A/c", "amount": float(net_profit)})
        total_liabilities += net_profit
    else:
        assets.append({"ledger_name": "Net Loss (Current Period)", "group_name": "Profit & Loss A/c", "amount": float(abs(net_profit))})
        total_assets += abs(net_profit)

    return {
        "assets": assets,
        "liabilities": liabilities,
        "total_assets": float(total_assets),
        "total_liabilities": float(total_liabilities),
        "is_balanced": total_assets == total_liabilities,
    }


def get_cash_flow(
    db: Session,
    company_id: int,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    financial_year_id: Optional[int] = None,
) -> dict:
    cash_bank_ledgers = {
        l.id: l
        for l in db.query(Ledger)
        .filter(Ledger.company_id == company_id, (Ledger.is_cash_account == True) | (Ledger.is_bank_account == True))
        .all()
    }
    opening_cash_bank = sum(
        (d2(l.opening_balance) if l.opening_balance_type == "Dr" else -d2(l.opening_balance) for l in cash_bank_ledgers.values()),
        Decimal("0.00"),
    )

    q = (
        db.query(VoucherEntry, Voucher)
        .join(Voucher, Voucher.id == VoucherEntry.voucher_id)
        .filter(
            Voucher.company_id == company_id,
            Voucher.status == "posted",
            VoucherEntry.ledger_id.in_(list(cash_bank_ledgers.keys())) if cash_bank_ledgers else False,
        )
    )
    if financial_year_id:
        q = q.filter(Voucher.financial_year_id == financial_year_id)
    if start_date:
        q = q.filter(Voucher.voucher_date >= start_date)
    if end_date:
        q = q.filter(Voucher.voucher_date <= end_date)

    inflow = Decimal("0.00")
    outflow = Decimal("0.00")
    transactions = []
    for entry, v in q.order_by(Voucher.voucher_date, Voucher.id).all():
        amt = d2(entry.amount)
        if entry.entry_type == "Dr":
            inflow += amt
        else:
            outflow += amt
        transactions.append(
            {
                "date": v.voucher_date.isoformat(),
                "voucher_number": v.voucher_number,
                "voucher_type": v.voucher_type.name if v.voucher_type else "",
                "ledger": cash_bank_ledgers[entry.ledger_id].name,
                "inflow": float(amt) if entry.entry_type == "Dr" else 0.0,
                "outflow": float(amt) if entry.entry_type == "Cr" else 0.0,
                "narration": v.narration,
            }
        )

    net_flow = inflow - outflow
    return {
        "opening_cash_bank": float(opening_cash_bank),
        "total_inflow": float(inflow),
        "total_outflow": float(outflow),
        "net_cash_flow": float(net_flow),
        "closing_cash_bank": float(opening_cash_bank + net_flow),
        "transactions": transactions,
    }


def get_day_book(
    db: Session,
    company_id: int,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    voucher_type_code: Optional[str] = None,
    user_id: Optional[int] = None,
    financial_year_id: Optional[int] = None,
) -> List[dict]:
    q = db.query(Voucher).join(VoucherType).filter(Voucher.company_id == company_id, Voucher.status == "posted")
    if financial_year_id:
        q = q.filter(Voucher.financial_year_id == financial_year_id)
    if start_date:
        q = q.filter(Voucher.voucher_date >= start_date)
    if end_date:
        q = q.filter(Voucher.voucher_date <= end_date)
    if voucher_type_code:
        q = q.filter(VoucherType.code == voucher_type_code)
    if user_id:
        q = q.filter(Voucher.created_by == user_id)

    rows = q.order_by(Voucher.voucher_date.desc(), Voucher.id.desc()).all()
    return [
        {
            "id": v.id,
            "date": v.voucher_date.isoformat(),
            "voucher_number": v.voucher_number,
            "voucher_type": v.voucher_type.name if v.voucher_type else "",
            "reference_number": v.reference_number,
            "narration": v.narration,
            "total_amount": float(v.total_amount),
            "entries": [
                {"ledger_name": e.ledger.name if e.ledger else "", "entry_type": e.entry_type, "amount": float(e.amount)}
                for e in v.entries
            ],
        }
        for v in rows
    ]


def get_general_ledger(
    db: Session,
    company_id: int,
    ledger_id: int,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    financial_year_id: Optional[int] = None,
) -> dict:
    ledger = db.query(Ledger).filter(Ledger.id == ledger_id, Ledger.company_id == company_id).first()
    if not ledger:
        return {"ledger": None, "entries": []}

    ob = d2(ledger.opening_balance)
    running = ob if ledger.opening_balance_type == "Dr" else -ob

    q = (
        db.query(VoucherEntry, Voucher)
        .join(Voucher, Voucher.id == VoucherEntry.voucher_id)
        .filter(VoucherEntry.ledger_id == ledger_id, Voucher.company_id == company_id, Voucher.status == "posted")
    )
    if financial_year_id:
        q = q.filter(Voucher.financial_year_id == financial_year_id)
    if start_date:
        q = q.filter(Voucher.voucher_date >= start_date)
    if end_date:
        q = q.filter(Voucher.voucher_date <= end_date)

    rows = []
    for e, v in q.order_by(Voucher.voucher_date, Voucher.id).all():
        amt = d2(e.amount)
        if e.entry_type == "Dr":
            running += amt
        else:
            running -= amt
        rows.append(
            {
                "date": v.voucher_date.isoformat(),
                "voucher_number": v.voucher_number,
                "voucher_type": v.voucher_type.name if v.voucher_type else "",
                "narration": e.narration or v.narration,
                "debit": float(amt) if e.entry_type == "Dr" else 0.0,
                "credit": float(amt) if e.entry_type == "Cr" else 0.0,
                "running_balance": float(abs(running)),
                "running_type": "Dr" if running >= 0 else "Cr",
            }
        )

    return {
        "ledger": {"id": ledger.id, "name": ledger.name, "opening_balance": float(ob), "opening_type": ledger.opening_balance_type},
        "entries": rows,
        "closing_balance": float(abs(running)),
        "closing_type": "Dr" if running >= 0 else "Cr",
    }


def get_stock_reports(db: Session, company_id: int, user: User) -> dict:
    allowed = get_allowed_godown_ids(db, user)
    balances = compute_item_godown_stock(db, company_id, allowed_godown_ids=allowed)
    items = db.query(StockItem).filter(StockItem.company_id == company_id, StockItem.is_archived == False).all()
    godowns = {g.id: g for g in db.query(Godown).filter(Godown.company_id == company_id, Godown.is_archived == False).all()}

    summary = []
    godown_wise = []
    for it in items:
        tot_qty = Decimal("0.0000")
        for (iid, gid), qty in balances.items():
            if iid == it.id:
                tot_qty += qty
                if qty != 0:
                    g = godowns.get(gid)
                    godown_wise.append(
                        {
                            "godown_id": gid,
                            "godown_name": g.name if g else "",
                            "item_name": it.name,
                            "sku": it.sku,
                            "unit": it.unit.symbol if it.unit else "",
                            "quantity": float(qty),
                            "value": float(d2(qty * d2(it.standard_cost))),
                        }
                    )
        summary.append(
            {
                "stock_item_id": it.id,
                "name": it.name,
                "sku": it.sku,
                "unit": it.unit.symbol if it.unit else "",
                "quantity_on_hand": float(tot_qty),
                "standard_cost": float(it.standard_cost),
                "stock_value": float(d2(tot_qty * d2(it.standard_cost))),
            }
        )

    mq = db.query(StockMovement).filter(StockMovement.company_id == company_id)
    if allowed is not None:
        if not allowed:
            movements = []
        else:
            movements = mq.filter(
                (StockMovement.source_godown_id.in_(allowed)) | (StockMovement.destination_godown_id.in_(allowed))
            ).order_by(StockMovement.movement_date.desc()).limit(100).all()
    else:
        movements = mq.order_by(StockMovement.movement_date.desc()).limit(100).all()

    return {
        "stock_summary": summary,
        "godown_wise": godown_wise,
        "movements": [
            {
                "date": m.movement_date.isoformat(),
                "type": m.movement_type,
                "item": m.stock_item.name if m.stock_item else "",
                "source": m.source_godown.name if m.source_godown else "-",
                "destination": m.destination_godown.name if m.destination_godown else "-",
                "quantity": float(m.quantity),
                "value": float(m.total_value),
            }
            for m in movements
        ],
    }
