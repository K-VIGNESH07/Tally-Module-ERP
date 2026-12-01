import React, { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatCurrency } from "@/lib/utils";
import { Badge, Button, Card, CardContent, Input, Label, Modal, Select } from "@/components/ui/primitives";
import { Check, Plus, Printer, RotateCcw, Trash2, X } from "lucide-react";

const TYPE_TO_MODULE: Record<string, string> = {
  payment: "payment_vouchers",
  receipt: "receipt_vouchers",
  contra: "contra_vouchers",
  journal: "journal_entries",
  debit_note: "journal_entries",
  credit_note: "journal_entries",
};

export function VouchersPage() {
  const [params] = useSearchParams();
  const initialType = params.get("type") || "journal";
  const modCode = TYPE_TO_MODULE[initialType] || "journal_entries";

  const qc = useQueryClient();
  const { companyId, financialYearId, hasPermission } = useAuth();
  const [vtypeFilter, setVtypeFilter] = useState(initialType);
  const [showCreate, setShowCreate] = useState(false);
  const [error, setError] = useState("");

  const activeMod = TYPE_TO_MODULE[vtypeFilter] || "journal_entries";
  const canCreate = hasPermission(activeMod, "create");
  const canApprove = hasPermission(activeMod, "approve");
  const canReject = hasPermission(activeMod, "reject");
  const canCancel = hasPermission(activeMod, "cancel");

  const [form, setForm] = useState({
    voucher_type_code: initialType,
    voucher_date: new Date().toISOString().slice(0, 10),
    reference_number: "",
    narration: "",
    mode: "post" as "draft" | "submit" | "post",
    entries: [
      { ledger_id: "", entry_type: "Dr", amount: "" },
      { ledger_id: "", entry_type: "Cr", amount: "" },
    ],
  });

  const { data: vouchers = [] } = useQuery({
    queryKey: ["vouchers", companyId, financialYearId, vtypeFilter],
    queryFn: () =>
      apiFetch<any[]>(
        `/api/accounting/vouchers?company_id=${companyId}&financial_year_id=${financialYearId}&voucher_type_code=${vtypeFilter}`
      ),
  });

  const { data: ledgers = [] } = useQuery({
    queryKey: ["ledgers_list", companyId],
    queryFn: () => apiFetch<any[]>(`/api/accounting/ledgers?company_id=${companyId}`),
    enabled: showCreate,
  });

  const totalDr = form.entries
    .filter((e) => e.entry_type === "Dr")
    .reduce((acc, e) => acc + Number(e.amount || 0), 0);
  const totalCr = form.entries
    .filter((e) => e.entry_type === "Cr")
    .reduce((acc, e) => acc + Number(e.amount || 0), 0);
  const isBalanced = totalDr > 0 && Math.abs(totalDr - totalCr) < 0.001;

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/accounting/vouchers", {
        method: "POST",
        body: JSON.stringify({
          company_id: companyId,
          financial_year_id: financialYearId,
          voucher_type_code: form.voucher_type_code,
          voucher_date: form.voucher_date,
          reference_number: form.reference_number || null,
          narration: form.narration || null,
          submit_for_approval: form.mode === "submit",
          post_immediately: form.mode === "post",
          entries: form.entries.map((en) => ({
            ledger_id: Number(en.ledger_id),
            entry_type: en.entry_type,
            amount: Number(en.amount),
          })),
        }),
      });
      setShowCreate(false);
      qc.invalidateQueries({ queryKey: ["vouchers"] });
      qc.invalidateQueries({ queryKey: ["dashboard_kpis"] });
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Double-Entry Vouchers</h1>
          <p className="text-sm text-slate-500">Create, approve, post, and reverse accounting vouchers</p>
        </div>
        <div className="flex items-center gap-2">
          <Select className="w-44" value={vtypeFilter} onChange={(e) => setVtypeFilter(e.target.value)}>
            <option value="journal">Journal Voucher</option>
            <option value="payment">Payment Voucher</option>
            <option value="receipt">Receipt Voucher</option>
            <option value="contra">Contra Voucher</option>
            <option value="debit_note">Debit Note</option>
            <option value="credit_note">Credit Note</option>
          </Select>
          {canCreate && (
            <Button
              onClick={() => {
                setForm({ ...form, voucher_type_code: vtypeFilter });
                setShowCreate(true);
              }}
            >
              <Plus className="h-4 w-4" /> New Voucher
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
                <th className="px-4 py-3">Voucher #</th>
                <th className="px-4 py-3">Entries (Dr / Cr)</th>
                <th className="px-4 py-3 text-right">Amount</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {vouchers.map((v) => (
                <tr key={v.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 whitespace-nowrap text-slate-600">{v.voucher_date}</td>
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900">{v.voucher_number}</div>
                    <div className="text-xs text-slate-500">{v.narration || v.reference_number || "-"}</div>
                  </td>
                  <td className="px-4 py-3 text-xs space-y-0.5">
                    {v.entries.map((e: any) => (
                      <div key={e.id} className="flex justify-between gap-4 max-w-xs">
                        <span>{e.entry_type}: {e.ledger_name}</span>
                        <span className="font-mono">{formatCurrency(e.amount)}</span>
                      </div>
                    ))}
                  </td>
                  <td className="px-4 py-3 text-right font-mono font-semibold">{formatCurrency(v.total_amount)}</td>
                  <td className="px-4 py-3">
                    <Badge
                      variant={
                        v.status === "posted"
                          ? "success"
                          : v.status === "pending_approval"
                          ? "warning"
                          : v.status === "cancelled" || v.status === "rejected"
                          ? "destructive"
                          : "outline"
                      }
                    >
                      {v.status}
                    </Badge>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex gap-1">
                      {(v.status === "draft" || v.status === "pending_approval") && canApprove && (
                        <Button
                          size="sm"
                          onClick={async () => {
                            await apiFetch(`/api/accounting/vouchers/${v.id}/approve`, { method: "POST" });
                            qc.invalidateQueries({ queryKey: ["vouchers"] });
                          }}
                        >
                          <Check className="h-3.5 w-3.5" /> Approve & Post
                        </Button>
                      )}
                      {v.status === "pending_approval" && canReject && (
                        <Button
                          size="sm"
                          variant="destructive"
                          onClick={async () => {
                            await apiFetch(`/api/accounting/vouchers/${v.id}/reject`, { method: "POST" });
                            qc.invalidateQueries({ queryKey: ["vouchers"] });
                          }}
                        >
                          <X className="h-3.5 w-3.5" />
                        </Button>
                      )}
                      {v.status === "posted" && canCancel && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={async () => {
                            await apiFetch(`/api/accounting/vouchers/${v.id}/cancel`, { method: "POST" });
                            qc.invalidateQueries({ queryKey: ["vouchers"] });
                          }}
                        >
                          <RotateCcw className="h-3.5 w-3.5" /> Reverse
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

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Double-Entry Voucher" wide>
        <form onSubmit={handleCreate} className="space-y-4">
          {error && <div className="rounded bg-red-50 border border-red-200 p-2.5 text-xs text-red-700">{error}</div>}
          <div className="grid grid-cols-3 gap-3">
            <div className="space-y-1">
              <Label>Voucher Type</Label>
              <Select
                value={form.voucher_type_code}
                onChange={(e) => setForm({ ...form, voucher_type_code: e.target.value })}
              >
                <option value="journal">Journal</option>
                <option value="payment">Payment</option>
                <option value="receipt">Receipt</option>
                <option value="contra">Contra</option>
                <option value="debit_note">Debit Note</option>
                <option value="credit_note">Credit Note</option>
              </Select>
            </div>
            <div className="space-y-1">
              <Label>Voucher Date</Label>
              <Input type="date" value={form.voucher_date} onChange={(e) => setForm({ ...form, voucher_date: e.target.value })} required />
            </div>
            <div className="space-y-1">
              <Label>Reference #</Label>
              <Input value={form.reference_number} onChange={(e) => setForm({ ...form, reference_number: e.target.value })} />
            </div>
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <Label>Ledger Entries (Total Dr must equal Total Cr)</Label>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() =>
                  setForm({ ...form, entries: [...form.entries, { ledger_id: "", entry_type: "Dr", amount: "" }] })
                }
              >
                + Add Line
              </Button>
            </div>
            {form.entries.map((en, idx) => (
              <div key={idx} className="grid grid-cols-12 gap-2 items-center">
                <div className="col-span-2">
                  <Select
                    value={en.entry_type}
                    onChange={(e) => {
                      const next = [...form.entries];
                      next[idx].entry_type = e.target.value;
                      setForm({ ...form, entries: next });
                    }}
                  >
                    <option value="Dr">Dr</option>
                    <option value="Cr">Cr</option>
                  </Select>
                </div>
                <div className="col-span-6">
                  <Select
                    value={en.ledger_id}
                    onChange={(e) => {
                      const next = [...form.entries];
                      next[idx].ledger_id = e.target.value;
                      setForm({ ...form, entries: next });
                    }}
                    required
                  >
                    <option value="">Select Ledger...</option>
                    {ledgers.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
                  </Select>
                </div>
                <div className="col-span-3">
                  <Input
                    type="number"
                    step="0.01"
                    placeholder="Amount"
                    value={en.amount}
                    onChange={(e) => {
                      const next = [...form.entries];
                      next[idx].amount = e.target.value;
                      setForm({ ...form, entries: next });
                    }}
                    required
                  />
                </div>
                <div className="col-span-1 text-right">
                  {form.entries.length > 2 && (
                    <button
                      type="button"
                      onClick={() => setForm({ ...form, entries: form.entries.filter((_, i) => i !== idx) })}
                      className="text-red-500"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  )}
                </div>
              </div>
            ))}
            <div className={`flex justify-between rounded p-2 text-xs font-semibold ${isBalanced ? "bg-emerald-50 text-emerald-800" : "bg-amber-50 text-amber-800"}`}>
              <span>Total Debit: {formatCurrency(totalDr)}</span>
              <span>Total Credit: {formatCurrency(totalCr)}</span>
              <span>{isBalanced ? "Balanced ✓" : "Unbalanced"}</span>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label>Narration</Label>
              <Input value={form.narration} onChange={(e) => setForm({ ...form, narration: e.target.value })} />
            </div>
            <div className="space-y-1">
              <Label>Action</Label>
              <Select value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value as any })}>
                {canApprove && <option value="post">Post Immediately</option>}
                <option value="submit">Submit for Approval</option>
                <option value="draft">Save as Draft</option>
              </Select>
            </div>
          </div>

          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button type="submit" disabled={!isBalanced}>Save Voucher</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
