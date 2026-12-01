import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { formatCurrency } from "@/lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Label, Modal, Select } from "@/components/ui/primitives";
import { GitBranch, Plus, Trash2 } from "lucide-react";

export function WorkflowConfigPage() {
  const qc = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    name: "",
    module_code: "purchase_invoice",
    document_type: "purchase_invoice",
    min_amount: "0",
    max_amount: "",
    allow_self_approval: false,
    steps: [{ step_order: 1, step_name: "Manager Review", required_role_id: "", can_post: true }],
  });

  const { data: workflows = [] } = useQuery({ queryKey: ["workflows"], queryFn: () => apiFetch<any[]>("/api/workflows") });
  const { data: roles = [] } = useQuery({ queryKey: ["admin_roles"], queryFn: () => apiFetch<any[]>("/api/admin/roles") });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/workflows", {
      method: "POST",
      body: JSON.stringify({
        name: form.name,
        module_code: form.module_code,
        document_type: form.document_type,
        min_amount: Number(form.min_amount || 0),
        max_amount: form.max_amount ? Number(form.max_amount) : null,
        levels_required: form.steps.length,
        allow_self_approval: form.allow_self_approval,
        steps: form.steps.map((s, idx) => ({
          step_order: idx + 1,
          step_name: s.step_name,
          required_role_id: s.required_role_id ? Number(s.required_role_id) : null,
          can_post: s.can_post,
        })),
      }),
    });
    setShowCreate(false);
    qc.invalidateQueries({ queryKey: ["workflows"] });
  };

  const toggleActive = async (wf: any) => {
    await apiFetch(`/api/workflows/${wf.id}`, {
      method: "PUT",
      body: JSON.stringify({ is_active: !wf.is_active }),
    });
    qc.invalidateQueries({ queryKey: ["workflows"] });
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Approval Workflow Configuration</h1>
          <p className="text-sm text-slate-500">Define maker-checker thresholds, multi-level approvals, and self-approval policies</p>
        </div>
        <Button onClick={() => setShowCreate(true)}>
          <Plus className="h-4 w-4" />
          New Workflow Rule
        </Button>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {workflows.map((wf) => (
          <Card key={wf.id}>
            <CardHeader className="flex flex-row items-start justify-between">
              <div>
                <CardTitle className="flex items-center gap-2">
                  <GitBranch className="h-4 w-4 text-blue-600" />
                  {wf.name}
                </CardTitle>
                <div className="mt-1 text-xs text-slate-500">
                  Module: <code>{wf.module_code}</code> • Type: <code>{wf.document_type}</code>
                </div>
              </div>
              <Badge variant={wf.is_active ? "success" : "destructive"}>{wf.is_active ? "Active" : "Inactive"}</Badge>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <div className="flex flex-wrap gap-3 text-slate-600">
                <span>Range: <strong>{formatCurrency(wf.min_amount)}</strong> – <strong>{wf.max_amount ? formatCurrency(wf.max_amount) : "Unlimited"}</strong></span>
                <span>Levels: <strong>{wf.levels_required}</strong></span>
                <span>Self-Approval: <strong>{wf.allow_self_approval ? "Allowed" : "Blocked"}</strong></span>
              </div>
              <div className="space-y-1.5 rounded bg-slate-50 p-2.5 border">
                {wf.steps.map((s: any) => (
                  <div key={s.id} className="flex items-center justify-between">
                    <span>Step {s.step_order}: <strong>{s.step_name}</strong> ({s.required_role_name || "Any"})</span>
                    {s.can_post && <Badge variant="outline">Auto-Post</Badge>}
                  </div>
                ))}
              </div>
              <div className="flex justify-end gap-2">
                <Button size="sm" variant="outline" onClick={() => toggleActive(wf)}>
                  {wf.is_active ? "Disable" : "Enable"}
                </Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Approval Workflow" wide>
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label>Rule Name</Label>
              <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            </div>
            <div className="space-y-1">
              <Label>Module Code</Label>
              <Select value={form.module_code} onChange={(e) => setForm({ ...form, module_code: e.target.value })}>
                <option value="purchase_invoice">purchase_invoice</option>
                <option value="sales_invoice">sales_invoice</option>
                <option value="payment_vouchers">payment_vouchers</option>
                <option value="journal_entries">journal_entries</option>
              </Select>
            </div>
            <div className="space-y-1">
              <Label>Document Type</Label>
              <Select value={form.document_type} onChange={(e) => setForm({ ...form, document_type: e.target.value })}>
                <option value="purchase_invoice">purchase_invoice</option>
                <option value="sales_invoice">sales_invoice</option>
                <option value="voucher">voucher</option>
              </Select>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div className="space-y-1">
                <Label>Min Amount</Label>
                <Input type="number" value={form.min_amount} onChange={(e) => setForm({ ...form, min_amount: e.target.value })} />
              </div>
              <div className="space-y-1">
                <Label>Max Amount</Label>
                <Input type="number" placeholder="Unlimited" value={form.max_amount} onChange={(e) => setForm({ ...form, max_amount: e.target.value })} />
              </div>
            </div>
          </div>

          <label className="flex items-center gap-2 text-xs">
            <input
              type="checkbox"
              checked={form.allow_self_approval}
              onChange={(e) => setForm({ ...form, allow_self_approval: e.target.checked })}
            />
            Allow creators to approve their own transactions
          </label>

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <Label>Approval Steps</Label>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() =>
                  setForm({
                    ...form,
                    steps: [...form.steps, { step_order: form.steps.length + 1, step_name: `Level ${form.steps.length + 1}`, required_role_id: "", can_post: true }],
                  })
                }
              >
                + Add Step
              </Button>
            </div>
            {form.steps.map((st, idx) => (
              <div key={idx} className="grid grid-cols-12 gap-2 items-center rounded border p-2">
                <div className="col-span-4">
                  <Input
                    placeholder="Step Name"
                    value={st.step_name}
                    onChange={(e) => {
                      const next = [...form.steps];
                      next[idx].step_name = e.target.value;
                      setForm({ ...form, steps: next });
                    }}
                  />
                </div>
                <div className="col-span-4">
                  <Select
                    value={st.required_role_id}
                    onChange={(e) => {
                      const next = [...form.steps];
                      next[idx].required_role_id = e.target.value;
                      setForm({ ...form, steps: next });
                    }}
                  >
                    <option value="">Any Approver Role</option>
                    {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
                  </Select>
                </div>
                <div className="col-span-3">
                  <label className="flex items-center gap-1 text-xs">
                    <input
                      type="checkbox"
                      checked={st.can_post}
                      onChange={(e) => {
                        const next = [...form.steps];
                        next[idx].can_post = e.target.checked;
                        setForm({ ...form, steps: next });
                      }}
                    />
                    Post on Approve
                  </label>
                </div>
                <div className="col-span-1 text-right">
                  {form.steps.length > 1 && (
                    <button
                      type="button"
                      onClick={() => setForm({ ...form, steps: form.steps.filter((_, i) => i !== idx) })}
                      className="text-red-500"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>

          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button type="submit">Save Workflow</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
