import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatCurrency } from "@/lib/utils";
import { Badge, Button, Card, CardContent, Input, Label, Modal, Select } from "@/components/ui/primitives";
import { Plus } from "lucide-react";

export function OrdersPage({ side }: { side: "sales" | "purchase" }) {
  const isSales = side === "sales";
  const modCode = isSales ? "sales_order" : "purchase_order";
  const baseApi = isSales ? "/api/sales" : "/api/purchase";

  const qc = useQueryClient();
  const { companyId, financialYearId, hasPermission } = useAuth();
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    party_id: "",
    order_date: new Date().toISOString().slice(0, 10),
    description: "",
    quantity: "1",
    rate: "0",
    gst_rate: "18",
    notes: "",
  });

  const { data: orders = [] } = useQuery({
    queryKey: ["orders", side, companyId],
    queryFn: () => apiFetch<any[]>(`${baseApi}/orders?company_id=${companyId}`),
  });

  const { data: parties = [] } = useQuery({
    queryKey: [isSales ? "customers" : "suppliers", companyId],
    queryFn: () => apiFetch<any[]>(`${baseApi}/${isSales ? "customers" : "suppliers"}?company_id=${companyId}`),
    enabled: showCreate,
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch(`${baseApi}/orders`, {
      method: "POST",
      body: JSON.stringify({
        company_id: companyId,
        financial_year_id: financialYearId,
        order_date: form.order_date,
        [isSales ? "customer_id" : "supplier_id"]: Number(form.party_id),
        notes: form.notes || null,
        items: [{ description: form.description, quantity: Number(form.quantity), rate: Number(form.rate), gst_rate: Number(form.gst_rate) }],
      }),
    });
    setShowCreate(false);
    qc.invalidateQueries({ queryKey: ["orders", side] });
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{isSales ? "Sales Orders" : "Purchase Orders"}</h1>
          <p className="text-sm text-slate-500">Manage confirmed {isSales ? "customer" : "supplier"} orders</p>
        </div>
        {hasPermission(modCode, "create") && (
          <Button onClick={() => setShowCreate(true)}><Plus className="h-4 w-4" /> New Order</Button>
        )}
      </div>

      <Card>
        <CardContent className="p-0">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
              <tr>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Order #</th>
                <th className="px-4 py-3">{isSales ? "Customer" : "Supplier"}</th>
                <th className="px-4 py-3 text-right">Amount</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {orders.map((o) => (
                <tr key={o.id}>
                  <td className="px-4 py-2.5 text-slate-600">{o.order_date}</td>
                  <td className="px-4 py-2.5 font-semibold">{o.order_number}</td>
                  <td className="px-4 py-2.5">{isSales ? o.customer_name : o.supplier_name}</td>
                  <td className="px-4 py-2.5 text-right font-mono">{formatCurrency(o.total_amount)}</td>
                  <td className="px-4 py-2.5"><Badge variant="success">{o.status}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title={`New ${isSales ? "Sales" : "Purchase"} Order`}>
        <form onSubmit={handleCreate} className="space-y-3">
          <div className="space-y-1">
            <Label>{isSales ? "Customer" : "Supplier"}</Label>
            <Select value={form.party_id} onChange={(e) => setForm({ ...form, party_id: e.target.value })} required>
              <option value="">Select...</option>
              {parties.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </Select>
          </div>
          <div className="space-y-1"><Label>Order Date</Label><Input type="date" value={form.order_date} onChange={(e) => setForm({ ...form, order_date: e.target.value })} required /></div>
          <div className="space-y-1"><Label>Item / Description</Label><Input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} required /></div>
          <div className="grid grid-cols-3 gap-2">
            <div className="space-y-1"><Label>Qty</Label><Input type="number" value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} required /></div>
            <div className="space-y-1"><Label>Rate</Label><Input type="number" value={form.rate} onChange={(e) => setForm({ ...form, rate: e.target.value })} required /></div>
            <div className="space-y-1"><Label>GST %</Label><Input type="number" value={form.gst_rate} onChange={(e) => setForm({ ...form, gst_rate: e.target.value })} /></div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button type="submit">Create Order</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
