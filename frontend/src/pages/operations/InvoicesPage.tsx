import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatCurrency } from "@/lib/utils";
import { Badge, Button, Card, CardContent, Input, Label, Modal, Select } from "@/components/ui/primitives";
import { Check, CreditCard, Plus, Printer, Trash2, X } from "lucide-react";

export function InvoicesPage({
  side,
  isReturn = false,
}: {
  side: "sales" | "purchase";
  isReturn?: boolean;
}) {
  const isSales = side === "sales";
  const modCode = isSales
    ? isReturn
      ? "sales_returns"
      : "sales_invoice"
    : isReturn
    ? "purchase_returns"
    : "purchase_invoice";
  const baseApi = isSales ? "/api/sales" : "/api/purchase";

  const qc = useQueryClient();
  const { companyId, financialYearId, hasPermission } = useAuth();
  const [showCreate, setShowCreate] = useState(false);
  const [payInv, setPayInv] = useState<any>(null);
  const [payAmt, setPayAmt] = useState("");
  const [payLedger, setPayLedger] = useState("");
  const [error, setError] = useState("");

  const canCreate = hasPermission(modCode, "create");
  const canApprove = hasPermission(modCode, "approve");
  const canReject = hasPermission(modCode, "reject");
  const canCancel = hasPermission(modCode, "cancel");
  const canRecordPay = hasPermission(isSales ? "receipt_vouchers" : "payment_vouchers", "create");

  const [form, setForm] = useState({
    party_id: "",
    invoice_date: new Date().toISOString().slice(0, 10),
    due_date: "",
    godown_id: "",
    notes: "",
    mode: "submit" as "draft" | "submit" | "post",
    items: [{ stock_item_id: "", description: "", quantity: "1", rate: "0", discount_percent: "0", gst_rate: "18" }],
  });

  const { data: invoices = [] } = useQuery({
    queryKey: ["invoices", side, isReturn, companyId],
    queryFn: () => apiFetch<any[]>(`${baseApi}/invoices?company_id=${companyId}&is_return=${isReturn}`),
  });

  const { data: parties = [] } = useQuery({
    queryKey: [isSales ? "customers" : "suppliers", companyId],
    queryFn: () => apiFetch<any[]>(`${baseApi}/${isSales ? "customers" : "suppliers"}?company_id=${companyId}`),
    enabled: showCreate,
  });

  const { data: stockItems = [] } = useQuery({
    queryKey: ["stock_items_select", companyId],
    queryFn: () => apiFetch<any[]>(`/api/inventory/items?company_id=${companyId}`).catch(() => []),
    enabled: showCreate,
  });

  const { data: godowns = [] } = useQuery({
    queryKey: ["godowns_select", companyId],
    queryFn: () => apiFetch<any[]>(`/api/inventory/godowns?company_id=${companyId}`).catch(() => []),
    enabled: showCreate,
  });

  const { data: cashBankLedgers = [] } = useQuery({
    queryKey: ["cash_bank_ledgers", companyId],
    queryFn: async () => {
      const all = await apiFetch<any[]>(`/api/accounting/ledgers?company_id=${companyId}`);
      return all.filter((l) => l.is_bank_account || l.is_cash_account);
    },
    enabled: !!payInv,
  });

  const calcTotals = () => {
    let sub = 0;
    let disc = 0;
    let tax = 0;
    form.items.forEach((it) => {
      const g = Number(it.quantity || 0) * Number(it.rate || 0);
      const d = g * (Number(it.discount_percent || 0) / 100);
      const t = (g - d) * (Number(it.gst_rate || 0) / 100);
      sub += g;
      disc += d;
      tax += t;
    });
    return { sub, disc, tax, total: sub - disc + tax };
  };
  const totals = calcTotals();

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiFetch(`${baseApi}/invoices`, {
        method: "POST",
        body: JSON.stringify({
          company_id: companyId,
          financial_year_id: financialYearId,
          invoice_date: form.invoice_date,
          due_date: form.due_date || null,
          [isSales ? "customer_id" : "supplier_id"]: Number(form.party_id),
          is_return: isReturn,
          godown_id: form.godown_id ? Number(form.godown_id) : null,
          notes: form.notes || null,
          submit_for_approval: form.mode === "submit",
          post_immediately: form.mode === "post",
          items: form.items.map((it) => ({
            stock_item_id: it.stock_item_id ? Number(it.stock_item_id) : null,
            description: it.description,
            quantity: Number(it.quantity),
            rate: Number(it.rate),
            discount_percent: Number(it.discount_percent || 0),
            gst_rate: Number(it.gst_rate || 0),
          })),
        }),
      });
      setShowCreate(false);
      qc.invalidateQueries({ queryKey: ["invoices", side, isReturn] });
    } catch (err: any) {
      setError(err.message);
    }
  };

  const title = isSales
    ? isReturn
      ? "Sales Returns (Credit Notes)"
      : "Sales Invoices"
    : isReturn
    ? "Purchase Returns (Debit Notes)"
    : "Purchase Invoices";

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{title}</h1>
          <p className="text-sm text-slate-500">GST invoicing with automated double-entry posting and stock updates</p>
        </div>
        {canCreate && (
          <Button onClick={() => setShowCreate(true)}><Plus className="h-4 w-4" /> New {isReturn ? "Return" : "Invoice"}</Button>
        )}
      </div>

      <Card>
        <CardContent className="p-0 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
              <tr>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Invoice #</th>
                <th className="px-4 py-3">{isSales ? "Customer" : "Supplier"}</th>
                <th className="px-4 py-3 text-right">Total</th>
                <th className="px-4 py-3 text-right">Outstanding</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {invoices.map((inv) => (
                <tr key={inv.id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5 text-slate-600">{inv.invoice_date}</td>
                  <td className="px-4 py-2.5 font-semibold">{inv.invoice_number}</td>
                  <td className="px-4 py-2.5">{isSales ? inv.customer_name : inv.supplier_name}</td>
                  <td className="px-4 py-2.5 text-right font-mono">{formatCurrency(inv.total_amount)}</td>
                  <td className="px-4 py-2.5 text-right font-mono text-xs">{formatCurrency(inv.outstanding_amount)}</td>
                  <td className="px-4 py-2.5">
                    <Badge
                      variant={
                        inv.status === "posted"
                          ? "success"
                          : inv.status === "pending_approval"
                          ? "warning"
                          : inv.status === "rejected" || inv.status === "cancelled"
                          ? "destructive"
                          : "outline"
                      }
                    >
                      {inv.status}
                    </Badge>
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    <div className="inline-flex gap-1">
                      {(inv.status === "draft" || inv.status === "pending_approval") && canApprove && (
                        <Button
                          size="sm"
                          onClick={async () => {
                            await apiFetch(`${baseApi}/invoices/${inv.id}/approve`, { method: "POST" });
                            qc.invalidateQueries({ queryKey: ["invoices"] });
                          }}
                        >
                          <Check className="h-3.5 w-3.5" /> Approve
                        </Button>
                      )}
                      {inv.status === "pending_approval" && canReject && (
                        <Button
                          size="sm"
                          variant="destructive"
                          onClick={async () => {
                            await apiFetch(`${baseApi}/invoices/${inv.id}/reject`, { method: "POST" });
                            qc.invalidateQueries({ queryKey: ["invoices"] });
                          }}
                        >
                          <X className="h-3.5 w-3.5" />
                        </Button>
                      )}
                      {inv.status === "posted" && inv.outstanding_amount > 0 && canRecordPay && !isReturn && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            setPayInv(inv);
                            setPayAmt(String(inv.outstanding_amount));
                          }}
                        >
                          <CreditCard className="h-3.5 w-3.5" /> {isSales ? "Receive" : "Pay"}
                        </Button>
                      )}
                      {inv.status === "posted" && canCancel && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={async () => {
                            await apiFetch(`${baseApi}/invoices/${inv.id}/cancel`, { method: "POST" });
                            qc.invalidateQueries({ queryKey: ["invoices"] });
                          }}
                        >
                          Cancel
                        </Button>
                      )}
                      <Button size="sm" variant="ghost" onClick={() => window.print()}>
                        <Printer className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title={`Create ${title}`} wide>
        <form onSubmit={handleCreate} className="space-y-4">
          {error && <div className="rounded bg-red-50 p-2 text-xs text-red-700">{error}</div>}
          <div className="grid grid-cols-3 gap-3">
            <div className="space-y-1">
              <Label>{isSales ? "Customer" : "Supplier"}</Label>
              <Select value={form.party_id} onChange={(e) => setForm({ ...form, party_id: e.target.value })} required>
                <option value="">Select...</option>
                {parties.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </Select>
            </div>
            <div className="space-y-1">
              <Label>Invoice Date</Label>
              <Input type="date" value={form.invoice_date} onChange={(e) => setForm({ ...form, invoice_date: e.target.value })} required />
            </div>
            <div className="space-y-1">
              <Label>Godown (Optional for Stock)</Label>
              <Select value={form.godown_id} onChange={(e) => setForm({ ...form, godown_id: e.target.value })}>
                <option value="">None (Service / Non-stock)</option>
                {godowns.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
              </Select>
            </div>
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <Label>Line Items</Label>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() =>
                  setForm({
                    ...form,
                    items: [...form.items, { stock_item_id: "", description: "", quantity: "1", rate: "0", discount_percent: "0", gst_rate: "18" }],
                  })
                }
              >
                + Add Item
              </Button>
            </div>
            {form.items.map((it, idx) => (
              <div key={idx} className="grid grid-cols-12 gap-2 items-center">
                <div className="col-span-3">
                  <Select
                    value={it.stock_item_id}
                    onChange={(e) => {
                      const next = [...form.items];
                      next[idx].stock_item_id = e.target.value;
                      const found = stockItems.find((s) => String(s.id) === e.target.value);
                      if (found) {
                        next[idx].description = found.name;
                        next[idx].rate = String(isSales ? found.selling_price : found.standard_cost);
                        next[idx].gst_rate = String(found.gst_rate);
                      }
                      setForm({ ...form, items: next });
                    }}
                  >
                    <option value="">Custom / Item...</option>
                    {stockItems.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.sku})</option>)}
                  </Select>
                </div>
                <div className="col-span-3">
                  <Input
                    placeholder="Description"
                    value={it.description}
                    onChange={(e) => {
                      const next = [...form.items];
                      next[idx].description = e.target.value;
                      setForm({ ...form, items: next });
                    }}
                    required
                  />
                </div>
                <div className="col-span-2">
                  <Input
                    type="number"
                    step="0.01"
                    placeholder="Qty"
                    value={it.quantity}
                    onChange={(e) => {
                      const next = [...form.items];
                      next[idx].quantity = e.target.value;
                      setForm({ ...form, items: next });
                    }}
                    required
                  />
                </div>
                <div className="col-span-2">
                  <Input
                    type="number"
                    step="0.01"
                    placeholder="Rate"
                    value={it.rate}
                    onChange={(e) => {
                      const next = [...form.items];
                      next[idx].rate = e.target.value;
                      setForm({ ...form, items: next });
                    }}
                    required
                  />
                </div>
                <div className="col-span-1">
                  <Input
                    type="number"
                    placeholder="GST%"
                    value={it.gst_rate}
                    onChange={(e) => {
                      const next = [...form.items];
                      next[idx].gst_rate = e.target.value;
                      setForm({ ...form, items: next });
                    }}
                  />
                </div>
                <div className="col-span-1 text-right">
                  {form.items.length > 1 && (
                    <button
                      type="button"
                      onClick={() => setForm({ ...form, items: form.items.filter((_, i) => i !== idx) })}
                      className="text-red-500"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>

          <div className="flex flex-wrap justify-between rounded bg-slate-50 border p-3 text-xs">
            <span>Subtotal: <strong>{formatCurrency(totals.sub)}</strong></span>
            <span>Discount: <strong>{formatCurrency(totals.disc)}</strong></span>
            <span>GST Tax: <strong>{formatCurrency(totals.tax)}</strong></span>
            <span className="text-sm font-bold text-blue-700">Grand Total: {formatCurrency(totals.total)}</span>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label>Notes</Label>
              <Input value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
            </div>
            <div className="space-y-1">
              <Label>Submission Mode</Label>
              <Select value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value as any })}>
                <option value="submit">Submit for Approval</option>
                {canApprove && <option value="post">Post Immediately (if no workflow blocks)</option>}
                <option value="draft">Save as Draft</option>
              </Select>
            </div>
          </div>

          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button type="submit">Create Invoice</Button>
          </div>
        </form>
      </Modal>

      <Modal open={!!payInv} onClose={() => setPayInv(null)} title={`${isSales ? "Record Receipt" : "Record Payment"} — ${payInv?.invoice_number}`}>
        {payInv && (
          <form
            className="space-y-4"
            onSubmit={async (e) => {
              e.preventDefault();
              await apiFetch(`${baseApi}/invoices/${payInv.id}/${isSales ? "record-receipt" : "record-payment"}`, {
                method: "POST",
                body: JSON.stringify({
                  payment_date: new Date().toISOString().slice(0, 10),
                  amount: Number(payAmt),
                  bank_or_cash_ledger_id: Number(payLedger),
                }),
              });
              setPayInv(null);
              qc.invalidateQueries({ queryKey: ["invoices"] });
            }}
          >
            <div className="space-y-1">
              <Label>Cash / Bank Account</Label>
              <Select value={payLedger} onChange={(e) => setPayLedger(e.target.value)} required>
                <option value="">Select Cash/Bank...</option>
                {cashBankLedgers.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
              </Select>
            </div>
            <div className="space-y-1">
              <Label>Amount (Max: {formatCurrency(payInv.outstanding_amount)})</Label>
              <Input type="number" step="0.01" value={payAmt} onChange={(e) => setPayAmt(e.target.value)} required />
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setPayInv(null)}>Cancel</Button>
              <Button type="submit">Post {isSales ? "Receipt" : "Payment"}</Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
