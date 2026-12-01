import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { formatCurrency } from "@/lib/utils";
import { Badge, Button, Card, CardContent } from "@/components/ui/primitives";
import { Check, X } from "lucide-react";

export function ApprovalsPage() {
  const qc = useQueryClient();
  const [status, setStatus] = useState("pending");
  const [error, setError] = useState("");

  const { data: requests = [] } = useQuery({
    queryKey: ["approval_requests", status],
    queryFn: () => apiFetch<any[]>(`/api/workflows/requests?status=${status}`),
  });

  const handleAction = async (id: number, action: "approve" | "reject") => {
    setError("");
    try {
      await apiFetch(`/api/workflows/requests/${id}/action`, {
        method: "POST",
        body: JSON.stringify({ action }),
      });
      qc.invalidateQueries({ queryKey: ["approval_requests"] });
      qc.invalidateQueries({ queryKey: ["dashboard_kpis"] });
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Approval Inbox</h1>
          <p className="text-sm text-slate-500">Multi-level maker-checker review queue</p>
        </div>
        <div className="flex gap-2">
          {["pending", "approved", "rejected"].map((st) => (
            <Button key={st} size="sm" variant={status === st ? "default" : "outline"} onClick={() => setStatus(st)}>
              <span className="capitalize">{st}</span>
            </Button>
          ))}
        </div>
      </div>

      {error && <div className="rounded border border-red-200 bg-red-50 p-3 text-xs text-red-700">{error}</div>}

      <Card>
        <CardContent className="p-0 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
              <tr>
                <th className="px-4 py-3">Document</th>
                <th className="px-4 py-3">Workflow</th>
                <th className="px-4 py-3">Requested By</th>
                <th className="px-4 py-3 text-right">Amount</th>
                <th className="px-4 py-3">Step</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {requests.length === 0 ? (
                <tr><td colSpan={6} className="py-8 text-center text-slate-400">No {status} requests</td></tr>
              ) : (
                requests.map((r) => (
                  <tr key={r.id}>
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{r.document_number}</div>
                      <div className="text-xs text-slate-500">{r.document_type}</div>
                    </td>
                    <td className="px-4 py-3 text-xs">{r.workflow_name}</td>
                    <td className="px-4 py-3 text-xs">{r.requested_by_name}</td>
                    <td className="px-4 py-3 text-right font-mono font-semibold">{formatCurrency(r.amount)}</td>
                    <td className="px-4 py-3">
                      <Badge variant="warning">Step {r.current_step}/{r.total_steps}: {r.current_step_name}</Badge>
                    </td>
                    <td className="px-4 py-3 text-right">
                      {status === "pending" && r.can_act ? (
                        <div className="inline-flex gap-1.5">
                          <Button size="sm" onClick={() => handleAction(r.id, "approve")}>
                            <Check className="h-3.5 w-3.5" /> Approve
                          </Button>
                          <Button size="sm" variant="destructive" onClick={() => handleAction(r.id, "reject")}>
                            <X className="h-3.5 w-3.5" /> Reject
                          </Button>
                        </div>
                      ) : (
                        <span className="text-xs text-slate-400">{r.status}</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
