"use client";

import React, { useCallback, useMemo, useState } from "react";
import {
  BarChart3,
  CheckCircle2,
  Database,
  Download,
  Loader2,
  Play,
  ShieldCheck,
  Sparkles,
  Table2,
  Upload,
} from "lucide-react";
import EChartsRenderer from "@/components/EChartsRenderer";
import type { ChartConfig } from "@/lib/api/types";
import {
  runLocalDuckDbQuery,
  syncLocalTablesToDuckDb,
  type LocalSqlResult,
  type RegisteredDuckDbTable,
} from "@/lib/local/duckdbWasm";
import { rowsToCsvText } from "@/lib/local/fileParser";
import type { LocalFileEntry } from "./types";

interface LocalSqlPanelProps {
  localFiles: LocalFileEntry[];
  onLoadDemo: () => Promise<LocalFileEntry>;
  onSwitchToUpload?: () => void;
}

function buildAutoChart(result: LocalSqlResult): ChartConfig | null {
  if (!result.rows.length || result.columns.length < 2) return null;
  const cols = result.columns;
  const firstSample = result.rows.slice(0, 20);
  const numCols = cols.filter((c) => {
    const vals = firstSample.map((r) => r[c]).filter((v) => v != null && v !== "");
    return vals.length > 0 && vals.every((v) => !Number.isNaN(Number(v)));
  });
  const labelCol = cols.find((c) => !numCols.includes(c)) || cols[0];
  const metricCol = numCols.find((c) => c !== labelCol);
  if (!metricCol) return null;

  const sliced = result.rows.slice(0, 24);
  return {
    type: "bar",
    title: `${metricCol} by ${labelCol}`,
    xAxis: { data: sliced.map((r) => String(r[labelCol] ?? "null")) },
    series: [
      {
        name: metricCol,
        type: "bar",
        data: sliced.map((r) => Number(r[metricCol] ?? 0)),
      },
    ],
  };
}

