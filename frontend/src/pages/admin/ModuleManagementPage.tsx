import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
  Label,
  Modal,
  Select,
  Switch,
} from "@/components/ui/primitives";
import { Plus, Puzzle, Settings2, Trash2 } from "lucide-react";

export function ModuleManagementPage() {
  const qc = useQueryClient();
  const { refreshProfile } = useAuth();
  const [selectedMod, setSelectedMod] = useState<any>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [newMod, setNewMod] = useState({ code: "", name: "", description: "", icon: "Box", nav_order: 55 });
  const [newFn, setNewFn] = useState({ code: "", name: "", action_code: "view" });
  const [editMod, setEditMod] = useState<any>(null);
  const [msg, setMsg] = useState("");

  const { data: modules = [], isLoading } = useQuery({
    queryKey: ["all_modules"],
    queryFn: () => apiFetch<any[]>("/api/modules"),
  });

  const activeModule = selectedMod
    ? modules.find((m) => m.id === selectedMod.id) || selectedMod
    : modules[0];

  const reloadAll = async () => {
    await qc.invalidateQueries({ queryKey: ["all_modules"] });
    await refreshProfile();
  };

  const toggleModuleEnabled = async (mod: any) => {
    await apiFetch(`/api/modules/${mod.id}`, {
      method: "PUT",
      body: JSON.stringify({ is_enabled: !mod.is_enabled }),
    });
    await reloadAll();
  };

  const toggleFunctionEnabled = async (modId: number, fn: any) => {
    await apiFetch(`/api/modules/${modId}/functions/${fn.id}`, {
      method: "PUT",
      body: JSON.stringify({ is_enabled: !fn.is_enabled }),
    });
    await reloadAll();
  };

  const handleCreateModule = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg("");
    try {
      await apiFetch("/api/modules", {
        method: "POST",
        body: JSON.stringify(newMod),
      });
      setShowCreate(false);
      setNewMod({ code: "", name: "", description: "", icon: "Box", nav_order: 55 });
      await reloadAll();
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  const handleAddFunction = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeModule) return;
    await apiFetch(`/api/modules/${activeModule.id}/functions`, {
      method: "POST",
      body: JSON.stringify(newFn),
    });
    setNewFn({ code: "", name: "", action_code: "view" });
    await reloadAll();
  };

  const handleDeleteFunction = async (modId: number, fnId: number) => {
    await apiFetch(`/api/modules/${modId}/functions/${fnId}`, { method: "DELETE" });
    await reloadAll();
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch(`/api/modules/${editMod.id}`, {
      method: "PUT",
      body: JSON.stringify({
        name: editMod.name,
        description: editMod.description,
        icon: editMod.icon,
        nav_order: Number(editMod.nav_order),
      }),
    });
    setEditMod(null);
    await reloadAll();
  };

  const handleToggleDependency = async (mod: any, depId: number) => {
    const current: number[] = mod.depends_on_module_ids || [];
    const next = current.includes(depId) ? current.filter((x) => x !== depId) : [...current, depId];
    await apiFetch(`/api/modules/${mod.id}/dependencies`, {
      method: "PUT",
      body: JSON.stringify({ depends_on_module_ids: next }),
    });
    await reloadAll();
  };

  if (isLoading) return <div className="p-6 text-sm text-slate-500">Loading modules...</div>;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Dynamic Module Management</h1>
          <p className="text-sm text-slate-500">
            Create modules, enable/disable features without losing data, and manage granular functions & dependencies
          </p>
        </div>
        <Button onClick={() => setShowCreate(true)}>
          <Plus className="h-4 w-4" />
          Add New Module
        </Button>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Module List */}
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Puzzle className="h-4 w-4 text-blue-600" />
              System & Custom Modules ({modules.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="max-h-[650px] overflow-y-auto divide-y p-0">
            {modules.map((m) => (
              <div
                key={m.id}
                onClick={() => setSelectedMod(m)}
                className={`flex cursor-pointer items-center justify-between px-4 py-3 hover:bg-slate-50 ${
                  activeModule?.id === m.id ? "bg-blue-50/70 border-l-4 border-l-blue-600" : ""
                }`}
              >
                <div className="min-w-0 pr-3">
                  <div className="flex items-center gap-2">
                    <span className="truncate text-sm font-medium text-slate-900">
                      {m.parent_module_id ? "↳ " : ""}
                      {m.name}
                    </span>
                    {m.is_custom && <Badge variant="default">Custom</Badge>}
                  </div>
                  <div className="text-[11px] text-slate-500">
                    <code>{m.code}</code> • Order: {m.nav_order} • {m.functions.length} functions
                  </div>
                </div>
                <div className="flex items-center gap-2" onClick={(e) => e.stopPropagation()}>
                  <Switch checked={m.is_enabled} onCheckedChange={() => toggleModuleEnabled(m)} />
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        {/* Selected Module Details */}
        {activeModule && (
          <Card className="lg:col-span-7">
            <CardHeader className="flex flex-row items-start justify-between">
              <div>
                <CardTitle className="text-lg">{activeModule.name}</CardTitle>
                <p className="mt-1 text-xs text-slate-500">{activeModule.description || "No description"}</p>
              </div>
              <Button variant="outline" size="sm" onClick={() => setEditMod({ ...activeModule })}>
                <Settings2 className="h-3.5 w-3.5" />
                Configure
              </Button>
            </CardHeader>
            <CardContent className="space-y-6">
              {/* Functions Table */}
              <div>
                <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Module Functions
                </h4>
                <div className="rounded-md border">
                  <table className="w-full text-left text-sm">
                    <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                      <tr>
                        <th className="px-3 py-2">Function</th>
                        <th className="px-3 py-2">Action</th>
                        <th className="px-3 py-2">Status</th>
                        <th className="px-3 py-2 text-right">Control</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {activeModule.functions.map((fn: any) => (
                        <tr key={fn.id}>
                          <td className="px-3 py-2 font-medium text-slate-800">{fn.name}</td>
                          <td className="px-3 py-2">
                            <Badge variant="outline">{fn.action_code}</Badge>
                          </td>
                          <td className="px-3 py-2">
                            <Badge variant={fn.is_enabled ? "success" : "destructive"}>
                              {fn.is_enabled ? "Enabled" : "Disabled"}
                            </Badge>
                          </td>
                          <td className="px-3 py-2 text-right">
                            <div className="inline-flex items-center gap-2">
                              <Switch
                                checked={fn.is_enabled}
                                onCheckedChange={() => toggleFunctionEnabled(activeModule.id, fn)}
                              />
                              <button
                                onClick={() => handleDeleteFunction(activeModule.id, fn.id)}
                                className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                                title="Remove function"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {/* Add Function Inline */}
                <form onSubmit={handleAddFunction} className="mt-3 grid grid-cols-4 gap-2">
                  <Input
                    placeholder="fn_code"
                    value={newFn.code}
                    onChange={(e) => setNewFn({ ...newFn, code: e.target.value })}
                    required
                  />
                  <Input
                    placeholder="Function Name"
                    value={newFn.name}
                    onChange={(e) => setNewFn({ ...newFn, name: e.target.value })}
                    required
                  />
                  <Select
                    value={newFn.action_code}
                    onChange={(e) => setNewFn({ ...newFn, action_code: e.target.value })}
                  >
                    {["view", "create", "edit", "delete", "approve", "reject", "cancel", "print", "export", "import", "configure"].map((a) => (
                      <option key={a} value={a}>{a}</option>
                    ))}
                  </Select>
                  <Button type="submit" size="sm">Add Function</Button>
                </form>
              </div>

              {/* Dependencies */}
              <div>
                <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Module Dependencies
                </h4>
                <div className="flex flex-wrap gap-2">
                  {modules
                    .filter((m) => m.id !== activeModule.id && !m.parent_module_id)
                    .map((dep) => {
                      const active = (activeModule.depends_on_module_ids || []).includes(dep.id);
                      return (
                        <button
                          key={dep.id}
                          type="button"
                          onClick={() => handleToggleDependency(activeModule, dep.id)}
                          className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                            active
                              ? "border-blue-600 bg-blue-50 text-blue-700"
                              : "border-slate-300 bg-white text-slate-600 hover:bg-slate-50"
                          }`}
                        >
                          {active ? "✓ " : ""}{dep.name}
                        </button>
                      );
                    })}
                </div>
              </div>
            </CardContent>
          </Card>
        )}
      </div>

      {/* Create Module Modal */}
      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Custom Module">
        <form onSubmit={handleCreateModule} className="space-y-4">
          {msg && <div className="rounded bg-red-50 p-2 text-xs text-red-700">{msg}</div>}
          <div className="space-y-1">
            <Label>Module Code (unique identifier)</Label>
            <Input
              placeholder="e.g. fixed_assets"
              value={newMod.code}
              onChange={(e) => setNewMod({ ...newMod, code: e.target.value })}
              required
            />
          </div>
          <div className="space-y-1">
            <Label>Display Name</Label>
            <Input
              placeholder="e.g. Fixed Assets Register"
              value={newMod.name}
              onChange={(e) => setNewMod({ ...newMod, name: e.target.value })}
              required
            />
          </div>
          <div className="space-y-1">
            <Label>Description</Label>
            <Input
              value={newMod.description}
              onChange={(e) => setNewMod({ ...newMod, description: e.target.value })}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label>Lucide Icon Name</Label>
              <Input
                value={newMod.icon}
                onChange={(e) => setNewMod({ ...newMod, icon: e.target.value })}
              />
            </div>
            <div className="space-y-1">
              <Label>Navigation Order</Label>
              <Input
                type="number"
                value={newMod.nav_order}
                onChange={(e) => setNewMod({ ...newMod, nav_order: Number(e.target.value) })}
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button type="submit">Create Module</Button>
          </div>
        </form>
      </Modal>

      {/* Edit Module Modal */}
      <Modal open={!!editMod} onClose={() => setEditMod(null)} title="Configure Module Settings">
        {editMod && (
          <form onSubmit={handleSaveEdit} className="space-y-4">
            <div className="space-y-1">
              <Label>Module Name</Label>
              <Input value={editMod.name} onChange={(e) => setEditMod({ ...editMod, name: e.target.value })} required />
            </div>
            <div className="space-y-1">
              <Label>Description</Label>
              <Input value={editMod.description || ""} onChange={(e) => setEditMod({ ...editMod, description: e.target.value })} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label>Icon</Label>
                <Input value={editMod.icon} onChange={(e) => setEditMod({ ...editMod, icon: e.target.value })} />
              </div>
              <div className="space-y-1">
                <Label>Navigation Order</Label>
                <Input type="number" value={editMod.nav_order} onChange={(e) => setEditMod({ ...editMod, nav_order: e.target.value })} />
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" onClick={() => setEditMod(null)}>Cancel</Button>
              <Button type="submit">Save Changes</Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
