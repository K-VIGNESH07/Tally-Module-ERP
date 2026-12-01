import React, { useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import * as Icons from "lucide-react";
import { apiFetch } from "@/lib/api";
import { DynamicModule, useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

function DynamicIcon({ name, className }: { name: string; className?: string }) {
  const IconComp = (Icons as any)[name] || Icons.Box;
  return <IconComp className={className} />;
}

export function Layout() {
  const { user, logout, companyId, setCompanyId, financialYearId, setFinancialYearId } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [expanded, setExpanded] = useState<Record<number, boolean>>({});
  const [searchTerm, setSearchTerm] = useState("");
  const [showNotif, setShowNotif] = useState(false);

  const { data: companies = [] } = useQuery({
    queryKey: ["companies"],
    queryFn: () => apiFetch<any[]>("/api/accounting/companies"),
  });

  const { data: financialYears = [] } = useQuery({
    queryKey: ["financial_years", companyId],
    queryFn: () => apiFetch<any[]>(`/api/accounting/financial-years?company_id=${companyId}`),
  });

  const { data: notifications = [] } = useQuery({
    queryKey: ["notifications"],
    queryFn: () => apiFetch<any[]>("/api/auth/notifications"),
    refetchInterval: 15000,
  });

  const { data: searchResults = [] } = useQuery({
    queryKey: ["global_search", searchTerm, companyId],
    queryFn: () => apiFetch<any[]>(`/api/search?q=${encodeURIComponent(searchTerm)}&company_id=${companyId}`),
    enabled: searchTerm.trim().length >= 2,
  });

  const unreadCount = notifications.filter((n: any) => !n.is_read).length;

  // Build hierarchical sidebar strictly from backend modules
  const modules = user?.modules || [];
  const topModules = modules.filter((m) => !m.parent_module_id).sort((a, b) => a.nav_order - b.nav_order);
  const childrenByParent: Record<number, DynamicModule[]> = {};
  modules
    .filter((m) => m.parent_module_id)
    .sort((a, b) => a.nav_order - b.nav_order)
    .forEach((m) => {
      if (!childrenByParent[m.parent_module_id!]) childrenByParent[m.parent_module_id!] = [];
      childrenByParent[m.parent_module_id!].push(m);
    });

  const isRouteActive = (path: string) => {
    const full = location.pathname + location.search;
    if (path === "/") return location.pathname === "/";
    return full === path || location.pathname === path.split("?")[0];
  };

  const handleMarkAllRead = async () => {
    await apiFetch("/api/auth/notifications/read-all", { method: "POST" });
    qc.invalidateQueries({ queryKey: ["notifications"] });
  };

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50">
      {/* Dynamic Sidebar */}
      <aside className="no-print flex w-64 shrink-0 flex-col border-r border-slate-200 bg-slate-900 text-slate-100">
        <div className="flex h-14 items-center gap-2.5 border-b border-slate-800 px-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 font-bold text-white">
            TM
          </div>
          <div>
            <div className="text-sm font-bold leading-tight">TallyModular</div>
            <div className="text-[11px] text-slate-400">Dynamic ERP System</div>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-1">
          {topModules.map((mod) => {
            const kids = childrenByParent[mod.id] || [];
            const hasKids = kids.length > 0;
            const childActive = kids.some((k) => isRouteActive(k.route_path));
            const isOpen = expanded[mod.id] ?? (childActive || mod.code === "administration");

            if (!hasKids) {
              return (
                <Link
                  key={mod.id}
                  to={mod.route_path}
                  className={cn(
                    "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                    isRouteActive(mod.route_path)
                      ? "bg-blue-600 text-white"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  )}
                >
                  <DynamicIcon name={mod.icon} className="h-4 w-4 shrink-0" />
                  <span className="truncate">{mod.name}</span>
                </Link>
              );
            }

            return (
              <div key={mod.id} className="space-y-0.5">
                <button
                  type="button"
                  onClick={() => setExpanded((prev) => ({ ...prev, [mod.id]: !isOpen }))}
                  className={cn(
                    "flex w-full items-center justify-between rounded-md px-3 py-2 text-sm font-medium transition-colors",
                    childActive ? "bg-slate-800 text-white" : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  )}
                >
                  <span className="flex items-center gap-2.5 truncate">
                    <DynamicIcon name={mod.icon} className="h-4 w-4 shrink-0" />
                    <span className="truncate">{mod.name}</span>
                  </span>
                  <Icons.ChevronDown
                    className={cn("h-3.5 w-3.5 transition-transform", isOpen ? "rotate-180" : "")}
                  />
                </button>
                {isOpen && (
                  <div className="ml-4 space-y-0.5 border-l border-slate-700 pl-2.5">
                    {kids.map((child) => (
                      <Link
                        key={child.id}
                        to={child.route_path}
                        className={cn(
                          "flex items-center gap-2 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors",
                          isRouteActive(child.route_path)
                            ? "bg-blue-600 text-white"
                            : "text-slate-400 hover:bg-slate-800 hover:text-slate-100"
                        )}
                      >
                        <DynamicIcon name={child.icon} className="h-3.5 w-3.5 shrink-0" />
                        <span className="truncate">{child.name}</span>
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 p-3 text-xs text-slate-400">
          <div className="font-medium text-slate-200">{user?.full_name}</div>
          <div className="truncate text-[11px]">
            {user?.roles.map((r) => r.name).join(", ") || "Custom Access"}
          </div>
          {user?.godown_restricted && (
            <div className="mt-1 text-[10px] text-amber-400">
              Godowns: {user.assigned_godowns.map((g) => g.code).join(", ") || "None"}
            </div>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex flex-1 flex-col overflow-hidden">
        {/* Topbar */}
        <header className="no-print flex h-14 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-5">
          <div className="flex items-center gap-3">
            <select
              aria-label="Company"
              value={companyId}
              onChange={(e) => setCompanyId(Number(e.target.value))}
              className="h-8 rounded-md border border-slate-300 bg-slate-50 px-2.5 text-xs font-medium text-slate-800"
            >
              {companies.map((c: any) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <select
              aria-label="Financial Year"
              value={financialYearId}
              onChange={(e) => setFinancialYearId(Number(e.target.value))}
              className="h-8 rounded-md border border-slate-300 bg-slate-50 px-2.5 text-xs font-medium text-slate-800"
            >
              {financialYears.map((fy: any) => (
                <option key={fy.id} value={fy.id}>
                  {fy.name} {fy.is_closed ? "(Closed)" : ""}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-3">
            {/* Global Search */}
            <div className="relative w-64">
              <Icons.Search className="absolute left-2.5 top-2 h-4 w-4 text-slate-400" />
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Search ledgers, vouchers, items..."
                className="h-8 w-full rounded-md border border-slate-300 bg-slate-50 pl-8 pr-3 text-xs focus:border-blue-500 focus:bg-white focus:outline-none"
              />
              {searchTerm.trim().length >= 2 && searchResults.length > 0 && (
                <div className="absolute right-0 top-9 z-40 w-80 rounded-md border border-slate-200 bg-white p-1 shadow-lg">
                  {searchResults.map((r: any, idx: number) => (
                    <button
                      key={idx}
                      onClick={() => {
                        setSearchTerm("");
                        navigate(r.route);
                      }}
                      className="flex w-full items-center justify-between rounded px-2.5 py-1.5 text-left text-xs hover:bg-slate-100"
                    >
                      <div>
                        <div className="font-medium text-slate-900">{r.title}</div>
                        <div className="text-[11px] text-slate-500">{r.subtitle}</div>
                      </div>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                        {r.type}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Notifications */}
            <div className="relative">
              <button
                onClick={() => setShowNotif(!showNotif)}
                className="relative rounded-md p-2 text-slate-600 hover:bg-slate-100"
              >
                <Icons.Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute right-1 top-1 flex h-4 w-4 items-center justify-center rounded-full bg-red-600 text-[10px] font-bold text-white">
                    {unreadCount}
                  </span>
                )}
              </button>
              {showNotif && (
                <div className="absolute right-0 top-10 z-40 w-80 rounded-lg border border-slate-200 bg-white shadow-xl">
                  <div className="flex items-center justify-between border-b px-3 py-2">
                    <span className="text-xs font-semibold">Notifications</span>
                    <button onClick={handleMarkAllRead} className="text-[11px] text-blue-600 hover:underline">
                      Mark all read
                    </button>
                  </div>
                  <div className="max-h-64 overflow-y-auto divide-y">
                    {notifications.length === 0 ? (
                      <div className="p-4 text-center text-xs text-slate-500">No notifications</div>
                    ) : (
                      notifications.map((n: any) => (
                        <div
                          key={n.id}
                          onClick={() => {
                            setShowNotif(false);
                            if (n.link) navigate(n.link);
                          }}
                          className={cn(
                            "cursor-pointer p-3 text-xs hover:bg-slate-50",
                            !n.is_read && "bg-blue-50/50"
                          )}
                        >
                          <div className="font-semibold text-slate-900">{n.title}</div>
                          <div className="mt-0.5 text-slate-600">{n.message}</div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            <button
              onClick={async () => {
                await logout();
                navigate("/login");
              }}
              className="flex items-center gap-1.5 rounded-md border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              <Icons.LogOut className="h-3.5 w-3.5" />
              Logout
            </button>
          </div>
        </header>

        {/* Page Body */}
        <main className="flex-1 overflow-y-auto p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