function downloadCsv(columns: string[], rows: Record<string, unknown>[], filename = "duckdb_wasm_result.csv") {
  const csv = "\uFEFF" + rowsToCsvText(columns, rows);
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export default function LocalSqlPanel({ localFiles, onLoadDemo, onSwitchToUpload }: LocalSqlPanelProps) {
  const [status, setStatus] = useState("待机 · 按需懒加载（零服务端磁盘占用）");
  const [engineReady, setEngineReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [tables, setTables] = useState<RegisteredDuckDbTable[]>([]);
  const [sql, setSql] = useState("");
  const [readOnly, setReadOnly] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<LocalSqlResult | null>(null);
  const [viewTab, setViewTab] = useState<"table" | "chart">("table");
  const [demoLoading, setDemoLoading] = useState(false);

  const queryableFiles = useMemo(
    () => localFiles.filter((f) => f.ext === ".parquet" || (typeof f.csvText === "string" && f.csvText.length > 0)),
    [localFiles]
  );

  const autoChart = useMemo(() => (result ? buildAutoChart(result) : null), [result]);

  const execute = useCallback(
    async (overrideSql?: string, extraFiles?: LocalFileEntry[]) => {
      const filesToUse = extraFiles ?? queryableFiles;
      if (!filesToUse.length) {
        setError("请先在左侧「仅本地（零上传）」模式下拖入 CSV / TSV / Excel / JSON / Parquet，或点击下方加载示例数据。");
        return;
      }
      setBusy(true);
      setError(null);
      try {
        const synced = await syncLocalTablesToDuckDb(filesToUse, (msg) => setStatus(msg));
        setTables(synced);
        setEngineReady(true);
        const targetSql =
          (overrideSql ?? sql).trim() ||
          `SELECT * FROM "${synced[0].tableName}" LIMIT 20;`;
        if (!overrideSql && !sql.trim()) setSql(targetSql);
        setStatus("正在浏览器执行只读 SQL...");
        const res = await runLocalDuckDbQuery(targetSql, { readOnly });
        setResult(res);
        setStatus(`DuckDB-WASM 就绪 · 本次 ${res.durationMs}ms · 0 字节上传`);
        if (buildAutoChart(res)) {
          setViewTab((prev) => prev);
        } else {
          setViewTab("table");
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "查询执行失败");
        setStatus("执行出错");
      } finally {
        setBusy(false);
      }
    },
    [queryableFiles, readOnly, sql]
  );

  const handleLoadDemo = async () => {
    setDemoLoading(true);
    setError(null);
    try {
      const demo = await onLoadDemo();
      const firstCol = demo.preview.columns[2] || demo.preview.columns[0] || "state";
      const numCol = demo.preview.columns[5] || demo.preview.columns[4] || "";
      const sampleSql = numCol
        ? `SELECT "${firstCol}", COUNT(*) AS row_cnt, ROUND(SUM("${numCol}"), 2) AS total_gmv\nFROM "${demo.tableName}"\nGROUP BY 1\nORDER BY total_gmv DESC\nLIMIT 10;`
        : `SELECT * FROM "${demo.tableName}" LIMIT 20;`;
      setSql(sampleSql);
      await execute(sampleSql, [demo, ...queryableFiles]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "加载示例失败");
    } finally {
      setDemoLoading(false);
    }
  };

  const applyTemplate = (kind: "head" | "count" | "group") => {
    const t = tables[0]?.tableName || queryableFiles[0]?.tableName;
    if (!t) return;
    const cols = tables[0]?.columns || queryableFiles[0]?.preview.columns || [];
    const next =
      kind === "head"
        ? `SELECT * FROM "${t}" LIMIT 20;`
        : kind === "count"
        ? `SELECT COUNT(*) AS total_rows FROM "${t}";`
        : (() => {
            const cat = cols[2] || cols[0];
            const num = cols.find((c, i) => i > 0 && c !== cat && (c.includes("gmv") || c.includes("amount") || c.includes("price") || c.includes("order")));
            return num
              ? `SELECT "${cat}", COUNT(*) AS cnt, ROUND(SUM("${num}"), 2) AS sum_val\nFROM "${t}"\nGROUP BY 1\nORDER BY sum_val DESC\nLIMIT 10;`
              : `SELECT "${cat}", COUNT(*) AS cnt\nFROM "${t}"\nGROUP BY 1\nORDER BY cnt DESC\nLIMIT 10;`;
          })();
    setSql(next);
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto bg-white px-4 py-5 sm:px-6">
      <div className="mx-auto w-full max-w-[920px] space-y-4">
        {/* Status Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-zinc-200/85 bg-[#fafbfc] px-4 py-3">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-600 to-teal-600 text-white shadow-sm">
              <Database size={16} />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h2 className="text-[14px] font-semibold text-zinc-950">DuckDB-WASM 本地 SQL 引擎</h2>
                <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 font-mono text-[10px] font-medium text-emerald-700">
                  <span className={`h-1.5 w-1.5 rounded-full ${engineReady ? "bg-emerald-500" : "bg-amber-400"}`} />
                  零上传
                </span>
              </div>
              <p className="truncate text-[11.5px] text-zinc-500">{status}</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setReadOnly((v) => !v)}
              className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-[11.5px] font-medium transition-colors ${
                readOnly
                  ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                  : "border-amber-200 bg-amber-50 text-amber-700"
              }`}
              title="切换客户端只读校验"
            >
              <ShieldCheck size={12.5} />
              {readOnly ? "仅只读" : "允许写表"}
            </button>
            <button
              type="button"
              disabled={busy || demoLoading}
              onClick={() => void handleLoadDemo()}
              className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-[11.5px] font-medium text-zinc-700 transition-colors hover:bg-zinc-50 disabled:opacity-50"
            >
              {demoLoading ? <Loader2 size={12} className="animate-spin" /> : <Sparkles size={12} className="text-blue-600" />}
              示例数据
            </button>
          </div>
        </div>

        {/* Mounted Local Tables */}
        <div className="flex flex-wrap items-center gap-1.5 text-[11.5px]">
          <span className="mr-1 text-zinc-400">本地表:</span>
          {queryableFiles.length === 0 ? (
            <button
              type="button"
              onClick={onSwitchToUpload}
              className="inline-flex items-center gap-1.5 rounded-lg border border-dashed border-zinc-300 bg-zinc-50 px-2.5 py-1 text-zinc-500 hover:border-blue-400 hover:text-blue-700"
            >
              <Upload size={11.5} /> 从左侧添加 CSV / Excel / JSON / Parquet
            </button>
          ) : (
            queryableFiles.map((f) => {
              const reg = tables.find((t) => t.tableName === f.tableName);
              return (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setSql(`SELECT * FROM "${f.tableName}" LIMIT 20;`)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-2.5 py-1 font-mono text-[11px] text-zinc-700 shadow-[0_1px_2px_rgba(15,23,42,0.03)] transition-colors hover:border-blue-300 hover:text-blue-700"
                  title={`点击填入查询 (${f.filename})`}
                >
                  <Table2 size={11.5} className="text-emerald-600" />
                  <span>{f.tableName}</span>
                  <span className="text-[10px] tabular-nums text-zinc-400">
                    {reg ? `${reg.rowCount.toLocaleString()} 行` : f.preview.shape ? `${f.preview.shape[0]} 行` : f.ext}
                  </span>
                </button>
              );
            })
          )}
        </div>

        {/* Dark Obsidian SQL Editor */}
        <div className="overflow-hidden rounded-2xl border border-zinc-800/90 bg-[#0b101b] shadow-[0_8px_28px_-12px_rgba(11,16,27,0.45)]">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.07] px-4 py-2 text-[11px]">
            <div className="flex items-center gap-2 font-mono text-slate-400">
              <span>local_query.sql</span>
              <span className="rounded bg-white/[0.06] px-1.5 py-0.5 text-[10px] text-emerald-400">DuckDB-WASM</span>
            </div>
            <div className="flex items-center gap-1.5">
              {(
                [
                  { id: "head", label: "前 20 行" },
                  { id: "count", label: "行数" },
                  { id: "group", label: "分组 Top 10" },
                ] as const
              ).map((tpl) => (
                <button
                  key={tpl.id}
                  type="button"
                  onClick={() => applyTemplate(tpl.id)}
                  className="rounded px-2 py-0.5 text-[10.5px] text-slate-400 transition-colors hover:bg-white/[0.08] hover:text-white"
                >
                  {tpl.label}
                </button>
              ))}
            </div>
          </div>

          <textarea
            value={sql}
            onChange={(e) => setSql(e.target.value)}
            onKeyDown={(e) => {
              if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
                e.preventDefault();
                void execute();
              }
            }}
            placeholder={
              queryableFiles.length
                ? `SELECT * FROM "${queryableFiles[0].tableName}" LIMIT 20;`
                : "先点击右上角「示例数据」或在左侧添加本地 CSV / Excel / Parquet 文件..."
            }
            spellCheck={false}
            className="code-editor min-h-[140px] w-full resize-y bg-transparent px-4 py-3 text-slate-100 placeholder:text-slate-600"
          />

          <div className="flex items-center justify-between border-t border-white/[0.07] px-4 py-2.5">
            <span className="font-mono text-[10.5px] text-slate-500">Ctrl / ⌘ + Enter 执行 · 全程不经过后端</span>
            <button
              type="button"
              disabled={busy}
              onClick={() => void execute()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-1.5 text-[12px] font-medium text-white shadow-sm transition-colors hover:bg-blue-500 disabled:opacity-50"
            >
              {busy ? <Loader2 size={13} className="animate-spin" /> : <Play size={12.5} fill="currentColor" />}
              运行 SQL
            </button>
          </div>
        </div>

        {error && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[12.5px] text-rose-700">
            {error}
          </div>
        )}

        {/* Result Card */}
        {result && (
          <div className="overflow-hidden rounded-2xl border border-zinc-200/90 bg-white shadow-[0_2px_10px_-4px_rgba(15,23,42,0.06)]">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-200/80 bg-[#f8f9fb] px-4">
              <div className="flex items-center gap-4">
                <button
                  type="button"
                  onClick={() => setViewTab("table")}
                  className={`relative flex items-center gap-1.5 py-2.5 text-[12px] font-medium ${
                    viewTab === "table" ? "text-zinc-950" : "text-zinc-400 hover:text-zinc-700"
                  }`}
                >
                  <Table2 size={13} /> 数据表 ({result.rowCount.toLocaleString()})
                  {viewTab === "table" && <span className="absolute inset-x-0 bottom-0 h-[2px] rounded-full bg-blue-600" />}
                </button>
                {autoChart && (
                  <button
                    type="button"
                    onClick={() => setViewTab("chart")}
                    className={`relative flex items-center gap-1.5 py-2.5 text-[12px] font-medium ${
                      viewTab === "chart" ? "text-zinc-950" : "text-zinc-400 hover:text-zinc-700"
                    }`}
                  >
                    <BarChart3 size={13} /> 自动图表
                    {viewTab === "chart" && <span className="absolute inset-x-0 bottom-0 h-[2px] rounded-full bg-blue-600" />}
                  </button>
                )}
              </div>

              <div className="flex items-center gap-3 py-1.5">
                <span className="inline-flex items-center gap-1 font-mono text-[10.5px] text-emerald-700">
                  <CheckCircle2 size={11.5} /> {result.durationMs}ms · 0B 上传
                </span>
                <button
                  type="button"
                  onClick={() => downloadCsv(result.columns, result.rows)}
                  className="inline-flex items-center gap-1 rounded-md border border-zinc-200 bg-white px-2 py-1 text-[11px] font-medium text-zinc-600 hover:bg-zinc-50 hover:text-zinc-950"
                >
                  <Download size={11} /> 导出 CSV
                </button>
              </div>
            </div>

            {viewTab === "chart" && autoChart ? (
              <div className="p-4">
                <p className="mb-2 text-[12.5px] font-semibold text-zinc-900">{autoChart.title}</p>
                <EChartsRenderer option={autoChart} style={{ height: "320px" }} />
              </div>
            ) : (
              <div className="max-h-[380px] overflow-auto">
                <table className="w-full border-collapse text-left text-[12px] tabular-nums">
                  <thead className="sticky top-0 bg-zinc-50">
                    <tr>
                      {result.columns.map((c) => (
                        <th key={c} className="whitespace-nowrap border-b border-zinc-200 px-3.5 py-2 text-[11px] font-medium text-zinc-500">
                          {c}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-100 font-mono text-zinc-700">
                    {result.rows.map((r, i) => (
                      <tr key={i} className="hover:bg-blue-50/30">
                        {result.columns.map((c) => (
                          <td key={c} className="whitespace-nowrap px-3.5 py-2">
                            {r[c] == null ? <span className="text-zinc-300">null</span> : String(r[c])}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
                {result.truncated && (
                  <p className="border-t border-zinc-100 bg-zinc-50 px-4 py-2 text-[11px] text-zinc-500">
                    当前展示前 {result.rows.length} 行（共 {result.rowCount.toLocaleString()} 行）。
                  </p>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
