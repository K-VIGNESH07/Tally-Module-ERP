import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatCurrency } from "@/lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Label, Modal, Select } from "@/components/ui/primitives";
import { Landmark, Plus } from "lucide-react";

export function BankingPage({ initialTab = "accounts" }: { initialTab?: "accounts" | "recon" | "cheques" }) {
  const qc = useQueryClient();
  const { companyId, hasPermission } = useAuth();
  const [tab, setTab] = useState(initialTab);
  const [showAcct, setShowAcct] = useState(false);
  const [showChq, setShowChq] = useState(false);
  const [reconLedgerId, setReconLedgerId] = useState<string>("");

  const [acctForm, setAcctForm] = useState({ bank_name: "", account_number: "", ifsc_code: "", branch: "", opening_balance: "0" });
  const [chqForm, setChqForm] = useState({ bank_account_id: "", cheque_number: "", cheque_date: new Date().toISOString().slice(0, 10), payee_or_payer: "", amount: "0", direction: "issued" });

  const { data: accounts = [] } = useQuery({
    queryKey: ["bank_accounts", companyId],
    queryFn: () => apiFetch<any[]>(`/api/banking/accounts?company_id=${companyId}`),
    enabled: hasPermission("bank_accounts", "view"),
  });

  const activeReconLedger = reconLedgerId || (accounts[0]?.ledger_id ? String(accounts[0].ledger_id) : "");

  const { data: reconEntries = [] } = useQuery({
    queryKey: ["bank_recon", activeReconLedger],
    queryFn: () => apiFetch<any[]>(`/api/banking/reconciliation?ledger_id=${activeReconLedger}`),
    enabled: tab === "recon" && !!activeReconLedger && hasPermission("bank_reconciliation", "view"),
  });

  const { data: cheques = [] } = useQuery({
    queryKey: ["cheques", companyId],
    queryFn: () => apiFetch<any[]>(`/api/banking/cheques?company_id=${companyId}`),
    enabled: tab === "cheques" && hasPermission("cheque_management", "view"),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Banking & Reconciliation</h1>
          <p className="text-sm text-slate-500">Manage bank accounts, statement reconciliation, and cheque register</p>
        </div>
        <div className="flex gap-2">
          <Button size="sm" variant={tab === "accounts" ? "default" : "outline"} onClick={() => setTab("accounts")}>Accounts</Button>
          <Button size="sm" variant={tab === "recon" ? "default" : "outline"} onClick={() => setTab("recon")}>Reconciliation</Button>
          <Button size="sm" variant={tab === "cheques" ? "default" : "outline"} onClick={() => setTab("cheques")}>Cheques</Button>
        </div>
      </div>

      {tab === "accounts" && (
        <div className="space-y-4">
          {hasPermission("bank_accounts", "create") && (
            <div className="flex justify-end">
              <Button onClick={() => setShowAcct(true)}><Plus className="h-4 w-4" /> Add Bank Account</Button>
            </div>
          )}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {accounts.map((a) => (
              <Card key={a.id}>
                <CardHeader className="pb-2">
                  <CardTitle className="flex items-center gap-2"><Landmark className="h-4 w-4 text-blue-600" /> {a.bank_name}</CardTitle>
                  <div className="text-xs text-slate-500">A/c: {a.account_number} • IFSC: {a.ifsc_code || "-"}</div>
                </CardHeader>
                <CardContent>
                  <div className="text-xl font-bold font-mono">{formatCurrency(a.balance)} {a.balance_type}</div>
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      )}

      {tab === "recon" && (
        <div className="space-y-4">
          <Select className="max-w-xs" value={activeReconLedger} onChange={(e) => setReconLedgerId(e.target.value)}>
            {accounts.map((a) => <option key={a.id} value={a.ledger_id}>{a.bank_name} ({a.account_number})</option>)}
          </Select>
          <Card>
            <CardContent className="p-0">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
                  <tr>
                    <th className="px-4 py-2.5">Date</th>
                    <th className="px-4 py-2.5">Voucher #</th>
                    <th className="px-4 py-2.5">Dr / Cr</th>
                    <th className="px-4 py-2.5 text-right">Amount</th>
                    <th className="px-4 py-2.5">Reconciled</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {reconEntries.map((r) => (
                    <tr key={r.voucher_entry_id}>
                      <td className="px-4 py-2">{r.voucher_date}</td>
                      <td className="px-4 py-2 font-medium">{r.voucher_number}</td>
                      <td className="px-4 py-2">{r.entry_type}</td>
                      <td className="px-4 py-2 text-right font-mono">{formatCurrency(r.amount)}</td>
                      <td className="px-4 py-2">
                        <Button
                          size="sm"
                          variant={r.is_reconciled ? "secondary" : "outline"}
                          onClick={async () => {
                            await apiFetch("/api/banking/reconciliation", {
                              method: "POST",
                              body: JSON.stringify({
                                voucher_entry_id: r.voucher_entry_id,
                                reconciled_date: new Date().toISOString().slice(0, 10),
                                is_reconciled: !r.is_reconciled,
                              }),
                            });
                            qc.invalidateQueries({ queryKey: ["bank_recon"] });
                          }}
                        >
                          {r.is_reconciled ? `Cleared (${r.reconciled_date})` : "Mark Reconciled"}
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </div>
      )}

      {tab === "cheques" && (
        <div className="space-y-4">
          {hasPermission("cheque_management", "create") && (
            <div className="flex justify-end">
              <Button onClick={() => setShowChq(true)}><Plus className="h-4 w-4" /> Record Cheque</Button>
            </div>
          )}
          <Card>
            <CardContent className="p-0">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
                  <tr>
                    <th className="px-4 py-2.5">Cheque #</th>
                    <th className="px-4 py-2.5">Date</th>
                    <th className="px-4 py-2.5">Party</th>
                    <th className="px-4 py-2.5">Direction</th>
                    <th className="px-4 py-2.5 text-right">Amount</th>
                    <th className="px-4 py-2.5">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {cheques.map((c) => (
                    <tr key={c.id}>
                      <td className="px-4 py-2 font-mono">{c.cheque_number}</td>
                      <td className="px-4 py-2">{c.cheque_date}</td>
                      <td className="px-4 py-2">{c.payee_or_payer}</td>
                      <td className="px-4 py-2 capitalize">{c.direction}</td>
                      <td className="px-4 py-2 text-right font-mono">{formatCurrency(c.amount)}</td>
                      <td className="px-4 py-2">
                        <Select
                          className="w-32 h-7 text-xs"
                          value={c.status}
                          onChange={async (e) => {
                            await apiFetch(`/api/banking/cheques/${c.id}/status`, {
                              method: "PUT",
                              body: JSON.stringify({ status: e.target.value }),
                            });
                            qc.invalidateQueries({ queryKey: ["cheques"] });
                          }}
                        >
                          <option value="pending">pending</option>
                          <option value="cleared">cleared</option>
                          <option value="bounced">bounced</option>
                          <option value="cancelled">cancelled</option>
                        </Select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </div>
      )}

      <Modal open={showAcct} onClose={() => setShowAcct(false)} title="Add Bank Account">
        <form
          className="space-y-3"
          onSubmit={async (e) => {
            e.preventDefault();
            await apiFetch("/api/banking/accounts", {
              method: "POST",
              body: JSON.stringify({ ...acctForm, company_id: companyId, opening_balance: Number(acctForm.opening_balance || 0) }),
            });
            setShowAcct(false);
            qc.invalidateQueries({ queryKey: ["bank_accounts"] });
          }}
        >
          <div className="space-y-1"><Label>Bank Name</Label><Input value={acctForm.bank_name} onChange={(e) => setAcctForm({ ...acctForm, bank_name: e.target.value })} required /></div>
          <div className="space-y-1"><Label>Account Number</Label><Input value={acctForm.account_number} onChange={(e) => setAcctForm({ ...acctForm, account_number: e.target.value })} required /></div>
          <div className="grid grid-cols-2 gap-2">
            <div className="space-y-1"><Label>IFSC</Label><Input value={acctForm.ifsc_code} onChange={(e) => setAcctForm({ ...acctForm, ifsc_code: e.target.value })} /></div>
            <div className="space-y-1"><Label>Opening Balance</Label><Input type="number" value={acctForm.opening_balance} onChange={(e) => setAcctForm({ ...acctForm, opening_balance: e.target.value })} /></div>
          </div>
          <div className="flex justify-end gap-2 pt-2"><Button type="submit">Create</Button></div>
        </form>
      </Modal>

      <Modal open={showChq} onClose={() => setShowChq(false)} title="Record Cheque">
        <form
          className="space-y-3"
          onSubmit={async (e) => {
            e.preventDefault();
            await apiFetch("/api/banking/cheques", {
              method: "POST",
              body: JSON.stringify({ ...chqForm, company_id: companyId, bank_account_id: Number(chqForm.bank_account_id), amount: Number(chqForm.amount) }),
            });
            setShowChq(false);
            qc.invalidateQueries({ queryKey: ["cheques"] });
          }}
        >
          <div className="space-y-1">
            <Label>Bank Account</Label>
            <Select value={chqForm.bank_account_id} onChange={(e) => setChqForm({ ...chqForm, bank_account_id: e.target.value })} required>
              <option value="">Select Bank...</option>
              {accounts.map((a) => <option key={a.id} value={a.id}>{a.bank_name}</option>)}
            </Select>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div className="space-y-1"><Label>Cheque #</Label><Input value={chqForm.cheque_number} onChange={(e) => setChqForm({ ...chqForm, cheque_number: e.target.value })} required /></div>
            <div className="space-y-1"><Label>Date</Label><Input type="date" value={chqForm.cheque_date} onChange={(e) => setChqForm({ ...chqForm, cheque_date: e.target.value })} required /></div>
          </div>
          <div className="space-y-1"><Label>Payee / Payer</Label><Input value={chqForm.payee_or_payer} onChange={(e) => setChqForm({ ...chqForm, payee_or_payer: e.target.value })} required /></div>
          <div className="grid grid-cols-2 gap-2">
            <div className="space-y-1"><Label>Amount</Label><Input type="number" value={chqForm.amount} onChange={(e) => setChqForm({ ...chqForm, amount: e.target.value })} required /></div>
            <div className="space-y-1">
              <Label>Direction</Label>
              <Select value={chqForm.direction} onChange={(e) => setChqForm({ ...chqForm, direction: e.target.value })}>
                <option value="issued">Issued</option>
                <option value="received">Received</option>
              </Select>
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2"><Button type="submit">Save Cheque</Button></div>
        </form>
      </Modal>
    </div>
  );
}
