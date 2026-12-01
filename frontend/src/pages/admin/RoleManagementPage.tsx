import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Label, Modal } from "@/components/ui/primitives";
import { Plus, Shield, Trash2 } from "lucide-react";

export function RoleManagementPage() {
  const qc = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ name: "", code: "", description: "" });
  const [assignRole, setAssignRole] = useState<any>(null);
  const [selectedMods, setSelectedMods] = useState<number[]>([]);
  const [error, setError] = useState("");

  const { data: roles = [] } = useQuery({
    queryKey: ["admin_roles"],
    queryFn: () => apiFetch<any[]>("/api/admin/roles"),
  });

  const { data: modules = [] } = useQuery({
    queryKey: ["all_modules"],
    queryFn: () => apiFetch<any[]>("/api/modules"),
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/admin/roles", { method: "POST", body: JSON.stringify(form) });
      setShowCreate(false);
      setForm({ name: "", code: "", description: "" });
      qc.invalidateQueries({ queryKey: ["admin_roles"] });
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleDelete = async (role: any) => {
    setError("");
    try {
      await apiFetch(`/api/admin/roles/${role.id}`, { method: "DELETE" });
      qc.invalidateQueries({ queryKey: ["admin_roles"] });
    } catch (err: any) {
      setError(err.message);
    }
  };

  const openAssignModules = (role: any) => {
    setAssignRole(role);
    setSelectedMods(role.module_ids || []);
  };

  const saveRoleModules = async () => {
    await apiFetch(`/api/admin/roles/${assignRole.id}/modules`, {
      method: "PUT",
      body: JSON.stringify({ module_ids: selectedMods }),
    });
    setAssignRole(null);
    qc.invalidateQueries({ queryKey: ["admin_roles"] });
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Role Management</h1>
          <p className="text-sm text-slate-500">Create unlimited custom roles and assign modules</p>
        </div>
        <Button onClick={() => setShowCreate(true)}>
          <Plus className="h-4 w-4" />
          Create Role
        </Button>
      </div>

      {error && <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        {roles.map((r) => (
          <Card key={r.id}>
            <CardHeader className="flex flex-row items-start justify-between pb-2">
              <div>
                <CardTitle className="flex items-center gap-2">
                  <Shield className="h-4 w-4 text-blue-600" />
                  {r.name}
                </CardTitle>
                <div className="mt-1 text-xs text-slate-500"><code>{r.code}</code></div>
              </div>
              {r.is_system ? <Badge>System</Badge> : <Badge variant="outline">Custom</Badge>}
            </CardHeader>
            <CardContent className="space-y-4">
              <p className="text-xs text-slate-600">{r.description || "No description"}</p>
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>Assigned Users: <strong>{r.user_count}</strong></span>
                <span>Modules: <strong>{r.module_ids?.length || 0}</strong></span>
              </div>
              <div className="flex items-center gap-2 pt-1">
                <Button variant="outline" size="sm" className="flex-1" onClick={() => openAssignModules(r)}>
                  Assign Modules
                </Button>
                {!r.is_system && (
                  <Button variant="destructive" size="sm" onClick={() => handleDelete(r)}>
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                )}
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Custom Role">
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="space-y-1">
            <Label>Role Name</Label>
            <Input
              placeholder="e.g. Regional Branch Manager"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value, code: e.target.value.toLowerCase().replace(/[^a-z0-9]+/g, "_") })}
              required
            />
          </div>
          <div className="space-y-1">
            <Label>Role Code</Label>
            <Input value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} required />
          </div>
          <div className="space-y-1">
            <Label>Description</Label>
            <Input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button type="submit">Create Role</Button>
          </div>
        </form>
      </Modal>

      <Modal open={!!assignRole} onClose={() => setAssignRole(null)} title={`Assign Modules — ${assignRole?.name}`} wide>
        <div className="grid max-h-96 grid-cols-2 gap-2 overflow-y-auto md:grid-cols-3">
          {modules.map((m) => {
            const checked = selectedMods.includes(m.id);
            return (
              <label key={m.id} className="flex cursor-pointer items-center gap-2 rounded border p-2 text-xs hover:bg-slate-50">
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={() =>
                    setSelectedMods(checked ? selectedMods.filter((x) => x !== m.id) : [...selectedMods, m.id])
                  }
                />
                <span className="truncate font-medium">{m.parent_module_id ? "↳ " : ""}{m.name}</span>
              </label>
            );
          })}
        </div>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="outline" onClick={() => setAssignRole(null)}>Cancel</Button>
          <Button onClick={saveRoleModules}>Save Module Assignments</Button>
        </div>
      </Modal>
    </div>
  );
}
