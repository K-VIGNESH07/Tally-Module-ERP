import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, downloadFile, getAccessToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatCurrency } from "@/lib/utils";
import { Badge, Button, Card, CardContent, Input, Label, Modal, Select } from "@/components/ui/primitives";
import { Download, Plus, Upload } from "lucide-react";

export function LedgersPage() {
  const qc = useQueryClient();
  const { companyId, financialYearId, hasPermission } = useAuth();
  const [showCreate, setShowCreate] = useState(false);
  const [editItem, setEditItem] = useState<any>(null);
  const [form, setForm] = useState({ name: "", code: "", group_id: "", opening_balance: "0", opening_balance_type: "Dr", gstin: "", state: "" });
  const [msg, setMsg] = useState("");

  const canCreate = hasPermission("ledger_management", "create");
  const canEdit = hasPermission("ledger_management", "edit");
  const canDelete = hasPermission("ledger_management", "delete");
  const canImport = hasPermission("ledger_management", "import");
  const canExport = hasPermission("ledger_management", "export");

  const { data: ledgers = [] } = useQuery({
    queryKey: ["ledgers", companyId, financialYearId],
    queryFn: () => apiFetch<any[]>(`/api/accounting/ledgers?company_id=${companyId}&financial_year_id=${financialYearId}`),
  });

  const { data: groups = [] } = useQuery({
    queryKey: ["ledger_groups", companyId],
    queryFn: () => apiFetch<any[]>(`/api/accounting/groups?company_id=${companyId}`),
    enabled: canCreate || canEdit,
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg("");
    try {
      await apiFetch("/api/accounting/ledgers", {
        method: "POST",
        body: JSON.stringify({ ...form, company_id: companyId, group_id: Number(form.group_id), opening_balance: Number(form.opening_balance || 0) }),
      });
      setShowCreate(false);
      setForm({ name: "", code: "", group_id: "", opening_balance: "0", opening_balance_type: "Dr", gstin: "", state: "" });
      qc.invalidateQueries({ queryKey: ["ledgers"] });
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  const handleImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(`/api/data/import/ledgers?company_id=${companyId}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${getAccessToken()}` },
      body: fd,
    });
    const data = await res.json();
    setMsg(`Imported ${data.created} ledgers (Skipped duplicates: ${data.skipped_duplicates?.length || 0})`);
    qc.invalidateQueries({ queryKey: ["ledgers"] });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Ledger Management</h1>
          <p className="text-sm text-slate-500">Chart of accounts with opening and live closing balances</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {canImport && (
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50">
              <Upload className="h-3.5 w-3.5" /> Import CSV/XLSX
              <input type="file" accept=".csv,.xlsx" className="hidden" onChange={handleImport} />
            </label>
          )}
          {canExport && (
            <>
              <Button size="sm" variant="outline" onClick={() => downloadFile(`/api/data/export/ledgers?fmt=xlsx&company_id=${companyId}`, "ledgers.xlsx")}>
                <Download className="h-3.5 w-3.5" /> Export Excel
              </Button>
              <Button size="sm" variant="outline" onClick={() => downloadFile(`/api/data/export/ledgers?fmt=xml&company_id=${companyId}`, "ledgers_tally.xml")}>
                Tally XML
              </Button>
            </>
          )}
          {canCreate && (
            <Button onClick={() => setShowCreate(true)}>
              <Plus className="h-4 w-4" /> Create Ledger
            </Button>
          )}
        </div>
      </div>

      {msg && <div className="rounded border border-blue-200 bg-blue-50 p-3 text-xs text-blue-800">{msg}</div>}

      <Card>
        <CardContent className="p-0 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
              <tr>
                <th className="px-4 py-3">Ledger Name</th>
                <th className="px-4 py-3">Group</th>
                <th className="px-4 py-3">Nature</th>
                <th className="px-4 py-3 text-right">Opening Balance</th>
                <th className="px-4 py-3 text-right">Closing Balance</th>
                {(canEdit || canDelete) && <th className="px-4 py-3 text-right">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y">
              {ledgers.map((l) => (
                <tr key={l.id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5 font-medium text-slate-900">
                    {l.name}
                    {l.code && <span className="ml-2 text-xs text-slate-400">({l.code})</span>}
                  </td>
                  <td className="px-4 py-2.5 text-slate-600">{l.group_name}</td>
                  <td className="px-4 py-2.5"><Badge variant="outline">{l.nature}</Badge></td>
                  <td className="px-4 py-2.5 text-right font-mono text-xs">
                    {l.opening_balance !== null ? `${formatCurrency(l.opening_balance)} ${l.opening_balance_type}` : "Restricted"}
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono font-semibold">
                    {formatCurrency(l.closing_balance)} {l.closing_balance_type}
                  </td>
                  {(canEdit || canDelete) && (
                    <td className="px-4 py-2.5 text-right space-x-1">
                      {canEdit && (
                        <Button size="sm" variant="outline" onClick={() => setEditItem({ ...l })}>Edit</Button>
                      )}
                      {canDelete && (
                        <Button
                          size="sm"
                          variant="destructive"
                          onClick={async () => {
                            await apiFetch(`/api/accounting/ledgers/${l.id}`, { method: "DELETE" });
                            qc.invalidateQueries({ queryKey: ["ledgers"] });
                          }}
                        >
                          Archive
                        </Button>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Ledger">
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="space-y-1">
            <Label>Ledger Name</Label>
            <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label>Accounting Group</Label>
              <Select value={form.group_id} onChange={(e) => setForm({ ...form, group_id: e.target.value })} required>
                <option value="">Select Group...</option>
                {groups.map((g) => <option key={g.id} value={g.id}>{g.name} ({g.nature})</option>)}
              </Select>
            </div>
            <div className="space-y-1">
              <Label>Code</Label>
              <Input value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} />
            </div>
            <div className="space-y-1">
              <Label>Opening Balance</Label>
              <Input type="number" step="0.01" value={form.opening_balance} onChange={(e) => setForm({ ...form, opening_balance: e.target.value })} />
            </div>
            <div className="space-y-1">
              <Label>Dr / Cr</Label>
              <Select value={form.opening_balance_type} onChange={(e) => setForm({ ...form, opening_balance_type: e.target.value })}>
                <option value="Dr">Debit (Dr)</option>
                <option value="Cr">Credit (Cr)</option>
              </Select>
            </div>
            <div className="space-y-1">
              <Label>GSTIN (Optional)</Label>
              <Input value={form.gstin} onChange={(e) => setForm({ ...form, gstin: e.target.value })} />
            </div>
            <div className="space-y-1">
              <Label>State</Label>
              <Input value={form.state} onChange={(e) => setForm({ ...form, state: e.target.value })} />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button type="submit">Create Ledger</Button>
          </div>
        </form>
      </Modal>

      <Modal open={!!editItem} onClose={() => setEditItem(null)} title="Edit Ledger">
        {editItem && (
          <form
            className="space-y-4"
            onSubmit={async (e) => {
              e.preventDefault();
              await apiFetch(`/api/accounting/ledgers/${editItem.id}`, {
                method: "PUT",
                body: JSON.stringify({
                  name: editItem.name,
                  gstin: editItem.gstin,
                  state: editItem.state,
                }),
              });
              setEditItem(null);
              qc.invalidateQueries({ queryKey: ["ledgers"] });
            }}
          >
            <div className="space-y-1">
              <Label>Ledger Name</Label>
              <Input value={editItem.name} onChange={(e) => setEditItem({ ...editItem, name: e.target.value })} required />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label>GSTIN</Label>
                <Input value={editItem.gstin || ""} onChange={(e) => setEditItem({ ...editItem, gstin: e.target.value })} />
              </div>
              <div className="space-y-1">
                <Label>State</Label>
                <Input value={editItem.state || ""} onChange={(e) => setEditItem({ ...editItem, state: e.target.value })} />
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setEditItem(null)}>Cancel</Button>
              <Button type="submit">Save Changes</Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
