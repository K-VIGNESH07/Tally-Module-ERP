from datetime import date
from decimal import Decimal
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.models.accounting import (
    Company,
    FinancialYear,
    Ledger,
    LedgerGroup,
    VoucherType,
)
from app.models.admin import (
    Module,
    ModuleDependency,
    ModuleFunction,
    Permission,
    Role,
    RoleModuleAssignment,
    RolePermission,
    SystemSetting,
    User,
    UserRole,
)
from app.models.inventory import Godown, StockGroup, Unit
from app.models.workflow import ApprovalStep, ApprovalWorkflow


PERMISSIONS_DEF = [
    ("view", "View", "View records and pages"),
    ("create", "Create", "Create new records"),
    ("edit", "Edit", "Edit existing draft or master records"),
    ("delete", "Delete", "Delete or archive records"),
    ("approve", "Approve", "Approve pending transactions"),
    ("reject", "Reject", "Reject pending transactions"),
    ("cancel", "Cancel", "Cancel or reverse transactions"),
    ("print", "Print", "Print vouchers, invoices, and reports"),
    ("export", "Export", "Export data to Excel, CSV, or PDF"),
    ("import", "Import", "Import bulk data from Excel or CSV"),
    ("configure", "Configure", "Configure module and system settings"),
]

# (code, name, icon, route_path, parent_code, nav_order, description, actions_list)
MODULES_DEF = [
    ("dashboard", "Dashboard", "LayoutDashboard", "/", None, 10, "Executive business overview and KPIs", ["view"]),
    # Accounting
    ("accounting", "Accounting", "BookOpen", "/accounting", None, 20, "Double-entry accounting and voucher engine", ["view"]),
    ("ledger_management", "Ledger Management", "BookMarked", "/accounting/ledgers", "accounting", 21, "Manage accounting ledgers and opening balances", ["view", "create", "edit", "delete", "import", "export"]),
    ("group_management", "Group Management", "FolderTree", "/accounting/groups", "accounting", 22, "Manage standard and custom ledger groups", ["view", "create", "edit", "delete"]),
    ("journal_entries", "Journal Entries", "FileSpreadsheet", "/accounting/vouchers?type=journal", "accounting", 23, "Journal, Debit Note, and Credit Note vouchers", ["view", "create", "edit", "delete", "approve", "reject", "cancel", "print", "export"]),
    ("payment_vouchers", "Payment Vouchers", "ArrowUpRight", "/accounting/vouchers?type=payment", "accounting", 24, "Record outgoing payments", ["view", "create", "edit", "delete", "approve", "reject", "cancel", "print", "export"]),
    ("receipt_vouchers", "Receipt Vouchers", "ArrowDownLeft", "/accounting/vouchers?type=receipt", "accounting", 25, "Record incoming receipts", ["view", "create", "edit", "delete", "approve", "reject", "cancel", "print", "export"]),
    ("contra_vouchers", "Contra Vouchers", "ArrowLeftRight", "/accounting/vouchers?type=contra", "accounting", 26, "Cash and bank contra transfers", ["view", "create", "edit", "delete", "approve", "reject", "cancel", "print"]),
    ("cost_centres", "Cost Centres", "Layers", "/accounting/cost-centres", "accounting", 27, "Manage cost centres for expense allocation", ["view", "create", "edit", "delete"]),
    # Sales
    ("sales", "Sales", "TrendingUp", "/sales", None, 30, "Sales orders, invoicing, customers, and returns", ["view"]),
    ("sales_invoice", "Sales Invoice", "Receipt", "/sales/invoices", "sales", 31, "Create and manage GST sales invoices", ["view", "create", "edit", "delete", "approve", "reject", "cancel", "print", "export"]),
    ("sales_order", "Sales Order", "ClipboardList", "/sales/orders", "sales", 32, "Manage customer sales orders", ["view", "create", "edit", "delete", "cancel", "print"]),
    ("customer_management", "Customer Management", "Users", "/sales/customers", "sales", 33, "Manage customer directory and credit limits", ["view", "create", "edit", "delete", "import", "export"]),
    ("sales_returns", "Sales Returns", "RotateCcw", "/sales/returns", "sales", 34, "Manage sales returns and credit notes", ["view", "create", "edit", "approve", "reject", "print"]),
    # Purchase
    ("purchase", "Purchase", "ShoppingCart", "/purchase", None, 40, "Purchase orders, bills, suppliers, and returns", ["view"]),
    ("purchase_invoice", "Purchase Invoice", "FileText", "/purchase/invoices", "purchase", 41, "Create and manage GST purchase invoices", ["view", "create", "edit", "delete", "approve", "reject", "cancel", "print", "export"]),
    ("purchase_order", "Purchase Order", "ClipboardCheck", "/purchase/orders", "purchase", 42, "Manage supplier purchase orders", ["view", "create", "edit", "delete", "cancel", "print"]),
    ("supplier_management", "Supplier Management", "Truck", "/purchase/suppliers", "purchase", 43, "Manage supplier directory and terms", ["view", "create", "edit", "delete", "import", "export"]),
    ("purchase_returns", "Purchase Returns", "RotateCw", "/purchase/returns", "purchase", 44, "Manage purchase returns and debit notes", ["view", "create", "edit", "approve", "reject", "print"]),
    # Inventory
    ("inventory", "Inventory", "Package", "/inventory", None, 50, "Stock items, batches, godowns, and movements", ["view"]),
    ("stock_management", "Stock Management", "Boxes", "/inventory/items", "inventory", 51, "Stock items, groups, units, and valuation", ["view", "create", "edit", "delete", "import", "export"]),
    ("stock_inward", "Stock Inward", "PackagePlus", "/inventory/movements?type=inward", "inventory", 52, "Record stock inward into godowns", ["view", "create", "edit", "approve", "export"]),
    ("stock_outward", "Stock Outward", "PackageMinus", "/inventory/movements?type=outward", "inventory", 53, "Record stock dispatch from godowns", ["view", "create", "edit", "approve", "export"]),
    ("stock_transfer", "Stock Transfer", "ArrowRightLeft", "/inventory/movements?type=transfer", "inventory", 54, "Inter-godown stock transfers", ["view", "create", "edit", "approve"]),
    ("godown_management", "Godown Management", "Warehouse", "/inventory/godowns", "inventory", 55, "Create and assign warehouses/godowns", ["view", "create", "edit", "delete", "configure"]),
    ("stock_adjustment", "Stock Adjustment", "SlidersHorizontal", "/inventory/movements?type=adjustment", "inventory", 56, "Physical stock verification and adjustments", ["view", "create", "edit", "approve", "reject"]),
    # Banking
    ("banking", "Banking", "Landmark", "/banking", None, 60, "Bank accounts, reconciliation, and cheques", ["view"]),
    ("bank_accounts", "Bank Accounts", "Building2", "/banking/accounts", "banking", 61, "Manage company bank accounts", ["view", "create", "edit", "delete"]),
    ("bank_reconciliation", "Bank Reconciliation", "CheckSquare", "/banking/reconciliation", "banking", 62, "Reconcile bank statement entries", ["view", "edit", "export"]),
    ("cheque_management", "Cheque Management", "CreditCard", "/banking/cheques", "banking", 63, "Track issued and received cheques", ["view", "create", "edit", "cancel"]),
    # Workflows
    ("workflows", "Approvals", "ShieldCheck", "/approvals", None, 65, "Pending approval inbox and maker-checker queue", ["view", "approve", "reject"]),
    # Reports
    ("reports", "Reports", "BarChart3", "/reports", None, 70, "Dynamic financial and inventory reports", ["view", "print", "export"]),
    ("profit_loss", "Profit & Loss", "TrendingUp", "/reports?report=pnl", "reports", 71, "Income and expense statement", ["view", "print", "export"]),
    ("balance_sheet", "Balance Sheet", "Scale", "/reports?report=balance_sheet", "reports", 72, "Assets, liabilities, and equity position", ["view", "print", "export"]),
    ("trial_balance", "Trial Balance", "ListChecks", "/reports?report=trial_balance", "reports", 73, "Closing debit and credit balances", ["view", "print", "export"]),
    ("cash_flow", "Cash Flow", "Banknote", "/reports?report=cash_flow", "reports", 74, "Cash and bank inflow/outflow summary", ["view", "print", "export"]),
    ("stock_reports", "Stock Reports", "PackageSearch", "/reports?report=stock", "reports", 75, "Stock summary, movement, and godown-wise reports", ["view", "print", "export"]),
    ("registers", "Day Book & Registers", "FileSpreadsheet", "/reports?report=registers", "reports", 76, "Day book, general ledger, and transaction registers", ["view", "print", "export"]),
    # Administration
    ("administration", "Administration", "Settings", "/admin", None, 80, "System control, modules, roles, permissions, and audit", ["view", "configure"]),
    ("admin_dashboard", "Admin Dashboard", "Activity", "/admin/dashboard", "administration", 81, "System health, user stats, and activity overview", ["view"]),
    ("user_management", "User Management", "UserCog", "/admin/users", "administration", 82, "Create users, assign roles, godowns, and overrides", ["view", "create", "edit", "delete", "configure"]),
    ("role_management", "Role Management", "Shield", "/admin/roles", "administration", 83, "Create and configure custom roles", ["view", "create", "edit", "delete"]),
    ("module_management", "Module Management", "Puzzle", "/admin/modules", "administration", 84, "Enable/disable modules, functions, and dependencies", ["view", "create", "edit", "delete", "configure"]),
    ("permission_management", "Permission Management", "KeyRound", "/admin/permissions", "administration", 85, "Granular role, user, and field permission matrix", ["view", "edit", "configure"]),
    ("workflow_management", "Approval Workflows", "GitBranch", "/admin/workflows", "administration", 86, "Configure multi-level approval rules and limits", ["view", "create", "edit", "delete", "configure"]),
    ("audit_logs", "Audit Logs", "History", "/admin/audit-logs", "administration", 87, "Immutable security and financial audit trail", ["view", "export"]),
    ("system_settings", "System Settings", "Sliders", "/admin/settings", "administration", 88, "Company, financial year, and database backup", ["view", "edit", "configure"]),
]


