import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { apiFetch, downloadFile } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatCurrency } from "@/lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Select } from "@/components/ui/primitives";
import { Download, Printer } from "lucide-react";

export function ReportsPage() {
  const [params] = useSearchParams();
  const initialReport = params.get("report") || "trial_balance";
  const [report, setReport] = useState(initialReport);
  const [selectedLedgerId, setSelectedLedgerId] = useState<string>("");
  const { companyId, financialYearId, hasPermission } = useAuth();

  useEffect(() => {
    const r = params.get("report");
    if (r) setReport(r);
  }, [params]);

  const { data: tb } = useQuery({
    queryKey: ["rep_tb", companyId, financialYearId],
    queryFn: () => apiFetch<any>(`/api/reports/trial-balance?company_id=${companyId}&financial_year_id=${financialYearId}`),
    enabled: report === "trial_balance" && hasPermission("trial_balance", "view"),
  });

  const { data: pnl } = useQuery({
    queryKey: ["rep_pnl", companyId, financialYearId],
    queryFn: () => apiFetch<any>(`/api/reports/profit-loss?company_id=${companyId}&financial_year_id=${financialYearId}`),
    enabled: report === "pnl" && hasPermission("profit_loss", "view"),
  });

  const { data: bs } = useQuery({
    queryKey: ["rep_bs", companyId, financialYearId],
    queryFn: () => apiFetch<any>(`/api/reports/balance-sheet?company_id=${companyId}&financial_year_id=${financialYearId}`),
    enabled: report === "balance_sheet" && hasPermission("balance_sheet", "view"),
  });

  const { data: cf } = useQuery({
    queryKey: ["rep_cf", companyId, financialYearId],
    queryFn: () => apiFetch<any>(`/api/reports/cash-flow?company_id=${companyId}&financial_year_id=${financialYearId}`),
    enabled: report === "cash_flow" && hasPermission("cash_flow", "view"),
  });

  const { data: dayBook = [] } = useQuery({
    queryKey: ["rep_daybook", companyId, financialYearId],
    queryFn: () => apiFetch<any[]>(`/api/reports/day-book?company_id=${companyId}&financial_year_id=${financialYearId}`),
    enabled: report === "registers" && hasPermission("registers", "view"),
  });

  const { data: outstanding } = useQuery({
    queryKey: ["rep_outstanding", companyId],
    queryFn: () => apiFetch<any>(`/api/reports/outstanding?company_id=${companyId}`),
    enabled: report === "registers" && hasPermission("registers", "view"),
  });

  const { data: ledgers = [] } = useQuery({
    queryKey: ["ledgers_rep", companyId],
    queryFn: () => apiFetch<any[]>(`/api/accounting/ledgers?company_id=${companyId}`).catch(() => []),
    enabled: report === "registers",
  });

  const activeLedger = selectedLedgerId || (ledgers[0]?.id ? String(ledgers[0].id) : "");
  const { data: genLedger } = useQuery({
    queryKey: ["rep_gl", activeLedger, companyId, financialYearId],
    queryFn: () => apiFetch<any>(`/api/reports/general-ledger?ledger_id=${activeLedger}&company_id=${companyId}&financial_year_id=${financialYearId}`),
    enabled: report === "registers" && !!activeLedger,
  });

  const { data: stockRep } = useQuery({
    queryKey: ["rep_stock", companyId],
    queryFn: () => apiFetch<any>(`/api/reports/stock?company_id=${companyId}`),
    enabled: report === "stock" && hasPermission("stock_reports", "view"),
  });

  const exportMap: Record<string, string> = {
    trial_balance: "trial_balance",
    pnl: "profit_loss",
    balance_sheet: "balance_sheet",
    registers: "day_book",
    stock: "stock_summary",
  };
  const exportName = exportMap[report];

  return (
    <div className="space-y-6">
      <div className="no-print flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Financial & Stock Reports</h1>
          <p className="text-sm text-slate-500">Live reports computed directly from posted double-entry accounting transactions</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Select className="w-48" value={report} onChange={(e) => setReport(e.target.value)}>
            {hasPermission("trial_balance", "view") && <option value="trial_balance">Trial Balance</option>}
            {hasPermission("profit_loss", "view") && <option value="pnl">Profit & Loss</option>}
            {hasPermission("balance_sheet", "view") && <option value="balance_sheet">Balance Sheet</option>}
            {hasPermission("cash_flow", "view") && <option value="cash_flow">Cash Flow</option>}
            {hasPermission("registers", "view") && <option value="registers">Day Book, Ledger & Outstanding</option>}
            {hasPermission("stock_reports", "view") && <option value="stock">Stock & Godown Reports</option>}
          </Select>
          {exportName && (
            <>
              <Button size="sm" variant="outline" onClick={() => downloadFile(`/api/reports/export/${exportName}?fmt=xlsx&company_id=${companyId}&financial_year_id=${financialYearId}`, `${exportName}.xlsx`)}>
                <Download className="h-3.5 w-3.5" /> Excel
              </Button>
              <Button size="sm" variant="outline" onClick={() => downloadFile(`/api/reports/export/${exportName}?fmt=pdf&company_id=${companyId}&financial_year_id=${financialYearId}`, `${exportName}.pdf`)}>
                <Download className="h-3.5 w-3.5" /> PDF
              </Button>
            </>
          )}
          <Button size="sm" variant="outline" onClick={() => window.print()}><Printer className="h-3.5 w-3.5" /> Print</Button>
        </div>
      </div>

      {report === "trial_balance" && tb && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Trial Balance</CardTitle>
            <Badge variant={tb.is_balanced ? "success" : "destructive"}>{tb.is_balanced ? "Balanced" : "Out of Balance"}</Badge>
          </CardHeader>
          <CardContent className="p-0 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
                <tr>
                  <th className="px-4 py-2.5">Ledger</th>
                  <th className="px-4 py-2.5">Group</th>
                  <th className="px-4 py-2.5 text-right">Period Debit</th>
                  <th className="px-4 py-2.5 text-right">Period Credit</th>
                  <th className="px-4 py-2.5 text-right">Closing Debit</th>
                  <th className="px-4 py-2.5 text-right">Closing Credit</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {tb.rows.map((r: any) => (
                  <tr key={r.ledger_id}>
                    <td className="px-4 py-2 font-medium">{r.ledger_name}</td>
                    <td className="px-4 py-2 text-xs text-slate-500">{r.group_name}</td>
                    <td className="px-4 py-2 text-right font-mono">{formatCurrency(r.period_debit)}</td>
                    <td className="px-4 py-2 text-right font-mono">{formatCurrency(r.period_credit)}</td>
                    <td className="px-4 py-2 text-right font-mono font-semibold">{formatCurrency(r.closing_debit)}</td>
                    <td className="px-4 py-2 text-right font-mono font-semibold">{formatCurrency(r.closing_credit)}</td>
                  </tr>
                ))}
                <tr className="bg-slate-100 font-bold">
                  <td colSpan={4} className="px-4 py-2.5">GRAND TOTAL</td>
                  <td className="px-4 py-2.5 text-right font-mono">{formatCurrency(tb.total_debit)}</td>
                  <td className="px-4 py-2.5 text-right font-mono">{formatCurrency(tb.total_credit)}</td>
                </tr>
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      {report === "pnl" && pnl && (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <Card>
            <CardHeader><CardTitle>Expenses</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-sm">
              {[...pnl.direct_expenses, ...pnl.indirect_expenses].map((e: any, i: number) => (
                <div key={i} className="flex justify-between border-b pb-1">
                  <span>{e.ledger_name} <span className="text-xs text-slate-400">({e.group_name})</span></span>
                  <span className="font-mono">{formatCurrency(e.amount)}</span>
                </div>
              ))}
              <div className="flex justify-between pt-2 font-bold">
                <span>Gross Profit</span>
                <span className="font-mono">{formatCurrency(pnl.gross_profit)}</span>
              </div>
              <div className="flex justify-between font-bold text-blue-700">
                <span>Net Profit / (Loss)</span>
                <span className="font-mono">{formatCurrency(pnl.net_profit)}</span>
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Income</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-sm">
              {[...pnl.direct_income, ...pnl.indirect_income].map((e: any, i: number) => (
                <div key={i} className="flex justify-between border-b pb-1">
                  <span>{e.ledger_name} <span className="text-xs text-slate-400">({e.group_name})</span></span>
                  <span className="font-mono">{formatCurrency(e.amount)}</span>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      )}

      {report === "balance_sheet" && bs && (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <Card>
            <CardHeader><CardTitle>Liabilities & Capital</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-sm">
              {bs.liabilities.map((l: any, i: number) => (
                <div key={i} className="flex justify-between border-b pb-1">
                  <span>{l.ledger_name}</span>
                  <span className="font-mono">{formatCurrency(l.amount)}</span>
                </div>
              ))}
              <div className="flex justify-between pt-2 font-bold">
                <span>Total Liabilities</span>
                <span className="font-mono">{formatCurrency(bs.total_liabilities)}</span>
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Assets</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-sm">
              {bs.assets.map((a: any, i: number) => (
                <div key={i} className="flex justify-between border-b pb-1">
                  <span>{a.ledger_name}</span>
                  <span className="font-mono">{formatCurrency(a.amount)}</span>
                </div>
              ))}
              <div className="flex justify-between pt-2 font-bold">
                <span>Total Assets</span>
                <span className="font-mono">{formatCurrency(bs.total_assets)}</span>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {report === "cash_flow" && cf && (
        <Card>
          <CardHeader><CardTitle>Cash Flow Statement</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-4 gap-4 text-sm">
              <div className="rounded bg-slate-50 p-3"><div className="text-xs text-slate-500">Opening</div><div className="font-bold font-mono">{formatCurrency(cf.opening_cash_bank)}</div></div>
              <div className="rounded bg-emerald-50 p-3"><div className="text-xs text-emerald-700">Total Inflow</div><div className="font-bold font-mono text-emerald-700">{formatCurrency(cf.total_inflow)}</div></div>
              <div className="rounded bg-rose-50 p-3"><div className="text-xs text-rose-700">Total Outflow</div><div className="font-bold font-mono text-rose-700">{formatCurrency(cf.total_outflow)}</div></div>
              <div className="rounded bg-blue-50 p-3"><div className="text-xs text-blue-700">Closing Balance</div><div className="font-bold font-mono text-blue-700">{formatCurrency(cf.closing_cash_bank)}</div></div>
            </div>
          </CardContent>
        </Card>
      )}

      {report === "registers" && (
        <div className="space-y-6">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>General Ledger Statement</CardTitle>
              <Select className="w-64" value={activeLedger} onChange={(e) => setSelectedLedgerId(e.target.value)}>
                {ledgers.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
              </Select>
            </CardHeader>
            <CardContent className="p-0 overflow-x-auto">
              {genLedger && (
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 uppercase text-slate-500 border-b">
                    <tr>
                      <th className="px-4 py-2">Date</th>
                      <th className="px-4 py-2">Voucher</th>
                      <th className="px-4 py-2">Narration</th>
                      <th className="px-4 py-2 text-right">Debit</th>
                      <th className="px-4 py-2 text-right">Credit</th>
                      <th className="px-4 py-2 text-right">Balance</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {genLedger.entries.map((e: any, idx: number) => (
                      <tr key={idx}>
                        <td className="px-4 py-2">{e.date}</td>
                        <td className="px-4 py-2 font-medium">{e.voucher_number}</td>
                        <td className="px-4 py-2">{e.narration}</td>
                        <td className="px-4 py-2 text-right font-mono">{e.debit ? formatCurrency(e.debit) : "-"}</td>
                        <td className="px-4 py-2 text-right font-mono">{e.credit ? formatCurrency(e.credit) : "-"}</td>
                        <td className="px-4 py-2 text-right font-mono font-semibold">{formatCurrency(e.running_balance)} {e.running_type}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle>Day Book (Posted Vouchers)</CardTitle></CardHeader>
            <CardContent className="p-0 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 uppercase text-slate-500 border-b">
                  <tr>
                    <th className="px-4 py-2">Date</th>
                    <th className="px-4 py-2">Voucher #</th>
                    <th className="px-4 py-2">Type</th>
                    <th className="px-4 py-2">Narration</th>
                    <th className="px-4 py-2 text-right">Amount</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {dayBook.map((d) => (
                    <tr key={d.id}>
                      <td className="px-4 py-2">{d.date}</td>
                      <td className="px-4 py-2 font-medium">{d.voucher_number}</td>
                      <td className="px-4 py-2">{d.voucher_type}</td>
                      <td className="px-4 py-2">{d.narration || "-"}</td>
                      <td className="px-4 py-2 text-right font-mono">{formatCurrency(d.total_amount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>

          {outstanding && (
            <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
              <Card>
                <CardHeader><CardTitle>Outstanding Receivables</CardTitle></CardHeader>
                <CardContent className="text-xs space-y-2">
                  {outstanding.receivables.map((r: any, i: number) => (
                    <div key={i} className="flex justify-between border-b pb-1">
                      <span>{r.invoice_number} — {r.party_name}</span>
                      <span className="font-mono font-semibold">{formatCurrency(r.outstanding)}</span>
                    </div>
                  ))}
                </CardContent>
              </Card>
              <Card>
                <CardHeader><CardTitle>Outstanding Payables</CardTitle></CardHeader>
                <CardContent className="text-xs space-y-2">
                  {outstanding.payables.map((p: any, i: number) => (
                    <div key={i} className="flex justify-between border-b pb-1">
                      <span>{p.invoice_number} — {p.party_name}</span>
                      <span className="font-mono font-semibold">{formatCurrency(p.outstanding)}</span>
                    </div>
                  ))}
                </CardContent>
              </Card>
            </div>
          )}
        </div>
      )}

      {report === "stock" && stockRep && (
        <div className="space-y-6">
          <Card>
            <CardHeader><CardTitle>Stock Summary</CardTitle></CardHeader>
            <CardContent className="p-0">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
                  <tr>
                    <th className="px-4 py-2.5">Item</th>
                    <th className="px-4 py-2.5">SKU</th>
                    <th className="px-4 py-2.5 text-right">Qty</th>
                    <th className="px-4 py-2.5 text-right">Value</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {stockRep.stock_summary.map((s: any) => (
                    <tr key={s.stock_item_id}>
                      <td className="px-4 py-2 font-medium">{s.name}</td>
                      <td className="px-4 py-2 font-mono text-xs">{s.sku}</td>
                      <td className="px-4 py-2 text-right font-mono">{s.quantity_on_hand} {s.unit}</td>
                      <td className="px-4 py-2 text-right font-mono">{formatCurrency(s.stock_value)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle>Godown-wise Stock Report</CardTitle></CardHeader>
            <CardContent className="p-0">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b">
                  <tr>
                    <th className="px-4 py-2.5">Godown</th>
                    <th className="px-4 py-2.5">Item</th>
                    <th className="px-4 py-2.5 text-right">Qty</th>
                    <th className="px-4 py-2.5 text-right">Value</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {stockRep.godown_wise.map((g: any, idx: number) => (
                    <tr key={idx}>
                      <td className="px-4 py-2 font-medium">{g.godown_name}</td>
                      <td className="px-4 py-2">{g.item_name}</td>
                      <td className="px-4 py-2 text-right font-mono">{g.quantity} {g.unit}</td>
                      <td className="px-4 py-2 text-right font-mono">{formatCurrency(g.value)}</td>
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
