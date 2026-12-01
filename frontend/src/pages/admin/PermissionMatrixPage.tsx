import React, { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { Button, Card, CardContent, CardHeader, CardTitle, Input, Label, Select } from "@/components/ui/primitives";
import { KeyRound, Save } from "lucide-react";

export function PermissionMatrixPage() {
  const qc = useQueryClient();
  const [tab, setTab] = useState<"role" | "user" | "field">("role");
  const [selectedRoleId, setSelectedRoleId] = useState<number>(0);
  const [selectedUserId, setSelectedUserId] = useState<number>(0);
  const [roleMatrix, setRoleMatrix] = useState<Record<string, boolean>>({});
  const [userOverrides, setUserOverrides] = useState<Record<string, "allow" | "deny" | "">>({});
  const [savedMsg, setSavedMsg] = useState("");

  const [fpForm, setFpForm] = useState({
    module_id: 0,
    entity_name: "ledger",
    field_name: "opening_balance",
    role_id: "",
    user_id: "",
    can_view: true,
    can_edit: false,
  });

  const { data: roles = [] } = useQuery({ queryKey: ["admin_roles"], queryFn: () => apiFetch<any[]>("/api/admin/roles") });
  const { data: users = [] } = useQuery({ queryKey: ["admin_users"], queryFn: () => apiFetch<any[]>("/api/admin/users") });
  const { data: modules = [] } = useQuery({ queryKey: ["all_modules"], queryFn: () => apiFetch<any[]>("/api/modules") });
  const { data: permissions = [] } = useQuery({ queryKey: ["all_perms"], queryFn: () => apiFetch<any[]>("/api/admin/permissions") });
  const { data: fieldPerms = [] } = useQuery({ queryKey: ["field_perms"], queryFn: () => apiFetch<any[]>("/api/admin/field-permissions") });

  useEffect(() => {
    if (roles.length && !selectedRoleId) setSelectedRoleId(roles[0].id);
  }, [roles, selectedRoleId]);

  useEffect(() => {
    if (users.length && !selectedUserId) setSelectedUserId(users[0].id);
  }, [users, selectedUserId]);

  useEffect(() => {
    if (modules.length && !fpForm.module_id) setFpForm((f) => ({ ...f, module_id: modules[0].id }));
  }, [modules, fpForm.module_id]);

  const { data: rolePermsData } = useQuery({
    queryKey: ["role_perms", selectedRoleId],
    queryFn: () => apiFetch<any[]>(`/api/admin/roles/${selectedRoleId}/permissions`),
    enabled: !!selectedRoleId,
  });

  const { data: userPermsData } = useQuery({
    queryKey: ["user_perms", selectedUserId],
    queryFn: () => apiFetch<any[]>(`/api/admin/users/${selectedUserId}/permissions`),
    enabled: !!selectedUserId,
  });

  useEffect(() => {
    if (!rolePermsData) return;
    const map: Record<string, boolean> = {};
    rolePermsData.forEach((rp) => {
      map[`${rp.module_function_id}:${rp.permission_id}`] = rp.granted;
    });
    setRoleMatrix(map);
  }, [rolePermsData]);

  useEffect(() => {
    if (!userPermsData) return;
    const map: Record<string, "allow" | "deny" | ""> = {};
    userPermsData.forEach((up) => {
      map[`${up.module_function_id}:${up.permission_id}`] = up.effect;
    });
    setUserOverrides(map);
  }, [userPermsData]);

  const permByCode: Record<string, number> = {};
  permissions.forEach((p) => {
    permByCode[p.code] = p.id;
  });

  const saveRolePerms = async () => {
    setSavedMsg("");
    const payload: any[] = [];
    modules.forEach((m) => {
      m.functions.forEach((fn: any) => {
        const pid = permByCode[fn.action_code];
        if (!pid) return;
        const key = `${fn.id}:${pid}`;
        payload.push({ module_function_id: fn.id, permission_id: pid, granted: !!roleMatrix[key] });
      });
    });
    await apiFetch(`/api/admin/roles/${selectedRoleId}/permissions`, {
      method: "PUT",
      body: JSON.stringify({ permissions: payload }),
    });
    setSavedMsg("Role permissions saved successfully.");
    qc.invalidateQueries({ queryKey: ["role_perms", selectedRoleId] });
  };

  const saveUserOverrides = async () => {
    setSavedMsg("");
    const overrides: any[] = [];
    modules.forEach((m) => {
      m.functions.forEach((fn: any) => {
        const pid = permByCode[fn.action_code];
        if (!pid) return;
        const key = `${fn.id}:${pid}`;
        const eff = userOverrides[key];
        overrides.push({
          module_function_id: fn.id,
          permission_id: pid,
          effect: eff === "allow" || eff === "deny" ? eff : null,
        });
      });
    });
    await apiFetch(`/api/admin/users/${selectedUserId}/permissions`, {
      method: "PUT",
      body: JSON.stringify({ overrides }),
    });
    setSavedMsg("User permission overrides saved.");
    qc.invalidateQueries({ queryKey: ["user_perms", selectedUserId] });
  };

  const addFieldPerm = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/admin/field-permissions", {
      method: "POST",
      body: JSON.stringify({
        module_id: Number(fpForm.module_id),
        entity_name: fpForm.entity_name,
        field_name: fpForm.field_name,
        role_id: fpForm.role_id ? Number(fpForm.role_id) : null,
        user_id: fpForm.user_id ? Number(fpForm.user_id) : null,
        can_view: fpForm.can_view,
        can_edit: fpForm.can_edit,
      }),
    });
    qc.invalidateQueries({ queryKey: ["field_perms"] });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Granular Permission Matrix</h1>
          <p className="text-sm text-slate-500">
            Configure View, Create, Edit, Delete, Approve, Reject, Cancel, Print, Export, Import & Field access
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant={tab === "role" ? "default" : "outline"} size="sm" onClick={() => setTab("role")}>
            Role Permissions
          </Button>
          <Button variant={tab === "user" ? "default" : "outline"} size="sm" onClick={() => setTab("user")}>
            User Overrides
          </Button>
          <Button variant={tab === "field" ? "default" : "outline"} size="sm" onClick={() => setTab("field")}>
            Field Permissions
          </Button>
        </div>
      </div>

      {savedMsg && <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">{savedMsg}</div>}

      {tab === "role" && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div className="flex items-center gap-3">
              <KeyRound className="h-4 w-4 text-blue-600" />
              <CardTitle>Role Matrix</CardTitle>
              <Select
                className="w-60"
                value={selectedRoleId}
                onChange={(e) => setSelectedRoleId(Number(e.target.value))}
              >
                {roles.map((r) => (
                  <option key={r.id} value={r.id}>{r.name}</option>
                ))}
              </Select>
            </div>
            <Button onClick={saveRolePerms}>
              <Save className="h-4 w-4" /> Save Role Permissions
            </Button>
          </CardHeader>
          <CardContent className="max-h-[600px] overflow-y-auto divide-y">
            {modules
              .filter((m) => m.functions.length > 0)
              .map((m) => (
                <div key={m.id} className="py-3">
                  <div className="mb-2 text-sm font-semibold text-slate-900">
                    {m.parent_module_id ? "↳ " : ""}{m.name}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {m.functions.map((fn: any) => {
                      const pid = permByCode[fn.action_code];
                      const key = `${fn.id}:${pid}`;
                      const checked = !!roleMatrix[key];
                      return (
                        <label
                          key={fn.id}
                          className={`flex cursor-pointer items-center gap-1.5 rounded border px-2.5 py-1 text-xs font-medium ${
                            checked ? "border-blue-600 bg-blue-50 text-blue-800" : "border-slate-200 bg-white text-slate-600"
                          }`}
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={(e) => setRoleMatrix({ ...roleMatrix, [key]: e.target.checked })}
                          />
                          <span className="capitalize">{fn.action_code}</span>
                        </label>
                      );
                    })}
                  </div>
                </div>
              ))}
          </CardContent>
        </Card>
      )}

      {tab === "user" && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div className="flex items-center gap-3">
              <CardTitle>User-Specific Overrides</CardTitle>
              <Select
                className="w-64"
                value={selectedUserId}
                onChange={(e) => setSelectedUserId(Number(e.target.value))}
              >
                {users.map((u) => (
                  <option key={u.id} value={u.id}>{u.full_name} (@{u.username})</option>
                ))}
              </Select>
            </div>
            <Button onClick={saveUserOverrides}>
              <Save className="h-4 w-4" /> Save User Overrides
            </Button>
          </CardHeader>
          <CardContent className="max-h-[600px] overflow-y-auto divide-y">
            {modules
              .filter((m) => m.functions.length > 0)
              .map((m) => (
                <div key={m.id} className="py-3">
                  <div className="mb-2 text-sm font-semibold text-slate-900">{m.name}</div>
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 md:grid-cols-5">
                    {m.functions.map((fn: any) => {
                      const pid = permByCode[fn.action_code];
                      const key = `${fn.id}:${pid}`;
                      const val = userOverrides[key] || "";
                      return (
                        <div key={fn.id} className="flex items-center justify-between rounded border px-2 py-1 text-xs">
                          <span className="capitalize font-medium">{fn.action_code}</span>
                          <select
                            value={val}
                            onChange={(e) => setUserOverrides({ ...userOverrides, [key]: e.target.value as any })}
                            className="rounded border px-1 py-0.5 text-[11px]"
                          >
                            <option value="">Inherit</option>
                            <option value="allow">Allow</option>
                            <option value="deny">Deny</option>
                          </select>
                        </div>
                      );
                    })}
                  </div>
                </div>
              ))}
          </CardContent>
        </Card>
      )}

      {tab === "field" && (
        <div className="space-y-4">
          <Card>
            <CardHeader><CardTitle>Add Field Visibility / Edit Restriction</CardTitle></CardHeader>
            <CardContent>
              <form onSubmit={addFieldPerm} className="grid grid-cols-2 gap-3 md:grid-cols-6 items-end">
                <div>
                  <Label>Module</Label>
                  <Select value={fpForm.module_id} onChange={(e) => setFpForm({ ...fpForm, module_id: Number(e.target.value) })}>
                    {modules.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
                  </Select>
                </div>
                <div>
                  <Label>Entity</Label>
                  <Input value={fpForm.entity_name} onChange={(e) => setFpForm({ ...fpForm, entity_name: e.target.value })} />
                </div>
                <div>
                  <Label>Field Name</Label>
                  <Input value={fpForm.field_name} onChange={(e) => setFpForm({ ...fpForm, field_name: e.target.value })} />
                </div>
                <div>
                  <Label>Role (Optional)</Label>
                  <Select value={fpForm.role_id} onChange={(e) => setFpForm({ ...fpForm, role_id: e.target.value })}>
                    <option value="">Any Role</option>
                    {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
                  </Select>
                </div>
                <div className="flex items-center gap-3 pb-2 text-xs">
                  <label className="flex items-center gap-1">
                    <input type="checkbox" checked={fpForm.can_view} onChange={(e) => setFpForm({ ...fpForm, can_view: e.target.checked })} />
                    View
                  </label>
                  <label className="flex items-center gap-1">
                    <input type="checkbox" checked={fpForm.can_edit} onChange={(e) => setFpForm({ ...fpForm, can_edit: e.target.checked })} />
                    Edit
                  </label>
                </div>
                <Button type="submit">Save Rule</Button>
              </form>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="p-0">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
                  <tr>
                    <th className="px-4 py-2">Module ID</th>
                    <th className="px-4 py-2">Entity</th>
                    <th className="px-4 py-2">Field</th>
                    <th className="px-4 py-2">Can View</th>
                    <th className="px-4 py-2">Can Edit</th>
                    <th className="px-4 py-2 text-right">Remove</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {fieldPerms.map((fp) => (
                    <tr key={fp.id}>
                      <td className="px-4 py-2">{fp.module_id}</td>
                      <td className="px-4 py-2">{fp.entity_name}</td>
                      <td className="px-4 py-2 font-mono text-xs">{fp.field_name}</td>
                      <td className="px-4 py-2">{fp.can_view ? "Yes" : "No"}</td>
                      <td className="px-4 py-2">{fp.can_edit ? "Yes" : "No"}</td>
                      <td className="px-4 py-2 text-right">
                        <Button
                          size="sm"
                          variant="destructive"
                          onClick={async () => {
                            await apiFetch(`/api/admin/field-permissions/${fp.id}`, { method: "DELETE" });
                            qc.invalidateQueries({ queryKey: ["field_perms"] });
                          }}
                        >
                          Delete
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
    </div>
  );
}
