import csv
import io
import xml.etree.ElementTree as ET
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response, StreamingResponse
from openpyxl import Workbook, load_workbook
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.models.accounting import Ledger, LedgerGroup, Voucher
from app.models.admin import User
from app.models.inventory import StockItem, Unit
from app.models.operations import Customer, Supplier
from app.services.accounting_service import d2
from app.services.inventory_service import d4
from app.services.permission_service import has_function_permission

router = APIRouter(prefix="/api/data", tags=["Import & Export"])


def _read_tabular_file(upload: UploadFile) -> list[dict]:
    content = upload.file.read()
    filename = (upload.filename or "").lower()
    if filename.endswith(".csv"):
        text = content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        return [dict(row) for row in reader]
    if filename.endswith(".xlsx"):
        wb = load_workbook(io.BytesIO(content), data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []
        headers = [str(h).strip() if h is not None else "" for h in rows[0]]
        result = []
        for r in rows[1:]:
            if all(c is None for c in r):
                continue
            result.append({headers[i]: r[i] for i in range(min(len(headers), len(r)))})
        return result
    raise HTTPException(status_code=400, detail="Unsupported file format. Please upload .csv or .xlsx")


@router.post("/import/{entity}")
def import_master_data(
    entity: str,
    file: UploadFile = File(...),
    company_id: int = Query(1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    perm_map = {
        "ledgers": "ledger_management",
        "stock_items": "stock_management",
        "customers": "customer_management",
        "suppliers": "supplier_management",
    }
    mod = perm_map.get(entity)
    if not mod:
        raise HTTPException(status_code=404, detail="Unsupported entity for import")
    if not has_function_permission(db, current_user, mod, f"import_{mod}", "import"):
        raise HTTPException(status_code=403, detail=f"Permission denied: {mod}.import")

    rows = _read_tabular_file(file)
    created = 0
    skipped = []
    errors = []

    if entity == "ledgers":
        groups = {g.name.lower(): g.id for g in db.query(LedgerGroup).filter(LedgerGroup.company_id == company_id).all()}
        for idx, r in enumerate(rows, start=2):
            name = str(r.get("name") or "").strip()
            gname = str(r.get("group_name") or "").strip().lower()
            if not name or gname not in groups:
                errors.append(f"Row {idx}: missing name or invalid group_name '{r.get('group_name')}'")
                continue
            if db.query(Ledger).filter(Ledger.company_id == company_id, Ledger.name == name).first():
                skipped.append(name)
                continue
            db.add(
                Ledger(
                    company_id=company_id,
                    name=name,
                    code=str(r.get("code") or "").strip() or None,
                    group_id=groups[gname],
                    opening_balance=d2(r.get("opening_balance") or 0),
                    opening_balance_type=str(r.get("opening_balance_type") or "Dr").strip(),
                    gstin=str(r.get("gstin") or "").strip() or None,
                )
            )
            created += 1

    elif entity == "stock_items":
        units = {u.symbol.lower(): u.id for u in db.query(Unit).filter(Unit.company_id == company_id).all()}
        default_unit = next(iter(units.values()), None)
        for idx, r in enumerate(rows, start=2):
            name = str(r.get("name") or "").strip()
            sku = str(r.get("sku") or "").strip()
            if not name or not sku:
                errors.append(f"Row {idx}: missing name or sku")
                continue
            if db.query(StockItem).filter(StockItem.company_id == company_id, StockItem.sku == sku).first():
                skipped.append(sku)
                continue
            uid = units.get(str(r.get("unit") or "").strip().lower(), default_unit)
            if not uid:
                errors.append(f"Row {idx}: no valid unit")
                continue
            db.add(
                StockItem(
                    company_id=company_id,
                    name=name,
                    sku=sku,
                    unit_id=uid,
                    hsn_code=str(r.get("hsn_code") or "").strip() or None,
                    gst_rate=d2(r.get("gst_rate") or 18),
                    standard_cost=d2(r.get("standard_cost") or 0),
                    selling_price=d2(r.get("selling_price") or 0),
                    reorder_level=d4(r.get("reorder_level") or 0),
                )
            )
            created += 1

    elif entity == "customers":
        debtors = db.query(LedgerGroup).filter(LedgerGroup.company_id == company_id, LedgerGroup.code == "SUNDRY_DEBTORS").first()
        for idx, r in enumerate(rows, start=2):
            name = str(r.get("name") or "").strip()
            if not name:
                errors.append(f"Row {idx}: missing name")
                continue
            if db.query(Customer).filter(Customer.company_id == company_id, Customer.name == name).first():
                skipped.append(name)
                continue
            l = Ledger(company_id=company_id, name=name, group_id=debtors.id, gstin=r.get("gstin"))
            db.add(l)
            db.flush()
            db.add(
                Customer(
                    company_id=company_id,
                    name=name,
                    email=r.get("email"),
                    phone=r.get("phone"),
                    gstin=r.get("gstin"),
                    state=r.get("state"),
                    ledger_id=l.id,
                )
            )
            created += 1

    elif entity == "suppliers":
        creditors = db.query(LedgerGroup).filter(LedgerGroup.company_id == company_id, LedgerGroup.code == "SUNDRY_CREDITORS").first()
        for idx, r in enumerate(rows, start=2):
            name = str(r.get("name") or "").strip()
            if not name:
                errors.append(f"Row {idx}: missing name")
                continue
            if db.query(Supplier).filter(Supplier.company_id == company_id, Supplier.name == name).first():
                skipped.append(name)
                continue
            l = Ledger(company_id=company_id, name=name, group_id=creditors.id, gstin=r.get("gstin"))
            db.add(l)
            db.flush()
            db.add(
                Supplier(
                    company_id=company_id,
                    name=name,
                    email=r.get("email"),
                    phone=r.get("phone"),
                    gstin=r.get("gstin"),
                    state=r.get("state"),
                    ledger_id=l.id,
                )
            )
            created += 1

    db.commit()
    return {"created": created, "skipped_duplicates": skipped, "errors": errors}


@router.get("/export/{entity}")
def export_master_or_vouchers(
    entity: str,
    fmt: str = Query("xlsx"),
    company_id: int = Query(1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    perm_map = {
        "ledgers": "ledger_management",
        "stock_items": "stock_management",
        "customers": "customer_management",
        "suppliers": "supplier_management",
        "vouchers": "registers",
    }
    mod = perm_map.get(entity)
    if not mod:
        raise HTTPException(status_code=404, detail="Unsupported entity")
    if not has_function_permission(db, current_user, mod, f"export_{mod}", "export"):
        raise HTTPException(status_code=403, detail=f"Permission denied: {mod}.export")

    if fmt == "xml":
        # Tally Prime XML-ready envelope
        root = ET.Element("ENVELOPE")
        header = ET.SubElement(root, "HEADER")
        ET.SubElement(header, "TALLYREQUEST").text = "Import Data"
        body = ET.SubElement(root, "BODY")
        data = ET.SubElement(body, "IMPORTDATA")
        req_data = ET.SubElement(data, "REQUESTDATA")

        if entity == "ledgers":
            for l in db.query(Ledger).filter(Ledger.company_id == company_id, Ledger.is_archived == False).all():
                msg = ET.SubElement(req_data, "TALLYMESSAGE")
                led = ET.SubElement(msg, "LEDGER", NAME=l.name)
                ET.SubElement(led, "PARENT").text = l.group.name if l.group else ""
                ET.SubElement(led, "OPENINGBALANCE").text = str(l.opening_balance)
        elif entity == "vouchers":
            for v in db.query(Voucher).filter(Voucher.company_id == company_id, Voucher.status == "posted").all():
                msg = ET.SubElement(req_data, "TALLYMESSAGE")
                vch = ET.SubElement(msg, "VOUCHER", VCHTYPE=v.voucher_type.name if v.voucher_type else "")
                ET.SubElement(vch, "DATE").text = v.voucher_date.strftime("%Y%m%d")
                ET.SubElement(vch, "VOUCHERNUMBER").text = v.voucher_number
                ET.SubElement(vch, "NARRATION").text = v.narration or ""
        xml_bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        return Response(
            content=xml_bytes,
            media_type="application/xml",
            headers={"Content-Disposition": f'attachment; filename="{entity}_tally.xml"'},
        )

    headers = []
    rows = []
    if entity == "ledgers":
        headers = ["name", "code", "group_name", "opening_balance", "opening_balance_type", "gstin"]
        for l in db.query(Ledger).filter(Ledger.company_id == company_id, Ledger.is_archived == False).all():
            rows.append([l.name, l.code or "", l.group.name if l.group else "", float(l.opening_balance), l.opening_balance_type, l.gstin or ""])
    elif entity == "stock_items":
        headers = ["name", "sku", "unit", "hsn_code", "gst_rate", "standard_cost", "selling_price", "reorder_level"]
        for s in db.query(StockItem).filter(StockItem.company_id == company_id, StockItem.is_archived == False).all():
            rows.append([s.name, s.sku, s.unit.symbol if s.unit else "", s.hsn_code or "", float(s.gst_rate), float(s.standard_cost), float(s.selling_price), float(s.reorder_level)])
    elif entity == "customers":
        headers = ["name", "email", "phone", "gstin", "state", "credit_limit"]
        for c in db.query(Customer).filter(Customer.company_id == company_id, Customer.is_archived == False).all():
            rows.append([c.name, c.email or "", c.phone or "", c.gstin or "", c.state or "", float(c.credit_limit)])
    elif entity == "suppliers":
        headers = ["name", "email", "phone", "gstin", "state", "payment_terms_days"]
        for s in db.query(Supplier).filter(Supplier.company_id == company_id, Supplier.is_archived == False).all():
            rows.append([s.name, s.email or "", s.phone or "", s.gstin or "", s.state or "", s.payment_terms_days])
    elif entity == "vouchers":
        headers = ["voucher_number", "date", "type", "status", "total_amount", "narration"]
        for v in db.query(Voucher).filter(Voucher.company_id == company_id).order_by(Voucher.voucher_date.desc()).all():
            rows.append([v.voucher_number, v.voucher_date.isoformat(), v.voucher_type.name if v.voucher_type else "", v.status, float(v.total_amount), v.narration or ""])

    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(headers)
        w.writerows(rows)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{entity}.csv"'},
        )
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{entity}.xlsx"'},
    )
