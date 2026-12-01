import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { Badge, Card, CardContent, Input } from "@/components/ui/primitives";

export function AuditLogsPage() {
  const [tab, setTab] = useState<"audit" | "logins">("audit");
  const [moduleFilter, setModuleFilter] = useState("");

  const { data: logs = [] } = useQuery({
    queryKey: ["audit_logs", moduleFilter],
    queryFn: () =>
      apiFetch<any[]>(`/api/admin/audit-logs?limit=150${moduleFilter ? `&module=${encodeURIComponent(moduleFilter)}` : ""}`),
  });

  const { data: logins = [] } = useQuery({
    queryKey: ["login_history"],
    queryFn: () => apiFetch<any[]>("/api/admin/login-history?limit=150"),
    enabled: tab === "logins",
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Immutable Audit Logs</h1>
          <p className="text-sm text-slate-500">Tamper-proof trail of logins, approvals, accounting entries, and admin changes</p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => setTab("audit")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium ${tab === "audit" ? "bg-blue-600 text-white" : "bg-white border"}`}
          >
            Activity Logs
          </button>
          <button
            onClick={() => setTab("logins")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium ${tab === "logins" ? "bg-blue-600 text-white" : "bg-white border"}`}
          >
            Login History
          </button>
        </div>
      </div>

      {tab === "audit" ? (
        <div className="space-y-3">
          <Input
            className="max-w-xs"
            placeholder="Filter by module (e.g. purchase_invoice)"
            value={moduleFilter}
            onChange={(e) => setModuleFilter(e.target.value)}
          />
          <Card>
            <CardContent className="p-0 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 uppercase text-slate-500 border-b">
                  <tr>
                    <th className="px-4 py-2.5">Timestamp</th>
                    <th className="px-4 py-2.5">User</th>
                    <th className="px-4 py-2.5">Action</th>
                    <th className="px-4 py-2.5">Module</th>
                    <th className="px-4 py-2.5">Record</th>
                    <th className="px-4 py-2.5">Changes / Details</th>
                    <th className="px-4 py-2.5">IP</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {logs.map((l) => (
                    <tr key={l.id} className="hover:bg-slate-50">
                      <td className="px-4 py-2 whitespace-nowrap text-slate-500">{new Date(l.timestamp).toLocaleString()}</td>
                      <td className="px-4 py-2 font-medium">{l.username || "-"}</td>
                      <td className="px-4 py-2"><Badge variant="outline">{l.action}</Badge></td>
                      <td className="px-4 py-2">{l.module}</td>
                      <td className="px-4 py-2">{l.record_type} #{l.record_id}</td>
                      <td className="px-4 py-2 max-w-md truncate font-mono text-[11px] text-slate-600">
                        {l.updated_values ? JSON.stringify(l.updated_values) : l.details || "-"}
                      </td>
                      <td className="px-4 py-2 text-slate-400">{l.ip_address}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </div>
      ) : (
        <Card>
          <CardContent className="p-0 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 uppercase text-slate-500 border-b">
                <tr>
                  <th className="px-4 py-2.5">Timestamp</th>
                  <th className="px-4 py-2.5">Username</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">IP Address</th>
                  <th className="px-4 py-2.5">Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {logins.map((l) => (
                  <tr key={l.id}>
                    <td className="px-4 py-2 text-slate-500">{new Date(l.timestamp).toLocaleString()}</td>
                    <td className="px-4 py-2 font-medium">{l.username}</td>
                    <td className="px-4 py-2">
                      <Badge variant={l.success ? "success" : "destructive"}>{l.success ? "Success" : "Failed"}</Badge>
                    </td>
                    <td className="px-4 py-2">{l.ip_address}</td>
                    <td className="px-4 py-2 text-slate-500">{l.failure_reason || "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
