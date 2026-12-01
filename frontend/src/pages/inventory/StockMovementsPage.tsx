import React, { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatCurrency } from "@/lib/utils";
import { Badge, Button, Card, CardContent, Input, Label, Modal, Select } from "@/components/ui/primitives";
import { Plus } from "lucide-react";

const MV_TO_MOD: Record<string, string> = {
  inward: "stock_inward",
  outward: "stock_outward",
  transfer: "stock_transfer",
  adjustment: "stock_adjustment",
};

export function StockMovementsPage() {
  const [params] = useSearchParams();
  const initialType = params.get("type") || "inward";
  const [mvType, setMvType] = useState(initialType);
  const [showCreate, setShowCreate] = useState(false);
  const [error, setError] = useState("");
  const qc = useQueryClient();
  const { companyId, financialYearId, hasPermission } = useAuth();

  const modCode = MV_TO_MOD[mvType] || "stock_inward";
  const canCreate = hasPermission(modCode, "create");

  const [form, setForm] = useState({
    movement_type: initialType,
    stock_item_id: "",
    source_godown_id: "",
    destination_godown_id: "",
    quantity: "1",
    unit_cost: "0",
    movement_date: new Date().toISOString().slice(0, 10),
    batch_number: "",
    expiry_date: "",
    notes: "",
  });

  const { data: movements = [] } = useQuery({
    queryKey: ["stock_movements", companyId, mvType],
    queryFn: () => apiFetch<any[]>(`/api/inventory/movements?company_id=${companyId}&movement_type=${mvType}`),
  });
  const { data: items = [] } = useQuery({
    queryKey: ["stock_items_mv", companyId],
    queryFn: () => apiFetch<any[]>(`/api/inventory/items?company_id=${companyId}`).catch(() => []),
    enabled: showCreate,
  });
  const { data: godowns = [] } = useQuery({
    queryKey: ["godowns_mv", companyId],
    queryFn: () => apiFetch<any[]>(`/api/inventory/godowns?company_id=${companyId}`).catch(() => []),
    enabled: showCreate,
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/inventory/movements", {
        method: "POST",
        body: JSON.stringify({
          company_id: companyId,
          financial_year_id: financialYearId,
          movement_type: form.movement_type,
          stock_item_id: Number(form.stock_item_id),
          source_godown_id: form.source_godown_id ? Number(form.source_godown_id) : null,
          destination_godown_id: form.destination_godown_id ? Number(form.destination_godown_id) : null,
          quantity: Number(form.quantity),
          unit_cost: Number(form.unit_cost || 0),
          movement_date: form.movement_date,
          batch_number: form.batch_number || null,
          expiry_date: form.expiry_date || null,
          notes: form.notes || null,
        }),
      });
      setShowCreate(false);
      qc.invalidateQueries({ queryKey: ["stock_movements"] });
      qc.invalidateQueries({ queryKey: ["stock_items"] });
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Stock Movements</h1>
          <p className="text-sm text-slate-500">Traceable inward, outward, inter-godown transfer, and physical adjustments</p>
        </div>
        <div className="flex gap-2">
          <Select className="w-44" value={mvType} onChange={(e) => setMvType(e.target.value)}>
            <option value="inward">Stock Inward</option>
            <option value="outward">Stock Outward</option>
            <option value="transfer">Stock Transfer</option>
            <option value="adjustment">Stock Adjustment</option>
          </Select>
          {canCreate && (
            <Button
              onClick={() => {
                setForm({ ...form, movement_type: mvType });
                setShowCreate(true);
              }}
            >
              <Plus className="h-4 w-4" /> Record {mvType}
            </Button>
          )}
        </div>
      </div>

      <Card>
        <CardContent className="p-0 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
              <tr>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Item</th>
                <th className="px-4 py-3">Source Godown</th>
                <th className="px-4 py-3">Destination Godown</th>
                <th className="px-4 py-3 text-right">Qty</th>
                <th className="px-4 py-3 text-right">Value</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {movements.map((m) => (
                <tr key={m.id}>
                  <td className="px-4 py-2.5 text-slate-600">{m.movement_date}</td>
                  <td className="px-4 py-2.5"><Badge variant="outline">{m.movement_type}</Badge></td>
                  <td className="px-4 py-2.5 font-medium">{m.stock_item_name}</td>
                  <td className="px-4 py-2.5 text-xs">{m.source_godown_name || "-"}</td>
                  <td className="px-4 py-2.5 text-xs">{m.destination_godown_name || "-"}</td>
                  <td className="px-4 py-2.5 text-right font-mono">{m.quantity}</td>
                  <td className="px-4 py-2.5 text-right font-mono">{formatCurrency(m.total_value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title={`Record Stock ${form.movement_type}`}>
        <form onSubmit={handleCreate} className="space-y-3">
          {error && <div className="rounded bg-red-50 p-2 text-xs text-red-700">{error}</div>}
          <div className="space-y-1">
            <Label>Stock Item</Label>
            <Select value={form.stock_item_id} onChange={(e) => setForm({ ...form, stock_item_id: e.target.value })} required>
              <option value="">Select Item...</option>
              {items.map((i) => <option key={i.id} value={i.id}>{i.name} ({i.sku})</option>)}
            </Select>
          </div>
          {(form.movement_type === "outward" || form.movement_type === "transfer") && (
            <div className="space-y-1">
              <Label>Source Godown</Label>
              <Select value={form.source_godown_id} onChange={(e) => setForm({ ...form, source_godown_id: e.target.value })} required>
                <option value="">Select Source...</option>
                {godowns.map((g) => <option key={g.id} value={g.id}>{g.name} ({g.code})</option>)}
              </Select>
            </div>
          )}
          {(form.movement_type === "inward" || form.movement_type === "transfer" || form.movement_type === "adjustment") && (
            <div className="space-y-1">
              <Label>Destination Godown</Label>
              <Select value={form.destination_godown_id} onChange={(e) => setForm({ ...form, destination_godown_id: e.target.value })} required>
                <option value="">Select Destination...</option>
                {godowns.map((g) => <option key={g.id} value={g.id}>{g.name} ({g.code})</option>)}
              </Select>
            </div>
          )}
          <div className="grid grid-cols-3 gap-2">
            <div className="space-y-1"><Label>Quantity</Label><Input type="number" step="0.01" value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} required /></div>
            <div className="space-y-1"><Label>Unit Cost</Label><Input type="number" step="0.01" value={form.unit_cost} onChange={(e) => setForm({ ...form, unit_cost: e.target.value })} /></div>
            <div className="space-y-1"><Label>Date</Label><Input type="date" value={form.movement_date} onChange={(e) => setForm({ ...form, movement_date: e.target.value })} required /></div>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div className="space-y-1"><Label>Batch # (Optional)</Label><Input value={form.batch_number} onChange={(e) => setForm({ ...form, batch_number: e.target.value })} /></div>
            <div className="space-y-1"><Label>Expiry Date</Label><Input type="date" value={form.expiry_date} onChange={(e) => setForm({ ...form, expiry_date: e.target.value })} /></div>
          </div>
          <div className="space-y-1"><Label>Notes</Label><Input value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button type="submit">Post Movement</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
