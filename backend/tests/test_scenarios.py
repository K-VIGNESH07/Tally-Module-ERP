from datetime import date


def _login(client, username: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_mandatory_scenarios_end_to_end(client):
    # Login as seeded Admin
    admin_tok = _login(client, "admin", "Admin@123")

    # Fetch roles & modules & godowns
    roles = client.get("/api/admin/roles", headers=_headers(admin_tok)).json()
    role_by_code = {r["code"]: r for r in roles}
    modules = client.get("/api/modules", headers=_headers(admin_tok)).json()
    mod_by_code = {m["code"]: m for m in modules}
    godowns = client.get("/api/inventory/godowns", headers=_headers(admin_tok)).json()
    godown_a, godown_b = godowns[0], godowns[1]

    # Create Senior Accountant, Junior Accountant, and Godown Manager (assigned to Godown A only)
    res_sr = client.post(
        "/api/admin/users",
        headers=_headers(admin_tok),
        json={
            "username": "senior_acc",
            "email": "sr@demo.local",
            "full_name": "Senior Accountant User",
            "password": "Pass@123",
            "role_ids": [role_by_code["senior_accountant"]["id"]],
        },
    )
    assert res_sr.status_code == 200, res_sr.text

    res_jr = client.post(
        "/api/admin/users",
        headers=_headers(admin_tok),
        json={
            "username": "junior_acc",
            "email": "jr@demo.local",
            "full_name": "Junior Accountant User",
            "password": "Pass@123",
            "role_ids": [role_by_code["junior_accountant"]["id"]],
        },
    )
    assert res_jr.status_code == 200, res_jr.text
    jr_user_id = res_jr.json()["id"]

    res_gm = client.post(
        "/api/admin/users",
        headers=_headers(admin_tok),
        json={
            "username": "godown_mgr_a",
            "email": "gma@demo.local",
            "full_name": "Godown Manager A",
            "password": "Pass@123",
            "role_ids": [role_by_code["godown_manager"]["id"]],
            "godown_ids": [godown_a["id"]],
            "financial_access_scope": {"restrict_to_assigned_godowns": True},
        },
    )
    assert res_gm.status_code == 200, res_gm.text

    sr_tok = _login(client, "senior_acc", "Pass@123")
    jr_tok = _login(client, "junior_acc", "Pass@123")
    gm_tok = _login(client, "godown_mgr_a", "Pass@123")

    # -------------------------------------------------------------
    # SCENARIO 1: Role restrictions (Senior vs Junior Ledger create/edit)
    # -------------------------------------------------------------
    groups = client.get("/api/accounting/groups", headers=_headers(sr_tok)).json()
    exp_grp = next(g for g in groups if g["code"] == "INDIRECT_EXPENSES")

    # Senior Accountant CAN create a ledger
    led_res = client.post(
        "/api/accounting/ledgers",
        headers=_headers(sr_tok),
        json={"name": "Travel Expenses", "group_id": exp_grp["id"], "opening_balance": 0, "opening_balance_type": "Dr"},
    )
    assert led_res.status_code == 200, led_res.text

    # Junior Accountant CAN view ledgers, CANNOT create or edit ledgers
    assert client.get("/api/accounting/ledgers", headers=_headers(jr_tok)).status_code == 200
    assert (
        client.post(
            "/api/accounting/ledgers",
            headers=_headers(jr_tok),
            json={"name": "Unauthorized Ledger", "group_id": exp_grp["id"]},
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"/api/accounting/ledgers/{led_res.json()['id']}",
            headers=_headers(jr_tok),
            json={"name": "Modified"},
        ).status_code
        == 403
    )

    # -------------------------------------------------------------
    # SCENARIO 2: Module restrictions (Disable Inventory for Junior Accountant)
    # -------------------------------------------------------------
    # Admin creates an inventory item first so data exists
    units = client.get("/api/inventory/units", headers=_headers(admin_tok)).json()
    item_res = client.post(
        "/api/inventory/items",
        headers=_headers(admin_tok),
        json={
            "name": "Steel Rod 10mm",
            "sku": "STL-10",
            "unit_id": units[0]["id"],
            "standard_cost": 500,
            "selling_price": 650,
            "opening_qty": 20,
            "opening_rate": 500,
            "opening_godown_id": godown_a["id"],
        },
    )
    assert item_res.status_code == 200, item_res.text
    stock_item_id = item_res.json()["id"]

    # Explicitly disable Inventory parent & sub-modules for Junior Accountant
    inv_mod_ids = [m["id"] for m in modules if m["code"] == "inventory" or m["parent_module_id"] == mod_by_code["inventory"]["id"]]
    client.put(
        f"/api/admin/users/{jr_user_id}/modules",
        headers=_headers(admin_tok),
        json={"assignments": [{"module_id": mid, "is_enabled": False} for mid in inv_mod_ids]},
    )

    jr_nav = client.get("/api/modules/navigation", headers=_headers(jr_tok)).json()
    jr_mod_codes = {m["code"] for m in jr_nav["modules"]}
    assert "inventory" not in jr_mod_codes
    assert "stock_management" not in jr_mod_codes
    assert client.get("/api/inventory/items", headers=_headers(jr_tok)).status_code == 403

    # Existing inventory data remains intact for Admin
    admin_items = client.get("/api/inventory/items", headers=_headers(admin_tok)).json()
    assert any(i["sku"] == "STL-10" and i["quantity_on_hand"] == 20.0 for i in admin_items)

    # -------------------------------------------------------------
    # SCENARIO 4: Stock restrictions (Godown Manager A cannot access Godown B)
    # -------------------------------------------------------------
    gm_godowns = client.get("/api/inventory/godowns", headers=_headers(gm_tok)).json()
    assert [g["id"] for g in gm_godowns] == [godown_a["id"]]
    assert client.get(f"/api/inventory/godowns/{godown_b['id']}/stock", headers=_headers(gm_tok)).status_code == 403
    assert (
        client.post(
            "/api/inventory/movements",
            headers=_headers(gm_tok),
            json={
                "movement_type": "inward",
                "stock_item_id": stock_item_id,
                "destination_godown_id": godown_b["id"],
                "quantity": 5,
                "unit_cost": 500,
                "movement_date": "2026-06-01",
            },
        ).status_code
        == 403
    )
    # Allowed on Godown A
    ok_mv = client.post(
        "/api/inventory/movements",
        headers=_headers(gm_tok),
        json={
            "movement_type": "inward",
            "stock_item_id": stock_item_id,
            "destination_godown_id": godown_a["id"],
            "quantity": 5,
            "unit_cost": 500,
            "movement_date": "2026-06-01",
        },
    )
    assert ok_mv.status_code == 200, ok_mv.text

    # -------------------------------------------------------------
    # SCENARIO 3 & 5: Function restrictions + Multi-level Approval + Accounting Integrity
    # -------------------------------------------------------------
    # Create supplier (Admin/Senior)
    sup_res = client.post(
        "/api/purchase/suppliers",
        headers=_headers(sr_tok),
        json={"name": "Bharat Steel Traders", "state": "Karnataka"},
    )
    assert sup_res.status_code == 200, sup_res.text
    supplier_id = sup_res.json()["id"]

    # Junior Accountant creates a Purchase Invoice > ₹10,000 (triggers 2-level workflow: Senior -> Admin)
    pinv_res = client.post(
        "/api/purchase/invoices",
        headers=_headers(jr_tok),
        json={
            "invoice_date": "2026-06-15",
            "supplier_id": supplier_id,
            "godown_id": godown_a["id"],
            "submit_for_approval": True,
            "items": [
                {
                    "stock_item_id": stock_item_id,
                    "description": "Steel Rod 10mm",
                    "quantity": 20,
                    "rate": 1000,
                    "discount_percent": 0,
                    "gst_rate": 18,
                }
            ],
        },
    )
    assert pinv_res.status_code == 200, pinv_res.text
    pinv = pinv_res.json()
    assert pinv["status"] == "pending_approval"
    assert pinv["total_amount"] == 23600.0

    # Junior Accountant CANNOT approve their own or any purchase invoice
    assert client.post(f"/api/purchase/invoices/{pinv['id']}/approve", headers=_headers(jr_tok)).status_code == 403

    # Step 1: Senior Accountant approves -> moves to Step 2 (Admin), still pending
    step1 = client.post(f"/api/purchase/invoices/{pinv['id']}/approve", headers=_headers(sr_tok))
    assert step1.status_code == 200, step1.text
    assert step1.json()["status"] == "pending_approval"

    # Step 2: Admin gives final approval -> posts accounting voucher & stock inward
    step2 = client.post(f"/api/purchase/invoices/{pinv['id']}/approve", headers=_headers(admin_tok))
    assert step2.status_code == 200, step2.text
    posted_inv = step2.json()
    assert posted_inv["status"] == "posted"
    assert posted_inv["voucher_id"] is not None

    # Double-entry validation: unbalanced manual voucher must be rejected
    ledgers = client.get("/api/accounting/ledgers", headers=_headers(admin_tok)).json()
    cash_id = next(l["id"] for l in ledgers if l["name"] == "Cash")
    rent_id = next(l["id"] for l in ledgers if l["name"] == "Office Rent & Utilities")
    unbalanced = client.post(
        "/api/accounting/vouchers",
        headers=_headers(admin_tok),
        json={
            "voucher_type_code": "payment",
            "voucher_date": "2026-06-20",
            "entries": [
                {"ledger_id": rent_id, "entry_type": "Dr", "amount": 1000},
                {"ledger_id": cash_id, "entry_type": "Cr", "amount": 900},
            ],
        },
    )
    assert unbalanced.status_code == 400

    # Verify Trial Balance, P&L, and Balance Sheet reflect posted purchase voucher and stay balanced!
    tb = client.get("/api/reports/trial-balance", headers=_headers(sr_tok)).json()
    assert tb["is_balanced"] is True
    assert tb["total_debit"] == tb["total_credit"]
    assert any(r["ledger_name"] == "Bharat Steel Traders" and r["closing_credit"] == 23600.0 for r in tb["rows"])

    pnl = client.get("/api/reports/profit-loss", headers=_headers(sr_tok)).json()
    assert pnl["total_direct_expenses"] == 20000.0

    bs = client.get("/api/reports/balance-sheet", headers=_headers(sr_tok)).json()
    assert bs["is_balanced"] is True

    # -------------------------------------------------------------
    # SCENARIO 6: Dynamic Administration (Custom Role & Custom Module without code change)
    # -------------------------------------------------------------
    custom_role = client.post(
        "/api/admin/roles",
        headers=_headers(admin_tok),
        json={"name": "Compliance Officer", "code": "compliance_officer", "description": "Custom dynamic role"},
    )
    assert custom_role.status_code == 200, custom_role.text
    cr_id = custom_role.json()["id"]

    # Create a brand new Custom Module via Admin API
    custom_mod = client.post(
        "/api/modules",
        headers=_headers(admin_tok),
        json={"code": "fixed_assets_reg", "name": "Fixed Assets Register", "icon": "Building", "nav_order": 55},
    )
    assert custom_mod.status_code == 200, custom_mod.text

    # Assign custom module & view/create permissions to the custom role
    all_mods = client.get("/api/modules", headers=_headers(admin_tok)).json()
    fa_mod = next(m for m in all_mods if m["code"] == "fixed_assets_reg")
    perms = {p["code"]: p["id"] for p in client.get("/api/admin/permissions", headers=_headers(admin_tok)).json()}

    rp_items = []
    for fn in fa_mod["functions"]:
        if fn["action_code"] in ("view", "create"):
            rp_items.append({"module_function_id": fn["id"], "permission_id": perms[fn["action_code"]], "granted": True})

    client.put(f"/api/admin/roles/{cr_id}/permissions", headers=_headers(admin_tok), json={"permissions": rp_items})

    comp_user = client.post(
        "/api/admin/users",
        headers=_headers(admin_tok),
        json={
            "username": "comp_user",
            "email": "comp@demo.local",
            "full_name": "Compliance User",
            "password": "Pass@123",
            "role_ids": [cr_id],
        },
    )
    assert comp_user.status_code == 200
    comp_tok = _login(client, "comp_user", "Pass@123")

    # Verify custom role cannot be deleted while user is assigned
    assert client.delete(f"/api/admin/roles/{cr_id}", headers=_headers(admin_tok)).status_code == 400

    # Verify custom user sees custom module and can create records in it
    comp_nav = client.get("/api/modules/navigation", headers=_headers(comp_tok)).json()
    assert any(m["code"] == "fixed_assets_reg" for m in comp_nav["modules"])
    rec_res = client.post(
        "/api/modules/custom/fixed_assets_reg/records",
        headers=_headers(comp_tok),
        json={"title": "CNC Machine #1", "data_json": {"value": 450000}},
    )
    assert rec_res.status_code == 200, rec_res.text

    # Custom user has view/create on fixed_assets_reg, NOT delete
    assert (
        client.delete(
            f"/api/modules/custom/fixed_assets_reg/records/{rec_res.json()['id']}",
            headers=_headers(comp_tok),
        ).status_code
        == 403
    )

    # Verify Report Exports (CSV, XLSX, PDF) & Audit Logs
    assert client.get("/api/reports/export/trial_balance?fmt=csv", headers=_headers(admin_tok)).status_code == 200
    assert client.get("/api/reports/export/trial_balance?fmt=xlsx", headers=_headers(admin_tok)).status_code == 200
    assert client.get("/api/reports/export/trial_balance?fmt=pdf", headers=_headers(admin_tok)).status_code == 200
    logs = client.get("/api/admin/audit-logs", headers=_headers(admin_tok)).json()
    assert len(logs) > 5
