import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button, Card, CardContent, Input, Label, Modal } from "@/components/ui/primitives";
import { Plus } from "lucide-react";

export function CostCentresPage() {
  const qc = useQueryClient();
  const { companyId, hasPermission } = useAuth();
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ name: "", code: "" });

  const { data: rows = [] } = useQuery({
    queryKey: ["cost_centres", companyId],
    queryFn: () => apiFetch<any[]>(`/api/accounting/cost-centres?company_id=${companyId}`),
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/accounting/cost-centres", {
      method: "POST",
      body: JSON.stringify({ ...form, company_id: companyId }),
    });
    setShowCreate(false);
    setForm({ name: "", code: "" });
    qc.invalidateQueries({ queryKey: ["cost_centres"] });
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Cost Centres</h1>
          <p className="text-sm text-slate-500">Track department or project-wise expenses</p>
        </div>
        {hasPermission("cost_centres", "create") && (
          <Button onClick={() => setShowCreate(true)}><Plus className="h-4 w-4" /> Add Cost Centre</Button>
        )}
      </div>

      <Card>
        <CardContent className="p-0">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
              <tr>
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Code</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {rows.map((c) => (
                <tr key={c.id}>
                  <td className="px-4 py-2.5 font-medium">{c.name}</td>
                  <td className="px-4 py-2.5 font-mono text-xs">{c.code}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Cost Centre">
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="space-y-1">
            <Label>Name</Label>
            <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
          </div>
          <div className="space-y-1">
            <Label>Code</Label>
            <Input value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} required />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button type="submit">Create</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
