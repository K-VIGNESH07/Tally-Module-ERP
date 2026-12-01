import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, downloadFile, getAccessToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatCurrency } from "@/lib/utils";
import { Badge, Button, Card, CardContent, Input, Label, Modal, Select } from "@/components/ui/primitives";
import { Download, Plus, Upload } from "lucide-react";

export function StockItemsPage() {
  const qc = useQueryClient();
  const { companyId, hasPermission } = useAuth();
  const [showCreate, setShowCreate] = useState(false);
  const [msg, setMsg] = useState("");
  const [form, setForm] = useState({
    name: "",
    sku: "",
    unit_id: "",
    stock_group_id: "",
    hsn_code: "",
    gst_rate: "18",
    standard_cost: "0",
    selling_price: "0",
    reorder_level: "5",
    opening_qty: "0",
    opening_godown_id: "",
  });

  const canCreate = hasPermission("stock_management", "create");
  const canImport = hasPermission("stock_management", "import");
  const canExport = hasPermission("stock_management", "export");

  const { data: items = [] } = useQuery({
    queryKey: ["stock_items", companyId],
    queryFn: () => apiFetch<any[]>(`/api/inventory/items?company_id=${companyId}`),
  });
  const { data: units = [] } = useQuery({
    queryKey: ["units", companyId],
    queryFn: () => apiFetch<any[]>(`/api/inventory/units?company_id=${companyId}`),
    enabled: showCreate,
  });
  const { data: groups = [] } = useQuery({
    queryKey: ["stock_groups", companyId],
    queryFn: () => apiFetch<any[]>(`/api/inventory/groups?company_id=${companyId}`),
    enabled: showCreate,
  });
  const { data: godowns = [] } = useQuery({
    queryKey: ["godowns", companyId],
    queryFn: () => apiFetch<any[]>(`/api/inventory/godowns?company_id=${companyId}`).catch(() => []),
    enabled: showCreate,
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg("");
    try {
      await apiFetch("/api/inventory/items", {
        method: "POST",
        body: JSON.stringify({
          company_id: companyId,
          name: form.name,
          sku: form.sku,
          unit_id: Number(form.unit_id),
          stock_group_id: form.stock_group_id ? Number(form.stock_group_id) : null,
          hsn_code: form.hsn_code || null,
          gst_rate: Number(form.gst_rate),
          standard_cost: Number(form.standard_cost),
          selling_price: Number(form.selling_price),
          reorder_level: Number(form.reorder_level),
          opening_qty: Number(form.opening_qty || 0),
          opening_rate: Number(form.standard_cost || 0),
          opening_godown_id: form.opening_godown_id ? Number(form.opening_godown_id) : null,
        }),
      });
      setShowCreate(false);
      qc.invalidateQueries({ queryKey: ["stock_items"] });
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  const handleImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(`/api/data/import/stock_items?company_id=${companyId}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${getAccessToken()}` },
      body: fd,
    });
    const d = await res.json();
    setMsg(`Imported ${d.created} stock items`);
    qc.invalidateQueries({ queryKey: ["stock_items"] });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Stock Management</h1>
          <p className="text-sm text-slate-500">Inventory items, valuation, reorder alerts, and godown breakdown</p>
        </div>
        <div className="flex gap-2">
          {canImport && (
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border bg-white px-3 py-2 text-xs font-medium hover:bg-slate-50">
              <Upload className="h-3.5 w-3.5" /> Import
              <input type="file" accept=".csv,.xlsx" className="hidden" onChange={handleImport} />
            </label>
          )}
          {canExport && (
            <Button size="sm" variant="outline" onClick={() => downloadFile(`/api/data/export/stock_items?fmt=xlsx&company_id=${companyId}`, "stock_items.xlsx")}>
              <Download className="h-3.5 w-3.5" /> Export
            </Button>
          )}
          {canCreate && (
            <Button onClick={() => setShowCreate(true)}><Plus className="h-4 w-4" /> Add Stock Item</Button>
          )}
        </div>
      </div>

      {msg && <div className="rounded border border-blue-200 bg-blue-50 p-3 text-xs text-blue-800">{msg}</div>}

      <Card>
        <CardContent className="p-0 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
              <tr>
                <th className="px-4 py-3">Item / SKU</th>
                <th className="px-4 py-3">Unit / HSN</th>
                <th className="px-4 py-3 text-right">Cost / Sell</th>
                <th className="px-4 py-3 text-right">Qty On Hand</th>
                <th className="px-4 py-3 text-right">Stock Value</th>
                <th className="px-4 py-3">Godown Breakdown</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {items.map((it) => (
                <tr key={it.id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5">
                    <div className="font-semibold text-slate-900">{it.name}</div>
                    <div className="text-xs text-slate-500">SKU: <code>{it.sku}</code></div>
                  </td>
                  <td className="px-4 py-2.5 text-xs">{it.unit_symbol} • GST {it.gst_rate}%</td>
                  <td className="px-4 py-2.5 text-right font-mono text-xs">
                    {formatCurrency(it.standard_cost)} / {formatCurrency(it.selling_price)}
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono font-semibold">
                    {it.quantity_on_hand} {it.unit_symbol}
                    {it.below_reorder && <Badge variant="warning" className="ml-2">Low</Badge>}
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono">{formatCurrency(it.stock_value)}</td>
                  <td className="px-4 py-2.5 text-xs text-slate-600">
                    {it.godown_breakdown.length === 0
                      ? "-"
                      : it.godown_breakdown.map((g: any) => `${g.godown_name}: ${g.quantity}`).join(" | ")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Stock Item" wide>
        <form onSubmit={handleCreate} className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1"><Label>Item Name</Label><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required /></div>
            <div className="space-y-1"><Label>SKU</Label><Input value={form.sku} onChange={(e) => setForm({ ...form, sku: e.target.value })} required /></div>
            <div className="space-y-1">
              <Label>Unit</Label>
              <Select value={form.unit_id} onChange={(e) => setForm({ ...form, unit_id: e.target.value })} required>
                <option value="">Select Unit...</option>
                {units.map((u) => <option key={u.id} value={u.id}>{u.name} ({u.symbol})</option>)}
              </Select>
            </div>
            <div className="space-y-1">
              <Label>Stock Group</Label>
              <Select value={form.stock_group_id} onChange={(e) => setForm({ ...form, stock_group_id: e.target.value })}>
                <option value="">None</option>
                {groups.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
              </Select>
            </div>
            <div className="space-y-1"><Label>Standard Cost</Label><Input type="number" step="0.01" value={form.standard_cost} onChange={(e) => setForm({ ...form, standard_cost: e.target.value })} /></div>
            <div className="space-y-1"><Label>Selling Price</Label><Input type="number" step="0.01" value={form.selling_price} onChange={(e) => setForm({ ...form, selling_price: e.target.value })} /></div>
            <div className="space-y-1"><Label>GST %</Label><Input type="number" value={form.gst_rate} onChange={(e) => setForm({ ...form, gst_rate: e.target.value })} /></div>
            <div className="space-y-1"><Label>Reorder Level</Label><Input type="number" value={form.reorder_level} onChange={(e) => setForm({ ...form, reorder_level: e.target.value })} /></div>
            <div className="space-y-1"><Label>Opening Quantity</Label><Input type="number" value={form.opening_qty} onChange={(e) => setForm({ ...form, opening_qty: e.target.value })} /></div>
            <div className="space-y-1">
              <Label>Opening Godown</Label>
              <Select value={form.opening_godown_id} onChange={(e) => setForm({ ...form, opening_godown_id: e.target.value })}>
                <option value="">Default Godown</option>
                {godowns.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
              </Select>
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button type="submit">Create Item</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
