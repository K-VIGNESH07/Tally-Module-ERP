import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "@/lib/auth";
import { Layout } from "@/components/Layout";
import { LoginPage } from "@/pages/LoginPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { AdminDashboardPage } from "@/pages/admin/AdminDashboardPage";
import { ModuleManagementPage } from "@/pages/admin/ModuleManagementPage";
import { UserManagementPage } from "@/pages/admin/UserManagementPage";
import { RoleManagementPage } from "@/pages/admin/RoleManagementPage";
import { PermissionMatrixPage } from "@/pages/admin/PermissionMatrixPage";
import { WorkflowConfigPage } from "@/pages/admin/WorkflowConfigPage";
import { AuditLogsPage } from "@/pages/admin/AuditLogsPage";
import { SystemSettingsPage } from "@/pages/admin/SystemSettingsPage";
import { LedgersPage } from "@/pages/accounting/LedgersPage";
import { LedgerGroupsPage } from "@/pages/accounting/LedgerGroupsPage";
import { VouchersPage } from "@/pages/accounting/VouchersPage";
import { CostCentresPage } from "@/pages/accounting/CostCentresPage";
import { PartyDirectoryPage } from "@/pages/operations/PartyDirectoryPage";
import { InvoicesPage } from "@/pages/operations/InvoicesPage";
import { OrdersPage } from "@/pages/operations/OrdersPage";
import { StockItemsPage } from "@/pages/inventory/StockItemsPage";
import { StockMovementsPage } from "@/pages/inventory/StockMovementsPage";
import { GodownsPage } from "@/pages/inventory/GodownsPage";
import { BankingPage } from "@/pages/banking/BankingPage";
import { ApprovalsPage } from "@/pages/workflows/ApprovalsPage";
import { ReportsPage } from "@/pages/reports/ReportsPage";
import { DynamicModulePage } from "@/pages/DynamicModulePage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="flex h-screen items-center justify-center text-sm text-slate-500">Loading...</div>;
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function ModuleGuard({ moduleCode, children }: { moduleCode?: string; children: React.ReactNode }) {
  const { hasModule } = useAuth();
  if (moduleCode && !hasModule(moduleCode)) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-center text-sm text-red-700">
        Access Denied: Module <code>{moduleCode}</code> is disabled or not assigned to your account.
      </div>
    );
  }
  return <>{children}</>;
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <Layout />
                </ProtectedRoute>
              }
            >
              <Route index element={<DashboardPage />} />

              {/* Accounting */}
              <Route path="accounting/ledgers" element={<ModuleGuard moduleCode="ledger_management"><LedgersPage /></ModuleGuard>} />
              <Route path="accounting/groups" element={<ModuleGuard moduleCode="group_management"><LedgerGroupsPage /></ModuleGuard>} />
              <Route path="accounting/vouchers" element={<VouchersPage />} />
              <Route path="accounting/cost-centres" element={<ModuleGuard moduleCode="cost_centres"><CostCentresPage /></ModuleGuard>} />

              {/* Sales */}
              <Route path="sales/customers" element={<ModuleGuard moduleCode="customer_management"><PartyDirectoryPage mode="customer" /></ModuleGuard>} />
              <Route path="sales/orders" element={<ModuleGuard moduleCode="sales_order"><OrdersPage side="sales" /></ModuleGuard>} />
              <Route path="sales/invoices" element={<ModuleGuard moduleCode="sales_invoice"><InvoicesPage side="sales" /></ModuleGuard>} />
              <Route path="sales/returns" element={<ModuleGuard moduleCode="sales_returns"><InvoicesPage side="sales" isReturn /></ModuleGuard>} />

              {/* Purchase */}
              <Route path="purchase/suppliers" element={<ModuleGuard moduleCode="supplier_management"><PartyDirectoryPage mode="supplier" /></ModuleGuard>} />
              <Route path="purchase/orders" element={<ModuleGuard moduleCode="purchase_order"><OrdersPage side="purchase" /></ModuleGuard>} />
              <Route path="purchase/invoices" element={<ModuleGuard moduleCode="purchase_invoice"><InvoicesPage side="purchase" /></ModuleGuard>} />
              <Route path="purchase/returns" element={<ModuleGuard moduleCode="purchase_returns"><InvoicesPage side="purchase" isReturn /></ModuleGuard>} />

              {/* Inventory */}
              <Route path="inventory/items" element={<ModuleGuard moduleCode="stock_management"><StockItemsPage /></ModuleGuard>} />
              <Route path="inventory/movements" element={<StockMovementsPage />} />
              <Route path="inventory/godowns" element={<ModuleGuard moduleCode="godown_management"><GodownsPage /></ModuleGuard>} />

              {/* Banking */}
              <Route path="banking/accounts" element={<ModuleGuard moduleCode="bank_accounts"><BankingPage initialTab="accounts" /></ModuleGuard>} />
              <Route path="banking/reconciliation" element={<ModuleGuard moduleCode="bank_reconciliation"><BankingPage initialTab="recon" /></ModuleGuard>} />
              <Route path="banking/cheques" element={<ModuleGuard moduleCode="cheque_management"><BankingPage initialTab="cheques" /></ModuleGuard>} />

              {/* Workflows & Reports */}
              <Route path="approvals" element={<ApprovalsPage />} />
              <Route path="reports" element={<ReportsPage />} />

              {/* Administration */}
              <Route path="admin/dashboard" element={<ModuleGuard moduleCode="admin_dashboard"><AdminDashboardPage /></ModuleGuard>} />
              <Route path="admin/modules" element={<ModuleGuard moduleCode="module_management"><ModuleManagementPage /></ModuleGuard>} />
              <Route path="admin/users" element={<ModuleGuard moduleCode="user_management"><UserManagementPage /></ModuleGuard>} />
              <Route path="admin/roles" element={<ModuleGuard moduleCode="role_management"><RoleManagementPage /></ModuleGuard>} />
              <Route path="admin/permissions" element={<ModuleGuard moduleCode="permission_management"><PermissionMatrixPage /></ModuleGuard>} />
              <Route path="admin/workflows" element={<ModuleGuard moduleCode="workflow_management"><WorkflowConfigPage /></ModuleGuard>} />
              <Route path="admin/audit-logs" element={<ModuleGuard moduleCode="audit_logs"><AuditLogsPage /></ModuleGuard>} />
              <Route path="admin/settings" element={<ModuleGuard moduleCode="system_settings"><SystemSettingsPage /></ModuleGuard>} />

              {/* Dynamic Custom Modules created by Admin */}
              <Route path="custom/:moduleCode" element={<DynamicModulePage />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
