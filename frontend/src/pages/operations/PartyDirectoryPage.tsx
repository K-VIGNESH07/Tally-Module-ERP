import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, downloadFile, getAccessToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatCurrency } from "@/lib/utils";
import { Button, Card, CardContent, Input, Label, Modal } from "@/components/ui/primitives";
import { Download, Plus, Upload } from "lucide-react";

export function PartyDirectoryPage({ mode }: { mode: "customer" | "supplier" }) {
  const isCust = mode === "customer";
  const modCode = isCust ? "customer_management" : "supplier_management";
  const apiBase = isCust ? "/api/sales/customers" : "/api/purchase/suppliers";
  const entityKey = isCust ? "customers" : "suppliers";

  const qc = useQueryClient();
  const { companyId, hasPermission } = useAuth();
  const [showCreate, setShowCreate] = useState(false);
  const [msg, setMsg] = useState("");
  const [form, setForm] = useState({ name: "", code: "", email: "", phone: "", gstin: "", state: "", address: "", credit_limit: "0", payment_terms_days: "30" });

  const canCreate = hasPermission(modCode, "create");
  const canImport = hasPermission(modCode, "import");
  const canExport = hasPermission(modCode, "export");

  const { data: rows = [] } = useQuery({
    queryKey: [entityKey, companyId],
    queryFn: () => apiFetch<any[]>(`${apiBase}?company_id=${companyId}`),
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg("");
    try {
      await apiFetch(apiBase, {
        method: "POST",
        body: JSON.stringify({
          company_id: companyId,
          name: form.name,
          code: form.code || null,
          email: form.email || null,
          phone: form.phone || null,
          gstin: form.gstin || null,
          state: form.state || null,
          ...(isCust
            ? { billing_address: form.address || null, credit_limit: Number(form.credit_limit || 0) }
            : { address: form.address || null, payment_terms_days: Number(form.payment_terms_days || 30) }),
        }),
      });
      setShowCreate(false);
      setForm({ name: "", code: "", email: "", phone: "", gstin: "", state: "", address: "", credit_limit: "0", payment_terms_days: "30" });
      qc.invalidateQueries({ queryKey: [entityKey] });
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  const handleImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(`/api/data/import/${entityKey}?company_id=${companyId}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${getAccessToken()}` },
      body: fd,
    });
    const d = await res.json();
    setMsg(`Imported ${d.created} ${entityKey}`);
    qc.invalidateQueries({ queryKey: [entityKey] });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{isCust ? "Customer Management" : "Supplier Management"}</h1>
          <p className="text-sm text-slate-500">Auto-linked to {isCust ? "Sundry Debtors" : "Sundry Creditors"} accounting ledgers</p>
        </div>
        <div className="flex gap-2">
          {canImport && (
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border bg-white px-3 py-2 text-xs font-medium hover:bg-slate-50">
              <Upload className="h-3.5 w-3.5" /> Import
              <input type="file" accept=".csv,.xlsx" className="hidden" onChange={handleImport} />
            </label>
          )}
          {canExport && (
            <Button size="sm" variant="outline" onClick={() => downloadFile(`/api/data/export/${entityKey}?fmt=xlsx&company_id=${companyId}`, `${entityKey}.xlsx`)}>
              <Download className="h-3.5 w-3.5" /> Export
            </Button>
          )}
          {canCreate && (
            <Button onClick={() => setShowCreate(true)}><Plus className="h-4 w-4" /> Add {isCust ? "Customer" : "Supplier"}</Button>
          )}
        </div>
      </div>

      {msg && <div className="rounded border border-blue-200 bg-blue-50 p-3 text-xs text-blue-800">{msg}</div>}

      <Card>
        <CardContent className="p-0 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
              <tr>
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Phone / Email</th>
                <th className="px-4 py-3">GSTIN</th>
                <th className="px-4 py-3">State</th>
                <th className="px-4 py-3 text-right">{isCust ? "Credit Limit" : "Terms (Days)"}</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {rows.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-2.5 font-medium text-slate-900">{r.name}</td>
                  <td className="px-4 py-2.5 text-xs text-slate-600">{r.phone || "-"} • {r.email || "-"}</td>
                  <td className="px-4 py-2.5 font-mono text-xs">{r.gstin || "-"}</td>
                  <td className="px-4 py-2.5 text-xs">{r.state || "-"}</td>
                  <td className="px-4 py-2.5 text-right text-xs">
                    {isCust ? formatCurrency(r.credit_limit) : `${r.payment_terms_days} days`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title={`Add ${isCust ? "Customer" : "Supplier"}`}>
        <form onSubmit={handleCreate} className="space-y-3">
          <div className="space-y-1">
            <Label>Name</Label>
            <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1"><Label>Phone</Label><Input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></div>
            <div className="space-y-1"><Label>Email</Label><Input value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
            <div className="space-y-1"><Label>GSTIN</Label><Input value={form.gstin} onChange={(e) => setForm({ ...form, gstin: e.target.value })} /></div>
            <div className="space-y-1"><Label>State</Label><Input value={form.state} onChange={(e) => setForm({ ...form, state: e.target.value })} /></div>
          </div>
          <div className="space-y-1">
            <Label>Address</Label>
            <Input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} />
          </div>
          {isCust ? (
            <div className="space-y-1"><Label>Credit Limit</Label><Input type="number" value={form.credit_limit} onChange={(e) => setForm({ ...form, credit_limit: e.target.value })} /></div>
          ) : (
            <div className="space-y-1"><Label>Payment Terms (Days)</Label><Input type="number" value={form.payment_terms_days} onChange={(e) => setForm({ ...form, payment_terms_days: e.target.value })} /></div>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button type="submit">Save</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
