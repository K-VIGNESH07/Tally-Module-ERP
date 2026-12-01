import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, downloadFile, getAccessToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button, Card, CardContent, CardHeader, CardTitle, Input, Label } from "@/components/ui/primitives";
import { Database, Download, Upload } from "lucide-react";

export function SystemSettingsPage() {
  const qc = useQueryClient();
  const { companyId } = useAuth();
  const [compName, setCompName] = useState("");
  const [fyForm, setFyForm] = useState({ name: "", start_date: "", end_date: "" });
  const [msg, setMsg] = useState("");

  const { data: settings = [] } = useQuery({ queryKey: ["sys_settings"], queryFn: () => apiFetch<any[]>("/api/admin/settings") });
  const { data: companies = [] } = useQuery({ queryKey: ["companies"], queryFn: () => apiFetch<any[]>("/api/accounting/companies") });
  const { data: fys = [] } = useQuery({
    queryKey: ["financial_years", companyId],
    queryFn: () => apiFetch<any[]>(`/api/accounting/financial-years?company_id=${companyId}`),
  });

  const updateSetting = async (key: string, value: string) => {
    await apiFetch("/api/admin/settings", { method: "PUT", body: JSON.stringify({ key, value }) });
    qc.invalidateQueries({ queryKey: ["sys_settings"] });
  };

  const handleRestore = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch("/api/backup/restore", {
      method: "POST",
      headers: { Authorization: `Bearer ${getAccessToken()}` },
      body: fd,
    });
    if (res.ok) setMsg("Database restored successfully. Reloading recommended.");
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">System Settings & Database Backup</h1>
        <p className="text-sm text-slate-500">Manage companies, financial years, global controls, and SQLite backups</p>
      </div>

      {msg && <div className="rounded border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">{msg}</div>}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Global Feature Switches</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            {settings.map((s) => (
              <div key={s.key} className="flex items-center justify-between gap-4 border-b pb-3 last:border-0">
                <div>
                  <div className="text-sm font-medium">{s.key}</div>
                  <div className="text-xs text-slate-500">{s.description}</div>
                </div>
                <Input
                  className="w-28 text-center"
                  defaultValue={s.value}
                  onBlur={(e) => updateSetting(s.key, e.target.value)}
                />
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Database className="h-4 w-4 text-blue-600" />
              Database Backup & Restore
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <p className="text-xs text-slate-600">
              Create a consistent online snapshot of the accounting database or restore from a previous backup.
            </p>
            <div className="flex flex-wrap gap-3">
              <Button onClick={() => downloadFile("/api/backup/download", "tally_erp_backup.db")}>
                <Download className="h-4 w-4" /> Download Backup (.db)
              </Button>
              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">
                <Upload className="h-4 w-4" /> Restore Backup
                <input type="file" accept=".db" className="hidden" onChange={handleRestore} />
              </label>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Companies</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <ul className="divide-y text-sm">
              {companies.map((c) => (
                <li key={c.id} className="py-2 flex justify-between">
                  <span className="font-medium">{c.name}</span>
                  <span className="text-xs text-slate-500">{c.gstin || "No GSTIN"}</span>
                </li>
              ))}
            </ul>
            <form
              className="flex gap-2"
              onSubmit={async (e) => {
                e.preventDefault();
                await apiFetch("/api/accounting/companies", { method: "POST", body: JSON.stringify({ name: compName }) });
                setCompName("");
                qc.invalidateQueries({ queryKey: ["companies"] });
              }}
            >
              <Input placeholder="New Company Name" value={compName} onChange={(e) => setCompName(e.target.value)} required />
              <Button type="submit">Add</Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Financial Years</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <ul className="divide-y text-sm">
              {fys.map((fy) => (
                <li key={fy.id} className="py-2 flex items-center justify-between">
                  <div>
                    <div className="font-medium">{fy.name}</div>
                    <div className="text-xs text-slate-500">{fy.start_date} to {fy.end_date}</div>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={async () => {
                      await apiFetch(`/api/accounting/financial-years/${fy.id}/toggle-close`, { method: "POST" });
                      qc.invalidateQueries({ queryKey: ["financial_years", companyId] });
                    }}
                  >
                    {fy.is_closed ? "Reopen" : "Close FY"}
                  </Button>
                </li>
              ))}
            </ul>
            <form
              className="grid grid-cols-4 gap-2"
              onSubmit={async (e) => {
                e.preventDefault();
                await apiFetch("/api/accounting/financial-years", {
                  method: "POST",
                  body: JSON.stringify({ ...fyForm, company_id: companyId }),
                });
                setFyForm({ name: "", start_date: "", end_date: "" });
                qc.invalidateQueries({ queryKey: ["financial_years", companyId] });
              }}
            >
              <Input placeholder="FY 2027-28" value={fyForm.name} onChange={(e) => setFyForm({ ...fyForm, name: e.target.value })} required />
              <Input type="date" value={fyForm.start_date} onChange={(e) => setFyForm({ ...fyForm, start_date: e.target.value })} required />
              <Input type="date" value={fyForm.end_date} onChange={(e) => setFyForm({ ...fyForm, end_date: e.target.value })} required />
              <Button type="submit">Add FY</Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
