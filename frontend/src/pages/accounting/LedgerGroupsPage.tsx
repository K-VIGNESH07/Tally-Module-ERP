import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, CardContent, Input, Label, Modal, Select } from "@/components/ui/primitives";
import { Plus } from "lucide-react";

export function LedgerGroupsPage() {
  const qc = useQueryClient();
  const { companyId, hasPermission } = useAuth();
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ name: "", code: "", nature: "expenses", affects_gross_profit: false });

  const canCreate = hasPermission("group_management", "create");
  const { data: groups = [] } = useQuery({
    queryKey: ["ledger_groups", companyId],
    queryFn: () => apiFetch<any[]>(`/api/accounting/groups?company_id=${companyId}`),
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/accounting/groups", {
      method: "POST",
      body: JSON.stringify({ ...form, company_id: companyId }),
    });
    setShowCreate(false);
    setForm({ name: "", code: "", nature: "expenses", affects_gross_profit: false });
    qc.invalidateQueries({ queryKey: ["ledger_groups"] });
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Accounting Groups</h1>
          <p className="text-sm text-slate-500">Standard and custom Tally-style ledger classification groups</p>
        </div>
        {canCreate && (
          <Button onClick={() => setShowCreate(true)}><Plus className="h-4 w-4" /> Add Group</Button>
        )}
      </div>

      <Card>
        <CardContent className="p-0 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
              <tr>
                <th className="px-4 py-3">Group Name</th>
                <th className="px-4 py-3">Code</th>
                <th className="px-4 py-3">Nature</th>
                <th className="px-4 py-3">Gross Profit</th>
                <th className="px-4 py-3">Type</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {groups.map((g) => (
                <tr key={g.id}>
                  <td className="px-4 py-2.5 font-medium">{g.name}</td>
                  <td className="px-4 py-2.5 font-mono text-xs text-slate-500">{g.code}</td>
                  <td className="px-4 py-2.5"><Badge variant="outline">{g.nature}</Badge></td>
                  <td className="px-4 py-2.5 text-xs">{g.affects_gross_profit ? "Yes" : "No"}</td>
                  <td className="px-4 py-2.5"><Badge>{g.is_system ? "Standard" : "Custom"}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Ledger Group">
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="space-y-1">
            <Label>Group Name</Label>
            <Input
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value, code: e.target.value.toUpperCase().replace(/[^A-Z0-9]+/g, "_") })}
              required
            />
          </div>
          <div className="space-y-1">
            <Label>Code</Label>
            <Input value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} required />
          </div>
          <div className="space-y-1">
            <Label>Nature</Label>
            <Select value={form.nature} onChange={(e) => setForm({ ...form, nature: e.target.value })}>
              <option value="assets">Assets</option>
              <option value="liabilities">Liabilities</option>
              <option value="equity">Equity / Capital</option>
              <option value="income">Income</option>
              <option value="expenses">Expenses</option>
            </Select>
          </div>
          <label className="flex items-center gap-2 text-xs">
            <input type="checkbox" checked={form.affects_gross_profit} onChange={(e) => setForm({ ...form, affects_gross_profit: e.target.checked })} />
            Affects Gross Profit (Trading Account)
          </label>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button type="submit">Create Group</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
