import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { Activity, Clock, Puzzle, ShieldCheck, UserCheck, Users } from "lucide-react";

export function AdminDashboardPage() {
  const { data, isLoading } = useQuery({
    queryKey: ["admin_dashboard"],
    queryFn: () => apiFetch<any>("/api/admin/dashboard"),
  });

  if (isLoading || !data) return <div className="p-6 text-sm text-slate-500">Loading admin dashboard...</div>;

  const stats = [
    { label: "Total Users", value: data.total_users, icon: Users, color: "text-blue-600 bg-blue-50" },
    { label: "Active Users", value: data.active_users, icon: UserCheck, color: "text-emerald-600 bg-emerald-50" },
    { label: "Enabled Modules", value: `${data.enabled_modules} / ${data.total_modules}`, icon: Puzzle, color: "text-indigo-600 bg-indigo-50" },
    { label: "Disabled Modules", value: data.disabled_modules, icon: ShieldCheck, color: "text-amber-600 bg-amber-50" },
    { label: "Pending Approvals", value: data.pending_approvals, icon: Clock, color: "text-rose-600 bg-rose-50" },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Administrator Control Center</h1>
        <p className="text-sm text-slate-500">System health, active modules, user coverage, and audit activity</p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {stats.map((s) => {
          const Icon = s.icon;
          return (
            <Card key={s.label}>
              <CardContent className="flex items-center justify-between p-4">
                <div>
                  <div className="text-xs font-medium text-slate-500">{s.label}</div>
                  <div className="mt-1 text-2xl font-bold text-slate-900">{s.value}</div>
                </div>
                <div className={`rounded-lg p-2.5 ${s.color}`}>
                  <Icon className="h-5 w-5" />
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      <Card>
        <CardHeader className="flex flex-row items-center gap-2">
          <Activity className="h-4 w-4 text-blue-600" />
          <CardTitle>Recent System Activities</CardTitle>
        </CardHeader>
        <CardContent>
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b text-xs uppercase text-slate-500">
                <th className="py-2 pr-4">Time</th>
                <th className="py-2 pr-4">User</th>
                <th className="py-2 pr-4">Action</th>
                <th className="py-2 pr-4">Module</th>
                <th className="py-2">Record</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {data.recent_activities.map((a: any) => (
                <tr key={a.id} className="hover:bg-slate-50">
                  <td className="py-2 pr-4 text-xs text-slate-500">{new Date(a.timestamp).toLocaleString()}</td>
                  <td className="py-2 pr-4 font-medium">{a.username || "system"}</td>
                  <td className="py-2 pr-4"><Badge variant="outline">{a.action}</Badge></td>
                  <td className="py-2 pr-4 text-slate-600">{a.module}</td>
                  <td className="py-2 text-xs text-slate-500">{a.record_id || "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