ROLE_DEFINITIONS = [
    ("administrator", "Administrator", "Full control over all modules, functions, users, roles, workflows, and logs", True),
    ("senior_accountant", "Senior Accountant", "Manages ledgers, groups, journal entries, approvals, and financial reports", False),
    ("junior_accountant", "Junior Accountant", "Prepares sales, purchase, payment, and receipt entries with limited views", False),
    ("purchase_manager", "Purchase Manager", "Manages suppliers, purchase orders, purchase invoices, and approvals", False),
    ("sales_manager", "Sales Manager", "Manages customers, sales orders, sales invoices, and approvals", False),
    ("godown_manager", "Godown Manager", "Manages assigned godown stock inward, outward, transfers, and adjustments", False),
    ("godown_staff", "Godown Staff", "Records physical stock movements and verification in assigned godowns", False),
    ("auditor", "Auditor", "Read-only access to accounting, reports, and audit logs", False),
]


def _grant_role_module_actions(
    db: Session,
    role_id: int,
    module_map: dict,
    perm_map: dict,
    grants: dict,
):
    """grants: {module_code: [action_codes]}"""
    enabled_parents = set()
    assigned_mods = {
        r[0] for r in db.query(RoleModuleAssignment.module_id).filter(RoleModuleAssignment.role_id == role_id).all()
    }
    for mod_code, actions in grants.items():
        mod = module_map.get(mod_code)
        if not mod:
            continue
        if mod.parent_module_id:
            enabled_parents.add(mod.parent_module_id)

        if mod.id not in assigned_mods:
            db.add(RoleModuleAssignment(role_id=role_id, module_id=mod.id, is_enabled=True))
            assigned_mods.add(mod.id)

        fns = db.query(ModuleFunction).filter(ModuleFunction.module_id == mod.id).all()
        for fn in fns:
            if fn.action_code in actions:
                pid = perm_map.get(fn.action_code)
                if pid:
                    exists = (
                        db.query(RolePermission)
                        .filter(
                            RolePermission.role_id == role_id,
                            RolePermission.module_function_id == fn.id,
                            RolePermission.permission_id == pid,
                        )
                        .first()
                    )
                    if not exists:
                        db.add(
                            RolePermission(
                                role_id=role_id,
                                module_function_id=fn.id,
                                permission_id=pid,
                                granted=True,
                            )
                        )

    for parent_id in enabled_parents:
        if parent_id not in assigned_mods:
            db.add(RoleModuleAssignment(role_id=role_id, module_id=parent_id, is_enabled=True))
            assigned_mods.add(parent_id)


