import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatCurrency } from "@/lib/utils";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import {
  ArrowDownLeft,
  ArrowUpRight,
  Banknote,
  Clock,
  Landmark,
  Package,
  ShoppingCart,
  TrendingUp,
} from "lucide-react";

export function DashboardPage() {
  const { companyId, financialYearId, hasPermission } = useAuth();

  const canViewDash = hasPermission("dashboard", "view");
  const { data, isLoading } = useQuery({
    queryKey: ["dashboard_kpis", companyId, financialYearId],
    queryFn: () =>
      apiFetch<any>(`/api/reports/dashboard?company_id=${companyId}&financial_year_id=${financialYearId}`),
    enabled: canViewDash,
  });

  if (!canViewDash) {
    return (
      <Card>
        <CardContent className="p-8 text-center text-sm text-slate-600">
          Welcome to TallyModular ERP. Select an authorized module from the sidebar to begin.
        </CardContent>
      </Card>
    );
  }

  if (isLoading || !data) {
    return <div className="p-6 text-sm text-slate-500">Loading dashboard metrics...</div>;
  }

  const kpis = [
    { label: "Total Sales", value: formatCurrency(data.total_sales), icon: TrendingUp, color: "text-emerald-600 bg-emerald-50" },
    { label: "Total Purchases", value: formatCurrency(data.total_purchases), icon: ShoppingCart, color: "text-blue-600 bg-blue-50" },
    { label: "Receivables", value: formatCurrency(data.receivables), icon: ArrowDownLeft, color: "text-indigo-600 bg-indigo-50" },
    { label: "Payables", value: formatCurrency(data.payables), icon: ArrowUpRight, color: "text-amber-600 bg-amber-50" },
    { label: "Cash Balance", value: formatCurrency(data.cash_balance), icon: Banknote, color: "text-teal-600 bg-teal-50" },
    { label: "Bank Balance", value: formatCurrency(data.bank_balance), icon: Landmark, color: "text-cyan-600 bg-cyan-50" },
    { label: "Stock Value", value: formatCurrency(data.stock_value), icon: Package, color: "text-violet-600 bg-violet-50" },
    { label: "Pending Approvals", value: String(data.pending_approvals), icon: Clock, color: "text-rose-600 bg-rose-50" },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Executive Dashboard</h1>
        <p className="text-sm text-slate-500">Real-time financial, inventory, and approval overview</p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <Card key={k.label}>
              <CardContent className="flex items-center justify-between p-5">
                <div>
                  <div className="text-xs font-medium text-slate-500">{k.label}</div>
                  <div className="mt-1 text-xl font-bold text-slate-900">{k.value}</div>
                </div>
                <div className={`rounded-lg p-2.5 ${k.color}`}>
                  <Icon className="h-5 w-5" />
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Recent Transactions</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b text-xs uppercase text-slate-500">
                  <th className="py-2 pr-4">Date</th>
                  <th className="py-2 pr-4">Voucher #</th>
                  <th className="py-2 pr-4">Type</th>
                  <th className="py-2 pr-4">Narration</th>
                  <th className="py-2 pr-4 text-right">Amount</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {data.recent_transactions.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-6 text-center text-slate-400">
                      No transactions recorded yet
                    </td>
                  </tr>
                ) : (
                  data.recent_transactions.map((t: any) => (
                    <tr key={t.id} className="hover:bg-slate-50">
                      <td className="py-2.5 pr-4 text-slate-600">{t.voucher_date}</td>
                      <td className="py-2.5 pr-4 font-medium text-slate-900">{t.voucher_number}</td>
                      <td className="py-2.5 pr-4">{t.voucher_type}</td>
                      <td className="py-2.5 pr-4 text-slate-600">{t.narration || "-"}</td>
                      <td className="py-2.5 pr-4 text-right font-mono font-medium">
                        {formatCurrency(t.total_amount)}
                      </td>
                      <td className="py-2.5">
                        <Badge
                          variant={
                            t.status === "posted"
                              ? "success"
                              : t.status === "pending_approval"
                              ? "warning"
                              : t.status === "cancelled" || t.status === "rejected"
                              ? "destructive"
                              : "outline"
                          }
                        >
                          {t.status}
                        </Badge>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
