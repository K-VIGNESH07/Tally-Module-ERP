import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { Badge, Button, Card, CardContent, Input, Label, Modal, Switch } from "@/components/ui/primitives";
import { Activity, KeyRound, Plus, Puzzle, UserCog } from "lucide-react";

export function UserManagementPage() {
  const qc = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [editUser, setEditUser] = useState<any>(null);
  const [modUser, setModUser] = useState<any>(null);
  const [actUser, setActUser] = useState<any>(null);
  const [pwdUser, setPwdUser] = useState<any>(null);
  const [newPwd, setNewPwd] = useState("");
  const [error, setError] = useState("");

  const [form, setForm] = useState({
    username: "",
    email: "",
    full_name: "",
    password: "",
    branch_name: "Head Office",
    role_ids: [] as number[],
    godown_ids: [] as number[],
    restrict_godowns: false,
  });

  const { data: users = [] } = useQuery({ queryKey: ["admin_users"], queryFn: () => apiFetch<any[]>("/api/admin/users") });
  const { data: roles = [] } = useQuery({ queryKey: ["admin_roles"], queryFn: () => apiFetch<any[]>("/api/admin/roles") });
  const { data: godowns = [] } = useQuery({ queryKey: ["all_godowns"], queryFn: () => apiFetch<any[]>("/api/inventory/godowns") });
  const { data: modules = [] } = useQuery({ queryKey: ["all_modules"], queryFn: () => apiFetch<any[]>("/api/modules") });

  const { data: activity } = useQuery({
    queryKey: ["user_activity", actUser?.id],
    queryFn: () => apiFetch<any>(`/api/admin/users/${actUser.id}/activity`),
    enabled: !!actUser,
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/admin/users", {
        method: "POST",
        body: JSON.stringify({
          username: form.username,
          email: form.email,
          full_name: form.full_name,
          password: form.password,
          branch_name: form.branch_name,
          role_ids: form.role_ids,
          godown_ids: form.godown_ids,
          financial_access_scope: { restrict_to_assigned_godowns: form.restrict_godowns },
        }),
      });
      setShowCreate(false);
      setForm({ username: "", email: "", full_name: "", password: "", branch_name: "Head Office", role_ids: [], godown_ids: [], restrict_godowns: false });
      qc.invalidateQueries({ queryKey: ["admin_users"] });
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleUpdateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch(`/api/admin/users/${editUser.id}`, {
      method: "PUT",
      body: JSON.stringify({
        full_name: editUser.full_name,
        email: editUser.email,
        branch_name: editUser.branch_name,
        is_active: editUser.is_active,
        role_ids: editUser.role_ids,
        godown_ids: editUser.godown_ids,
        financial_access_scope: { restrict_to_assigned_godowns: !!editUser.restrict_godowns },
      }),
    });
    setEditUser(null);
    qc.invalidateQueries({ queryKey: ["admin_users"] });
  };

  const toggleActive = async (u: any) => {
    await apiFetch(`/api/admin/users/${u.id}`, {
      method: "PUT",
      body: JSON.stringify({ is_active: !u.is_active }),
    });
    qc.invalidateQueries({ queryKey: ["admin_users"] });
  };

  const handleSetUserModuleOverride = async (userId: number, moduleId: number, state: "allow" | "deny" | "inherit") => {
    if (state === "inherit") {
      await apiFetch(`/api/admin/users/${userId}/modules/${moduleId}`, { method: "DELETE" });
    } else {
      await apiFetch(`/api/admin/users/${userId}/modules`, {
        method: "PUT",
        body: JSON.stringify({ assignments: [{ module_id: moduleId, is_enabled: state === "allow" }] }),
      });
    }
    qc.invalidateQueries({ queryKey: ["admin_users"] });
  };

  const handleResetPwd = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch(`/api/admin/users/${pwdUser.id}/reset-password`, {
      method: "POST",
      body: JSON.stringify({ new_password: newPwd }),
    });
    setPwdUser(null);
    setNewPwd("");
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">User Management</h1>
          <p className="text-sm text-slate-500">Manage employees, multi-role assignments, godown access, and module overrides</p>
        </div>
        <Button onClick={() => setShowCreate(true)}>
          <Plus className="h-4 w-4" />
          Add User
        </Button>
      </div>

      <Card>
        <CardContent className="p-0 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
              <tr>
                <th className="px-4 py-3">User</th>
                <th className="px-4 py-3">Roles</th>
                <th className="px-4 py-3">Branch / Godowns</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {users.map((u) => (
                <tr key={u.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900">{u.full_name}</div>
                    <div className="text-xs text-slate-500">@{u.username} • {u.email}</div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1">
                      {u.roles.map((r: any) => (
                        <Badge key={r.id} variant="default">{r.name}</Badge>
                      ))}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    <div>{u.branch_name || "-"}</div>
                    {u.godowns.length > 0 && (
                      <div className="mt-0.5 text-amber-700">
                        Godowns: {u.godowns.map((g: any) => g.name).join(", ")}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <Switch checked={u.is_active} onCheckedChange={() => toggleActive(u)} disabled={u.is_superuser} />
                      <span className="text-xs">{u.is_active ? "Active" : "Inactive"}</span>
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex gap-1">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          setEditUser({
                            ...u,
                            restrict_godowns: !!u.financial_access_scope?.restrict_to_assigned_godowns,
                          })
                        }
                      >
                        <UserCog className="h-3.5 w-3.5" /> Edit
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => setModUser(u)}>
                        <Puzzle className="h-3.5 w-3.5" /> Modules
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => setPwdUser(u)}>
                        <KeyRound className="h-3.5 w-3.5" />
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => setActUser(u)}>
                        <Activity className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {/* Create User Modal */}
      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create New User" wide>
        <form onSubmit={handleCreate} className="space-y-4">
          {error && <div className="rounded bg-red-50 p-2 text-xs text-red-700">{error}</div>}
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label>Username</Label>
              <Input value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} required />
            </div>
            <div className="space-y-1">
              <Label>Full Name</Label>
              <Input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required />
            </div>
            <div className="space-y-1">
              <Label>Email</Label>
              <Input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
            </div>
            <div className="space-y-1">
              <Label>Password</Label>
              <Input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required />
            </div>
            <div className="space-y-1">
              <Label>Branch</Label>
              <Input value={form.branch_name} onChange={(e) => setForm({ ...form, branch_name: e.target.value })} />
            </div>
          </div>

          <div>
            <Label>Assign Roles (Multi-Role Supported)</Label>
            <div className="mt-1.5 flex flex-wrap gap-2">
              {roles.map((r) => {
                const checked = form.role_ids.includes(r.id);
                return (
                  <label key={r.id} className="flex items-center gap-1.5 rounded border px-2.5 py-1 text-xs cursor-pointer">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() =>
                        setForm({
                          ...form,
                          role_ids: checked ? form.role_ids.filter((x) => x !== r.id) : [...form.role_ids, r.id],
                        })
                      }
                    />
                    {r.name}
                  </label>
                );
              })}
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between">
              <Label>Godown Restrictions (Leave unchecked for all, or restrict below)</Label>
              <label className="flex items-center gap-1.5 text-xs">
                <input
                  type="checkbox"
                  checked={form.restrict_godowns}
                  onChange={(e) => setForm({ ...form, restrict_godowns: e.target.checked })}
                />
                Enforce strict godown restriction
              </label>
            </div>
            <div className="mt-1.5 flex flex-wrap gap-2">
              {godowns.map((g) => {
                const checked = form.godown_ids.includes(g.id);
                return (
                  <label key={g.id} className="flex items-center gap-1.5 rounded border px-2.5 py-1 text-xs cursor-pointer">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() =>
                        setForm({
                          ...form,
                          godown_ids: checked ? form.godown_ids.filter((x) => x !== g.id) : [...form.godown_ids, g.id],
                        })
                      }
                    />
                    {g.name} ({g.code})
                  </label>
                );
              })}
            </div>
          </div>

          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button type="submit">Create User</Button>
          </div>
        </form>
      </Modal>

      {/* Edit User Modal */}
      <Modal open={!!editUser} onClose={() => setEditUser(null)} title={`Edit User — ${editUser?.username}`} wide>
        {editUser && (
          <form onSubmit={handleUpdateUser} className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label>Full Name</Label>
                <Input value={editUser.full_name} onChange={(e) => setEditUser({ ...editUser, full_name: e.target.value })} />
              </div>
              <div className="space-y-1">
                <Label>Email</Label>
                <Input value={editUser.email} onChange={(e) => setEditUser({ ...editUser, email: e.target.value })} />
              </div>
              <div className="space-y-1">
                <Label>Branch</Label>
                <Input value={editUser.branch_name || ""} onChange={(e) => setEditUser({ ...editUser, branch_name: e.target.value })} />
              </div>
            </div>
            <div>
              <Label>Roles</Label>
              <div className="mt-1.5 flex flex-wrap gap-2">
                {roles.map((r) => {
                  const checked = editUser.role_ids.includes(r.id);
                  return (
                    <label key={r.id} className="flex items-center gap-1.5 rounded border px-2.5 py-1 text-xs cursor-pointer">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setEditUser({
                            ...editUser,
                            role_ids: checked
                              ? editUser.role_ids.filter((x: number) => x !== r.id)
                              : [...editUser.role_ids, r.id],
                          })
                        }
                      />
                      {r.name}
                    </label>
                  );
                })}
              </div>
            </div>
            <div>
              <div className="flex items-center justify-between">
                <Label>Assigned Godowns</Label>
                <label className="flex items-center gap-1.5 text-xs">
                  <input
                    type="checkbox"
                    checked={editUser.restrict_godowns}
                    onChange={(e) => setEditUser({ ...editUser, restrict_godowns: e.target.checked })}
                  />
                  Restrict strictly to assigned godowns
                </label>
              </div>
              <div className="mt-1.5 flex flex-wrap gap-2">
                {godowns.map((g) => {
                  const checked = editUser.godown_ids.includes(g.id);
                  return (
                    <label key={g.id} className="flex items-center gap-1.5 rounded border px-2.5 py-1 text-xs cursor-pointer">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setEditUser({
                            ...editUser,
                            godown_ids: checked
                              ? editUser.godown_ids.filter((x: number) => x !== g.id)
                              : [...editUser.godown_ids, g.id],
                          })
                        }
                      />
                      {g.name}
                    </label>
                  );
                })}
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setEditUser(null)}>Cancel</Button>
              <Button type="submit">Save User</Button>
            </div>
          </form>
        )}
      </Modal>

      {/* Per-user Module Assignment Overrides */}
      <Modal
        open={!!modUser}
        onClose={() => setModUser(null)}
        title={`User Module Overrides — ${modUser?.full_name}`}
        wide
      >
        {modUser && (
          <div className="max-h-96 overflow-y-auto divide-y">
            {modules.map((m) => {
              const latestUser = users.find((x) => x.id === modUser.id) || modUser;
              const ov = latestUser.module_overrides?.find((o: any) => o.module_id === m.id);
              const state = ov ? (ov.is_enabled ? "allow" : "deny") : "inherit";
              return (
                <div key={m.id} className="flex items-center justify-between py-2 text-xs">
                  <span className="font-medium">{m.parent_module_id ? "↳ " : ""}{m.name}</span>
                  <div className="flex gap-1">
                    {(["inherit", "allow", "deny"] as const).map((opt) => (
                      <button
                        key={opt}
                        onClick={() => handleSetUserModuleOverride(modUser.id, m.id, opt)}
                        className={`rounded px-2.5 py-1 capitalize border ${
                          state === opt
                            ? opt === "allow"
                              ? "bg-emerald-600 text-white border-emerald-600"
                              : opt === "deny"
                              ? "bg-red-600 text-white border-red-600"
                              : "bg-slate-800 text-white border-slate-800"
                            : "bg-white text-slate-600 border-slate-300"
                        }`}
                      >
                        {opt}
                      </button>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </Modal>

      {/* Password Reset Modal */}
      <Modal open={!!pwdUser} onClose={() => setPwdUser(null)} title={`Reset Password — ${pwdUser?.username}`}>
        <form onSubmit={handleResetPwd} className="space-y-4">
          <div className="space-y-1">
            <Label>New Password</Label>
            <Input type="password" value={newPwd} onChange={(e) => setNewPwd(e.target.value)} required />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setPwdUser(null)}>Cancel</Button>
            <Button type="submit">Update Password</Button>
          </div>
        </form>
      </Modal>

      {/* Activity & Login History Modal */}
      <Modal open={!!actUser} onClose={() => setActUser(null)} title={`Activity & Login History — ${actUser?.full_name}`} wide>
        {activity && (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div>
              <h4 className="mb-2 text-xs font-semibold uppercase text-slate-500">Login History</h4>
              <div className="max-h-64 overflow-y-auto divide-y border rounded p-2 text-xs">
                {activity.login_history.map((l: any) => (
                  <div key={l.id} className="py-1.5">
                    <div className="flex justify-between">
                      <Badge variant={l.success ? "success" : "destructive"}>{l.success ? "Success" : "Failed"}</Badge>
                      <span className="text-slate-400">{new Date(l.timestamp).toLocaleString()}</span>
                    </div>
                    <div className="text-slate-500 mt-0.5">IP: {l.ip_address} {l.failure_reason || ""}</div>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <h4 className="mb-2 text-xs font-semibold uppercase text-slate-500">Recent Actions</h4>
              <div className="max-h-64 overflow-y-auto divide-y border rounded p-2 text-xs">
                {activity.audit_logs.map((a: any) => (
                  <div key={a.id} className="py-1.5">
                    <div className="flex justify-between">
                      <span className="font-semibold">{a.action} ({a.module})</span>
                      <span className="text-slate-400">{new Date(a.timestamp).toLocaleString()}</span>
                    </div>
                    <div className="text-slate-500">{a.details || `Record #${a.record_id || "-"}`}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
