import React, { useState } from "react";
import { useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, CardContent, Input, Label, Modal } from "@/components/ui/primitives";
import { Plus, Trash2 } from "lucide-react";

export function DynamicModulePage() {
  const { moduleCode = "" } = useParams();
  const qc = useQueryClient();
  const { user, hasPermission } = useAuth();
  const [showCreate, setShowCreate] = useState(false);
  const [title, setTitle] = useState("");
  const [notes, setNotes] = useState("");

  const mod = user?.modules.find((m) => m.code === moduleCode);
  const canCreate = hasPermission(moduleCode, "create");
  const canDelete = hasPermission(moduleCode, "delete");

  const { data: records = [] } = useQuery({
    queryKey: ["custom_records", moduleCode],
    queryFn: () => apiFetch<any[]>(`/api/modules/custom/${moduleCode}/records`),
    enabled: !!mod,
  });

  if (!mod) {
    return (
      <Card>
        <CardContent className="p-8 text-center text-sm text-slate-500">
          Module "{moduleCode}" is either disabled or not assigned to your account.
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{mod.name}</h1>
          <p className="text-sm text-slate-500">{mod.description || "Dynamic custom module"}</p>
        </div>
        {canCreate && (
          <Button onClick={() => setShowCreate(true)}><Plus className="h-4 w-4" /> New Record</Button>
        )}
      </div>

      <Card>
        <CardContent className="p-0">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
              <tr>
                <th className="px-4 py-3">Title</th>
                <th className="px-4 py-3">Details</th>
                <th className="px-4 py-3">Status</th>
                {canDelete && <th className="px-4 py-3 text-right">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y">
              {records.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-2.5 font-medium">{r.title}</td>
                  <td className="px-4 py-2.5 text-xs text-slate-600">{r.data_json?.notes || JSON.stringify(r.data_json)}</td>
                  <td className="px-4 py-2.5"><Badge>{r.status}</Badge></td>
                  {canDelete && (
                    <td className="px-4 py-2.5 text-right">
                      <Button
                        size="sm"
                        variant="destructive"
                        onClick={async () => {
                          await apiFetch(`/api/modules/custom/${moduleCode}/records/${r.id}`, { method: "DELETE" });
                          qc.invalidateQueries({ queryKey: ["custom_records", moduleCode] });
                        }}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title={`Add ${mod.name} Record`}>
        <form
          className="space-y-3"
          onSubmit={async (e) => {
            e.preventDefault();
            await apiFetch(`/api/modules/custom/${moduleCode}/records`, {
              method: "POST",
              body: JSON.stringify({ title, data_json: { notes }, status: "active" }),
            });
            setShowCreate(false);
            setTitle("");
            setNotes("");
            qc.invalidateQueries({ queryKey: ["custom_records", moduleCode] });
          }}
        >
          <div className="space-y-1"><Label>Title</Label><Input value={title} onChange={(e) => setTitle(e.target.value)} required /></div>
          <div className="space-y-1"><Label>Notes / Details</Label><Input value={notes} onChange={(e) => setNotes(e.target.value)} /></div>
          <div className="flex justify-end gap-2 pt-2"><Button type="submit">Save</Button></div>
        </form>
      </Modal>
    </div>
  );
}
