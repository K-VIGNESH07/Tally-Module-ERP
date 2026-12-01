# TallyModular ERP

A locally hosted, modular, permission-driven accounting and business management web application inspired by Tally Prime.

## Quick Start (Windows)

Run the single startup script from the project root:

```powershell
.\start.ps1
```
or double-click `start.bat`.

- **Web App:** `http://localhost:5173` (accessible across your local network at `http://<YOUR-WINDOWS-IP>:5173`)
- **Backend API & Swagger Docs:** `http://localhost:8000/docs`
- **Default Administrator:** `admin` / `Admin@123` (configured in `.env`)

## Architecture Highlights

- **Dynamic Module & Function Engine:** Create new modules, enable/disable modules or individual functions without losing data, configure module dependencies, and assign access per role or per user.
- **Granular RBAC + Field & Godown Controls:** Role-level permissions, user-specific Allow/Deny overrides, field visibility/editability rules, and godown/warehouse isolation enforced on every backend API endpoint.
- **Double-Entry Accounting Engine:** Decimal-only arithmetic (`Numeric(18, 2)` / `decimal.Decimal`), strict `Total Debit = Total Credit` validation, financial year enforcement, idempotent invoice posting, and reversal entries for cancelled posted vouchers.
- **Configurable Maker-Checker Workflows:** Multi-level approval rules with amount thresholds and self-approval blocking.
- **Reports, Import/Export & Backup:** Live Trial Balance, Profit & Loss, Balance Sheet, Cash Flow, Day Book, General Ledger, Outstanding Receivables/Payables, Stock & Godown reports; Excel/CSV/PDF export, Tally XML-ready export, and SQLite online backup/restore.
