import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatCurrency } from "@/lib/utils";
import { Button, Card, CardContent, CardHeader, CardTitle, Input, Label, Modal } from "@/components/ui/primitives";
import { Plus, Warehouse } from "lucide-react";

export function GodownsPage() {
  const qc = useQueryClient();
  const { companyId, hasPermission } = useAuth();
  const [selectedGodownId, setSelectedGodownId] = useState<number | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ name: "", code: "", location: "", manager_name: "" });

  const { data: godowns = [] } = useQuery({
    queryKey: ["godowns", companyId],
    queryFn: () => apiFetch<any[]>(`/api/inventory/godowns?company_id=${companyId}`),
  });

  const activeId = selectedGodownId || godowns[0]?.id;
  const { data: godownStock } = useQuery({
    queryKey: ["godown_stock", activeId, companyId],
    queryFn: () => apiFetch<any>(`/api/inventory/godowns/${activeId}/stock?company_id=${companyId}`),
    enabled: !!activeId,
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/inventory/godowns", {
      method: "POST",
      body: JSON.stringify({ ...form, company_id: companyId }),
    });
    setShowCreate(false);
    setForm({ name: "", code: "", location: "", manager_name: "" });
    qc.invalidateQueries({ queryKey: ["godowns"] });
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Godown / Warehouse Management</h1>
          <p className="text-sm text-slate-500">Location-wise stock visibility (restricted to assigned godowns for warehouse staff)</p>
        </div>
        {hasPermission("godown_management", "create") && (
          <Button onClick={() => setShowCreate(true)}><Plus className="h-4 w-4" /> Add Godown</Button>
        )}
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {godowns.map((g) => (
          <Card
            key={g.id}
            onClick={() => setSelectedGodownId(g.id)}
            className={`cursor-pointer transition-all ${activeId === g.id ? "ring-2 ring-blue-600" : "hover:bg-slate-50"}`}
          >
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2">
                <Warehouse className="h-4 w-4 text-blue-600" />
                {g.name}
              </CardTitle>
              <div className="text-xs text-slate-500">Code: <code>{g.code}</code></div>
            </CardHeader>
            <CardContent className="text-xs text-slate-600">
              <div>Location: {g.location || "-"}</div>
              <div>Manager: {g.manager_name || "-"}</div>
            </CardContent>
          </Card>
        ))}
      </div>

      {godownStock && (
        <Card>
          <CardHeader><CardTitle>Stock in {godownStock.godown.name}</CardTitle></CardHeader>
          <CardContent className="p-0">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
                <tr>
                  <th className="px-4 py-2.5">Item</th>
                  <th className="px-4 py-2.5">SKU</th>
                  <th className="px-4 py-2.5 text-right">Quantity</th>
                  <th className="px-4 py-2.5 text-right">Value</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {godownStock.items.map((it: any) => (
                  <tr key={it.stock_item_id}>
                    <td className="px-4 py-2 font-medium">{it.name}</td>
                    <td className="px-4 py-2 font-mono text-xs">{it.sku}</td>
                    <td className="px-4 py-2 text-right font-mono">{it.quantity} {it.unit}</td>
                    <td className="px-4 py-2 text-right font-mono">{formatCurrency(it.stock_value)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Godown">
        <form onSubmit={handleCreate} className="space-y-3">
          <div className="space-y-1"><Label>Name</Label><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required /></div>
          <div className="space-y-1"><Label>Code</Label><Input value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} required /></div>
          <div className="space-y-1"><Label>Location</Label><Input value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} /></div>
          <div className="space-y-1"><Label>Manager Name</Label><Input value={form.manager_name} onChange={(e) => setForm({ ...form, manager_name: e.target.value })} /></div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button type="submit">Create</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