def seed_initial_data(db: Session) -> None:
    # 1. Permissions
    perm_map = {}
    for code, name, desc in PERMISSIONS_DEF:
        p = db.query(Permission).filter(Permission.code == code).first()
        if not p:
            p = Permission(code=code, name=name, description=desc)
            db.add(p)
            db.flush()
        perm_map[code] = p.id

    # 2. Modules & Functions
    module_map = {}
    for code, name, icon, route_path, parent_code, nav_order, desc, actions in MODULES_DEF:
        mod = db.query(Module).filter(Module.code == code).first()
        parent_id = module_map[parent_code].id if parent_code and parent_code in module_map else None
        if not mod:
            mod = Module(
                code=code,
                name=name,
                description=desc,
                icon=icon,
                route_path=route_path,
                parent_module_id=parent_id,
                nav_order=nav_order,
                is_enabled=True,
                is_custom=False,
                settings_json={},
            )
            db.add(mod)
            db.flush()
        module_map[code] = mod

        for idx, action in enumerate(actions):
            fn_code = f"{action}_{code}"
            fn = (
                db.query(ModuleFunction)
                .filter(ModuleFunction.module_id == mod.id, ModuleFunction.code == fn_code)
                .first()
            )
            if not fn:
                db.add(
                    ModuleFunction(
                        module_id=mod.id,
                        code=fn_code,
                        name=f"{action.capitalize()} {name}",
                        action_code=action,
                        description=f"Allow {action} operation in {name}",
                        is_enabled=True,
                        nav_order=(idx + 1) * 10,
                    )
                )
    db.flush()

    # Module dependencies (e.g., sales_invoice & purchase_invoice depend on accounting)
    dep_pairs = [
        ("sales_invoice", "ledger_management"),
        ("purchase_invoice", "ledger_management"),
        ("bank_reconciliation", "bank_accounts"),
    ]
    for m_code, dep_code in dep_pairs:
        m = module_map.get(m_code)
        d = module_map.get(dep_code)
        if m and d:
            exists = (
                db.query(ModuleDependency)
                .filter(ModuleDependency.module_id == m.id, ModuleDependency.depends_on_module_id == d.id)
                .first()
            )
            if not exists:
                db.add(ModuleDependency(module_id=m.id, depends_on_module_id=d.id, is_required=False))

    # 3. Roles
    role_map = {}
    for code, name, desc, is_sys in ROLE_DEFINITIONS:
        r = db.query(Role).filter(Role.code == code).first()
        if not r:
            r = Role(code=code, name=name, description=desc, is_system=is_sys, is_active=True)
            db.add(r)
            db.flush()
        role_map[code] = r

    # Seed default role permissions only if admin role has no module assignments yet
    admin_role = role_map["administrator"]
    has_any_assign = db.query(RoleModuleAssignment).filter(RoleModuleAssignment.role_id == admin_role.id).first()
    if not has_any_assign:
        # Administrator gets all modules and all actions
        all_grants = {
            mod.code: [fn.action_code for fn in db.query(ModuleFunction).filter(ModuleFunction.module_id == mod.id).all()]
            for mod in module_map.values()
        }
        _grant_role_module_actions(db, admin_role.id, module_map, perm_map, all_grants)

        _grant_role_module_actions(
            db,
            role_map["senior_accountant"].id,
            module_map,
            perm_map,
            {
                "dashboard": ["view"],
                "ledger_management": ["view", "create", "edit", "export"],
                "group_management": ["view", "create", "edit"],
                "journal_entries": ["view", "create", "edit", "approve", "reject", "cancel", "print", "export"],
                "payment_vouchers": ["view", "create", "edit", "approve", "reject", "print", "export"],
                "receipt_vouchers": ["view", "create", "edit", "approve", "reject", "print", "export"],
                "contra_vouchers": ["view", "create", "edit", "approve", "print"],
                "cost_centres": ["view", "create", "edit"],
                "sales_invoice": ["view", "approve", "reject", "print", "export"],
                "customer_management": ["view", "create", "edit"],
                "sales_returns": ["view", "approve", "reject", "print"],
                "purchase_invoice": ["view", "approve", "reject", "print", "export"],
                "supplier_management": ["view", "create", "edit"],
                "purchase_returns": ["view", "approve", "reject", "print"],
                "stock_management": ["view"],
                "bank_accounts": ["view", "create", "edit"],
                "bank_reconciliation": ["view", "edit", "export"],
                "cheque_management": ["view", "create", "edit"],
                "workflows": ["view", "approve", "reject"],
                "profit_loss": ["view", "print", "export"],
                "balance_sheet": ["view", "print", "export"],
                "trial_balance": ["view", "print", "export"],
                "cash_flow": ["view", "print", "export"],
                "stock_reports": ["view", "print", "export"],
                "registers": ["view", "print", "export"],
            },
        )

        _grant_role_module_actions(
            db,
            role_map["junior_accountant"].id,
            module_map,
            perm_map,
            {
                "dashboard": ["view"],
                "ledger_management": ["view"],
                "journal_entries": ["view", "create", "edit", "print"],
                "payment_vouchers": ["view", "create", "edit", "print"],
                "receipt_vouchers": ["view", "create", "edit", "print"],
                "sales_invoice": ["view", "create", "edit", "print"],
                "customer_management": ["view"],
                "purchase_invoice": ["view", "create", "edit", "print"],
                "supplier_management": ["view"],
                "registers": ["view", "print"],
            },
        )

        _grant_role_module_actions(
            db,
            role_map["purchase_manager"].id,
            module_map,
            perm_map,
            {
                "dashboard": ["view"],
                "purchase_invoice": ["view", "create", "edit", "approve", "reject", "print", "export"],
                "purchase_order": ["view", "create", "edit", "cancel", "print"],
                "supplier_management": ["view", "create", "edit", "import", "export"],
                "purchase_returns": ["view", "create", "edit", "approve", "print"],
                "stock_management": ["view"],
                "workflows": ["view", "approve", "reject"],
                "registers": ["view", "print", "export"],
            },
        )

        _grant_role_module_actions(
            db,
            role_map["sales_manager"].id,
            module_map,
            perm_map,
            {
                "dashboard": ["view"],
                "sales_invoice": ["view", "create", "edit", "approve", "reject", "print", "export"],
                "sales_order": ["view", "create", "edit", "cancel", "print"],
                "customer_management": ["view", "create", "edit", "import", "export"],
                "sales_returns": ["view", "create", "edit", "approve", "print"],
                "stock_management": ["view"],
                "workflows": ["view", "approve", "reject"],
                "registers": ["view", "print", "export"],
            },
        )

        _grant_role_module_actions(
            db,
            role_map["godown_manager"].id,
            module_map,
            perm_map,
            {
                "dashboard": ["view"],
                "stock_management": ["view", "create", "edit", "export"],
                "stock_inward": ["view", "create", "edit", "approve", "export"],
                "stock_outward": ["view", "create", "edit", "approve", "export"],
                "stock_transfer": ["view", "create", "edit", "approve"],
                "godown_management": ["view", "edit"],
                "stock_adjustment": ["view", "create", "edit", "approve"],
                "stock_reports": ["view", "print", "export"],
            },
        )

        _grant_role_module_actions(
            db,
            role_map["godown_staff"].id,
            module_map,
            perm_map,
            {
                "dashboard": ["view"],
                "stock_management": ["view"],
                "stock_inward": ["view", "create"],
                "stock_outward": ["view", "create"],
                "stock_transfer": ["view", "create"],
                "godown_management": ["view"],
                "stock_adjustment": ["view", "create"],
            },
        )

        _grant_role_module_actions(
            db,
            role_map["auditor"].id,
            module_map,
            perm_map,
            {
                "dashboard": ["view"],
                "ledger_management": ["view", "export"],
                "group_management": ["view"],
                "journal_entries": ["view", "print", "export"],
                "payment_vouchers": ["view", "print", "export"],
                "receipt_vouchers": ["view", "print", "export"],
                "sales_invoice": ["view", "print", "export"],
                "purchase_invoice": ["view", "print", "export"],
                "profit_loss": ["view", "print", "export"],
                "balance_sheet": ["view", "print", "export"],
                "trial_balance": ["view", "print", "export"],
                "cash_flow": ["view", "print", "export"],
                "stock_reports": ["view", "print", "export"],
                "registers": ["view", "print", "export"],
                "audit_logs": ["view", "export"],
            },
        )

    # 4. Default Admin User
    admin_user = db.query(User).filter(User.username == settings.DEFAULT_ADMIN_USERNAME).first()
    if not admin_user:
        admin_user = User(
            username=settings.DEFAULT_ADMIN_USERNAME,
            email=settings.DEFAULT_ADMIN_EMAIL,
            full_name="System Administrator",
            hashed_password=hash_password(settings.DEFAULT_ADMIN_PASSWORD),
            is_active=True,
            is_superuser=True,
            branch_name="Head Office",
        )
        db.add(admin_user)
        db.flush()
        db.add(UserRole(user_id=admin_user.id, role_id=admin_role.id))

    # 5. Default Company & Financial Year
    company = db.query(Company).first()
    if not company:
        company = Company(
            name="Apex Enterprises Pvt. Ltd.",
            legal_name="Apex Enterprises Private Limited",
            gstin="29AABCA1234D1Z5",
            pan="AABCA1234D",
            address="100 MG Road, Indiranagar, Bengaluru",
            state="Karnataka",
            phone="+91-80-40001234",
            email="accounts@apexenterprises.local",
            currency_symbol="₹",
            is_active=True,
        )
        db.add(company)
        db.flush()

    fy = db.query(FinancialYear).filter(FinancialYear.company_id == company.id).first()
    if not fy:
        fy = FinancialYear(
            company_id=company.id,
            name="FY 2026-27",
            start_date=date(2026, 4, 1),
            end_date=date(2027, 3, 31),
            is_active=True,
            is_closed=False,
        )
        db.add(fy)
        db.flush()

    # 6. Standard Tally Accounting Groups
    groups_def = [
        ("Capital Account", "CAPITAL", "equity", False),
        ("Current Assets", "CURRENT_ASSETS", "assets", False),
        ("Fixed Assets", "FIXED_ASSETS", "assets", False),
        ("Current Liabilities", "CURRENT_LIABILITIES", "liabilities", False),
        ("Loans (Liability)", "LOANS", "liabilities", False),
        ("Sales Accounts", "SALES_ACCOUNTS", "income", True),
        ("Purchase Accounts", "PURCHASE_ACCOUNTS", "expenses", True),
        ("Direct Expenses", "DIRECT_EXPENSES", "expenses", True),
        ("Indirect Expenses", "INDIRECT_EXPENSES", "expenses", False),
        ("Direct Income", "DIRECT_INCOME", "income", True),
        ("Indirect Income", "INDIRECT_INCOME", "income", False),
        ("Bank Accounts", "BANK_ACCOUNTS", "assets", False),
        ("Cash-in-Hand", "CASH_IN_HAND", "assets", False),
        ("Sundry Debtors", "SUNDRY_DEBTORS", "assets", False),
        ("Sundry Creditors", "SUNDRY_CREDITORS", "liabilities", False),
        ("Duties & Taxes", "DUTIES_TAXES", "liabilities", False),
    ]
    group_map = {}
    for g_name, g_code, nature, gross in groups_def:
        g = db.query(LedgerGroup).filter(LedgerGroup.company_id == company.id, LedgerGroup.name == g_name).first()
        if not g:
            g = LedgerGroup(
                company_id=company.id,
                name=g_name,
                code=g_code,
                nature=nature,
                affects_gross_profit=gross,
                is_system=True,
            )
            db.add(g)
            db.flush()
        group_map[g_code] = g

    # Default Core Ledgers
    ledgers_def = [
        ("Cash", "CASH-001", "CASH_IN_HAND", Decimal("50000.00"), "Dr", False, True),
        ("HDFC Bank Current A/c", "BANK-001", "BANK_ACCOUNTS", Decimal("250000.00"), "Dr", True, False),
        ("Owner's Capital", "CAP-001", "CAPITAL", Decimal("300000.00"), "Cr", False, False),
        ("Sales Account", "SAL-001", "SALES_ACCOUNTS", Decimal("0.00"), "Cr", False, False),
        ("Purchase Account", "PUR-001", "PURCHASE_ACCOUNTS", Decimal("0.00"), "Dr", False, False),
        ("Output GST", "TAX-OUT", "DUTIES_TAXES", Decimal("0.00"), "Cr", False, False),
        ("Input GST", "TAX-IN", "DUTIES_TAXES", Decimal("0.00"), "Dr", False, False),
        ("Office Rent & Utilities", "EXP-001", "INDIRECT_EXPENSES", Decimal("0.00"), "Dr", False, False),
    ]
    for l_name, l_code, g_code, ob, ob_type, is_bank, is_cash in ledgers_def:
        l = db.query(Ledger).filter(Ledger.company_id == company.id, Ledger.name == l_name).first()
        if not l:
            db.add(
                Ledger(
                    company_id=company.id,
                    name=l_name,
                    code=l_code,
                    group_id=group_map[g_code].id,
                    opening_balance=ob,
                    opening_balance_type=ob_type,
                    is_bank_account=is_bank,
                    is_cash_account=is_cash,
                )
            )

    # 7. Voucher Types
    vtypes_def = [
        ("Payment", "payment", "PAY", False),
        ("Receipt", "receipt", "REC", False),
        ("Contra", "contra", "CNT", False),
        ("Journal", "journal", "JRN", False),
        ("Sales", "sales", "SLS", False),
        ("Purchase", "purchase", "PUR", True),
        ("Debit Note", "debit_note", "DBN", False),
        ("Credit Note", "credit_note", "CRN", False),
    ]
    for vt_name, vt_code, prefix, req_app in vtypes_def:
        vt = db.query(VoucherType).filter(VoucherType.code == vt_code).first()
        if not vt:
            db.add(
                VoucherType(
                    name=vt_name,
                    code=vt_code,
                    prefix=prefix,
                    numbering_method="auto",
                    next_number=1,
                    requires_approval=req_app,
                    is_active=True,
                )
            )

    # 8. Inventory Masters
    for u_name, u_sym, dec in [("Numbers", "Nos", 0), ("Kilograms", "Kg", 2), ("Boxes", "Box", 0), ("Pieces", "Pcs", 0)]:
        if not db.query(Unit).filter(Unit.company_id == company.id, Unit.symbol == u_sym).first():
            db.add(Unit(company_id=company.id, name=u_name, symbol=u_sym, decimal_places=dec))

    if not db.query(StockGroup).filter(StockGroup.company_id == company.id, StockGroup.name == "General Stock").first():
        db.add(StockGroup(company_id=company.id, name="General Stock"))

    for g_name, g_code, loc in [("Main Godown", "GDN-A", "Bengaluru HQ"), ("Secondary Godown", "GDN-B", "Peenya Industrial Area")]:
        if not db.query(Godown).filter(Godown.company_id == company.id, Godown.name == g_name).first():
            db.add(Godown(company_id=company.id, name=g_name, code=g_code, location=loc))

    # 9. Default Approval Workflows
    if not db.query(ApprovalWorkflow).first():
        wf1 = ApprovalWorkflow(
            name="Standard Purchase Approval (Below ₹10,000)",
            module_code="purchase_invoice",
            document_type="purchase_invoice",
            min_amount=Decimal("0.00"),
            max_amount=Decimal("10000.00"),
            levels_required=1,
            allow_self_approval=False,
            is_active=True,
        )
        db.add(wf1)
        db.flush()
        db.add(
            ApprovalStep(
                workflow_id=wf1.id,
                step_order=1,
                step_name="Senior Accountant Review",
                required_role_id=role_map["senior_accountant"].id,
                can_post=True,
                max_approval_limit=Decimal("10000.00"),
            )
        )

        wf2 = ApprovalWorkflow(
            name="High-Value Purchase Approval (Above ₹10,000)",
            module_code="purchase_invoice",
            document_type="purchase_invoice",
            min_amount=Decimal("10000.01"),
            max_amount=None,
            levels_required=2,
            allow_self_approval=False,
            is_active=True,
        )
        db.add(wf2)
        db.flush()
        db.add(
            ApprovalStep(
                workflow_id=wf2.id,
                step_order=1,
                step_name="Senior Accountant Verification",
                required_role_id=role_map["senior_accountant"].id,
                can_post=False,
                max_approval_limit=None,
            )
        )
        db.add(
            ApprovalStep(
                workflow_id=wf2.id,
                step_order=2,
                step_name="Administrator Final Approval",
                required_role_id=admin_role.id,
                can_post=True,
                max_approval_limit=None,
            )
        )

    # 10. System Settings
    defaults = [
        ("enable_maker_checker", "true", "Enforce maker-checker approval workflow on configured documents"),
        ("allow_negative_stock", "false", "Allow stock outward even if godown balance becomes negative"),
        ("default_gst_rate", "18", "Default GST percentage for new items"),
    ]
    for k, v, desc in defaults:
        if not db.query(SystemSetting).filter(SystemSetting.key == k).first():
            db.add(SystemSetting(key=k, value=v, description=desc))

    db.commit()
