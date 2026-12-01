import io


def _login(client, username: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_sales_receipt_reversal_import_export_backup(client):
    tok = _login(client, "admin", "Admin@123")

    # 1. Create Customer, Stock Item, and Sales Invoice -> Verify Auto-Voucher & Stock Outward
    units = client.get("/api/inventory/units", headers=_headers(tok)).json()
    godowns = client.get("/api/inventory/godowns", headers=_headers(tok)).json()
    gdn_a = godowns[0]["id"]

    item = client.post(
        "/api/inventory/items",
        headers=_headers(tok),
        json={
            "name": "Copper Cable",
            "sku": "COP-01",
            "unit_id": units[0]["id"],
            "standard_cost": 100,
            "selling_price": 150,
            "opening_qty": 50,
            "opening_rate": 100,
            "opening_godown_id": gdn_a,
        },
    ).json()

    cust = client.post(
        "/api/sales/customers",
        headers=_headers(tok),
        json={"name": "Mehta Electricals", "state": "Karnataka"},
    ).json()

    sinv = client.post(
        "/api/sales/invoices",
        headers=_headers(tok),
        json={
            "invoice_date": "2026-07-01",
            "customer_id": cust["id"],
            "godown_id": gdn_a,
            "post_immediately": True,
            "items": [
                {
                    "stock_item_id": item["id"],
                    "description": "Copper Cable",
                    "quantity": 10,
                    "rate": 150,
                    "discount_percent": 0,
                    "gst_rate": 18,
                }
            ],
        },
    )
    assert sinv.status_code == 200, sinv.text
    inv_data = sinv.json()
    assert inv_data["status"] == "posted"
    assert inv_data["total_amount"] == 1770.0

    # Verify stock reduced from 50 to 40
    items_after = client.get("/api/inventory/items", headers=_headers(tok)).json()
    cop = next(i for i in items_after if i["sku"] == "COP-01")
    assert cop["quantity_on_hand"] == 40.0

    # Check Outstanding Receivables
    out = client.get("/api/reports/outstanding", headers=_headers(tok)).json()
    assert any(r["invoice_number"] == inv_data["invoice_number"] and r["outstanding"] == 1770.0 for r in out["receivables"])

    # Record Customer Receipt
    ledgers = client.get("/api/accounting/ledgers", headers=_headers(tok)).json()
    bank_id = next(l["id"] for l in ledgers if l["is_bank_account"])
    rec = client.post(
        f"/api/sales/invoices/{inv_data['id']}/record-receipt",
        headers=_headers(tok),
        json={"payment_date": "2026-07-05", "amount": 1000, "bank_or_cash_ledger_id": bank_id},
    )
    assert rec.status_code == 200, rec.text
    assert rec.json()["paid_amount"] == 1000.0

    # 2. Test Voucher Reversal (cancelling posted voucher creates reversing entry)
    rev_res = client.post(f"/api/accounting/vouchers/{rec.json()['voucher_id']}/cancel", headers=_headers(tok))
    assert rev_res.status_code == 200, rev_res.text
    assert rev_res.json()["reversal_voucher_id"] is not None

    # Trial Balance remains balanced after reversal
    tb = client.get("/api/reports/trial-balance", headers=_headers(tok)).json()
    assert tb["is_balanced"] is True

    # 3. Test CSV Import with duplicate detection + Tally XML Export
    csv_data = b"name,code,group_name,opening_balance,opening_balance_type\nInternet Charges,EXP-NET,Indirect Expenses,0,Dr\nCash,CASH-001,Cash-in-Hand,0,Dr\n"
    imp = client.post(
        "/api/data/import/ledgers",
        headers=_headers(tok),
        files={"file": ("ledgers.csv", io.BytesIO(csv_data), "text/csv")},
    )
    assert imp.status_code == 200, imp.text
    assert imp.json()["created"] == 1
    assert "Cash" in imp.json()["skipped_duplicates"]

    xml_exp = client.get("/api/data/export/ledgers?fmt=xml", headers=_headers(tok))
    assert xml_exp.status_code == 200
    assert b"<ENVELOPE>" in xml_exp.content

    # 4. Test Multi-role user + Self-Approval Rejection
    roles = client.get("/api/admin/roles", headers=_headers(tok)).json()
    sr_role_id = next(r["id"] for r in roles if r["code"] == "senior_accountant")
    jr_role_id = next(r["id"] for r in roles if r["code"] == "junior_accountant")
    client.post(
        "/api/admin/users",
        headers=_headers(tok),
        json={"username": "sr2", "email": "sr2@demo.local", "full_name": "SR2", "password": "Pass@123", "role_ids": [sr_role_id, jr_role_id]},
    )
    sr2_tok = _login(client, "sr2", "Pass@123")
    sup = client.post("/api/purchase/suppliers", headers=_headers(tok), json={"name": "Self Test Sup"}).json()
    p_inv_res = client.post(
        "/api/purchase/invoices",
        headers=_headers(sr2_tok),
        json={
            "invoice_date": "2026-07-10",
            "supplier_id": sup["id"],
            "submit_for_approval": True,
            "items": [{"description": "Paper", "quantity": 1, "rate": 500, "gst_rate": 0}],
        },
    )
    assert p_inv_res.status_code == 200, p_inv_res.text
    p_inv = p_inv_res.json()
    reqs = client.get("/api/workflows/requests?status=pending", headers=_headers(sr2_tok)).json()
    my_req = next(r for r in reqs if r["document_id"] == p_inv["id"])
    self_app = client.post(
        f"/api/workflows/requests/{my_req['id']}/action",
        headers=_headers(sr2_tok),
        json={"action": "approve"},
    )
    assert self_app.status_code == 403
