"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  ChevronDown,
  ChevronRight,
  Database,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Table2,
} from "lucide-react";
import { getMetricsSummary, getMetricsTraces, getSemanticOverview } from "@/lib/api/client";
import { useAuth } from "@/lib/contexts/AuthContext";

interface MetricsSummary {
  total_runs: number;
  success_rate: number;
  p50_ms: number;
  p95_ms: number;
  avg_ms: number;
  total_tokens: number;
  guardrail_blocks: number;
  rag_hit_rate: number;
  intents: Record<string, number>;
  langfuse_enabled: boolean;
}

interface TraceSpan {
  name: string;
  status: string;
  duration_ms: number;
  tokens: number;
}

interface TraceItem {
  trace_id: string;
  mode: string;
  query: string;
  intent: string | null;
  status: string;
  sandbox_mode: string | null;
  guardrail_blocked: boolean;
  rag_hits: number;
  total_tokens: number;
  total_ms: number;
  created_at: string;
  spans: TraceSpan[];
}

interface SemanticOverview {
  engine: string;
  duckdb_ready: boolean;
  tables: { name: string; row_count: number | null; description: string }[];
  metrics: { id: string; name: string; description: string }[];
}

function StatusDot({ status }: { status: string }) {
  const cls =
    status === "ok"
      ? "bg-emerald-500"
      : status === "interrupted"
      ? "bg-amber-500"
      : "bg-rose-500";
  return <span className={`inline-block h-1.5 w-1.5 shrink-0 rounded-full ${cls}`} />;
}

export default function ObservabilityPage() {
  const { user, isInitialized } = useAuth();
  const [summary, setSummary] = useState<MetricsSummary | null>(null);
  const [traces, setTraces] = useState<TraceItem[]>([]);
  const [semantic, setSemantic] = useState<SemanticOverview | null>(null);
  const [expandedTrace, setExpandedTrace] = useState<string | null>(null);
  const [catalogTab, setCatalogTab] = useState<"tables" | "metrics">("tables");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const isAdmin = user?.role === "admin";

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const sem = await getSemanticOverview();
      setSemantic(sem);
      if (isAdmin) {
        const [sum, tr] = await Promise.all([getMetricsSummary(), getMetricsTraces(30)]);
        setSummary(sum);
        setTraces(tr.traces || []);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }, [isAdmin]);

  useEffect(() => {
    if (!isInitialized) return;
    const t = window.setTimeout(() => {
      void loadAll();
    }, 0);
    return () => window.clearTimeout(t);
  }, [isInitialized, loadAll]);

  const totalRows = semantic?.tables.reduce((acc, t) => acc + (t.row_count || 0), 0) || 0;

  return (
    <div className="min-h-screen bg-[#f2f4f7] text-zinc-950">
      {/* Frosted Hairline Header */}
      <header className="sticky top-0 z-20 border-b border-zinc-200/80 bg-white/85 backdrop-blur-xl">
        <div className="mx-auto flex h-[52px] max-w-6xl items-center justify-between gap-4 px-5">
          <div className="flex min-w-0 items-center gap-3">
            <Link
              href="/workspace"
              className="inline-flex items-center gap-1.5 rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-[12px] font-medium text-zinc-600 transition-colors hover:bg-zinc-50 hover:text-zinc-950"
            >
              <ArrowLeft size={13} /> 工作台
            </Link>
            <div className="hidden h-4 w-px bg-zinc-200 sm:block" />
            <div className="flex min-w-0 items-center gap-2">
              <span className="text-[13.5px] font-semibold tracking-tight text-zinc-950">
                可观测性
              </span>
              <span className="hidden font-mono text-[10.5px] text-zinc-400 sm:inline">
                Traces · Guardrails · Semantic Layer
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {summary && (
              <span className="hidden items-center gap-1.5 rounded-md border border-zinc-200 bg-zinc-50 px-2 py-1 font-mono text-[10.5px] text-zinc-500 md:inline-flex">
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    summary.langfuse_enabled ? "bg-emerald-500" : "bg-zinc-400"
                  }`}
                />
                {summary.langfuse_enabled ? "Langfuse 已连接" : "SQLite Trace Store"}
              </span>
            )}
            <button
              type="button"
              onClick={() => void loadAll()}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-md bg-zinc-950 px-3 py-1.5 text-[12px] font-medium text-white transition-colors hover:bg-zinc-800 disabled:opacity-50"
            >
              <RefreshCw size={12.5} className={loading ? "animate-spin" : ""} /> 刷新
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-5 py-6">
        {error && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[12.5px] text-rose-700">
            {error}
          </div>
        )}

        {/* Elevated KPI Strip */}
        {summary && (
          <section className="overflow-hidden rounded-2xl border border-zinc-200/85 bg-white shadow-[0_2px_10px_-4px_rgba(15,23,42,0.06)]">
            <div className="grid grid-cols-2 divide-y divide-zinc-200/70 sm:grid-cols-3 lg:grid-cols-5 lg:divide-x lg:divide-y-0">
              {[
                { label: "累计分析请求", value: summary.total_runs.toLocaleString(), sub: `${summary.total_tokens.toLocaleString()} tokens`, accent: "bg-blue-500" },
                { label: "执行成功率", value: `${summary.success_rate}%`, sub: "含 HITL 暂停恢复", accent: "bg-emerald-500" },
                { label: "P50 延迟", value: `${summary.p50_ms}ms`, sub: `Avg ${summary.avg_ms}ms`, accent: "bg-sky-500" },
                { label: "P95 延迟", value: `${summary.p95_ms}ms`, sub: "端到端 SSE 耗时", accent: "bg-indigo-500" },
                { label: "AST 拦截 / RAG 命中", value: `${summary.guardrail_blocks} / ${summary.rag_hit_rate}%`, sub: "SQLGlot 只读护栏", accent: "bg-amber-500" },
              ].map((item) => (
                <div key={item.label} className="relative p-4 transition-colors hover:bg-zinc-50/70">
                  <div className="flex items-center gap-1.5">
                    <span className={`h-1.5 w-1.5 rounded-full ${item.accent}`} />
                    <p className="text-[11px] font-medium text-zinc-500">{item.label}</p>
                  </div>
                  <p className="mt-2 font-mono text-[21px] font-semibold tracking-tight tabular-nums text-zinc-950">
                    {item.value}
                  </p>
                  <p className="mt-0.5 font-mono text-[10.5px] text-zinc-400">{item.sub}</p>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* Traces Table with Horizontal Waterfall Mini-Bars (Langfuse style) */}
        {user?.role === "admin" ? (
          <section className="overflow-hidden rounded-2xl border border-zinc-200/85 bg-white shadow-[0_2px_10px_-4px_rgba(15,23,42,0.06)]">
            <div className="flex items-center justify-between border-b border-zinc-200/80 px-5 py-3.5">
              <div>
                <h2 className="text-[13.5px] font-semibold text-zinc-950">最近执行 Traces</h2>
                <p className="text-[11.5px] text-zinc-400">点击任意行展开 Span 瀑布耗时分布（最多 30 条）</p>
              </div>
              {summary?.intents && Object.keys(summary.intents).length > 0 && (
                <div className="hidden flex-wrap items-center gap-1.5 md:flex">
                  {Object.entries(summary.intents).map(([intent, count]) => (
                    <span
                      key={intent}
                      className="rounded border border-zinc-200 bg-zinc-50 px-2 py-0.5 font-mono text-[10px] text-zinc-600"
                    >
                      {intent}: {count}
                    </span>
                  ))}
                </div>
              )}
            </div>

            {traces.length === 0 ? (
              <div className="px-5 py-12 text-center text-[12.5px] text-zinc-400">
                暂无追踪记录，前往工作台发起一次分析即可采集 Trace。
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-[12px]">
                  <thead>
                    <tr className="border-b border-zinc-200/80 bg-zinc-50/70 text-[10.5px] font-medium uppercase tracking-wider text-zinc-400">
                      <th className="w-7 py-2.5 pl-4" />
                      <th className="py-2.5 pr-3">时间</th>
                      <th className="py-2.5 pr-3">查询内容</th>
                      <th className="py-2.5 pr-3">路由意图</th>
                      <th className="py-2.5 pr-3">状态</th>
                      <th className="w-[180px] py-2.5 pr-3">Span 耗时分布</th>
                      <th className="py-2.5 pr-3 text-right">总耗时</th>
                      <th className="py-2.5 pr-3 text-right">Tokens</th>
                      <th className="py-2.5 pr-4 text-right">护栏 / RAG</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-100">
                    {traces.map((tr) => {
                      const isOpen = expandedTrace === tr.trace_id;
                      const spans = tr.spans || [];
                      const denom = Math.max(
                        tr.total_ms || 0,
                        spans.reduce((acc, s) => acc + (s.duration_ms || 0), 0),
                        1
                      );
                      return (
                        <React.Fragment key={tr.trace_id}>
                          <tr
                            onClick={() => setExpandedTrace(isOpen ? null : tr.trace_id)}
                            className="cursor-pointer transition-colors hover:bg-zinc-50/90"
                          >
                            <td className="py-2.5 pl-4 text-zinc-400">
                              {spans.length > 0 ? (
                                isOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />
                              ) : null}
                            </td>
                            <td className="whitespace-nowrap py-2.5 pr-3 font-mono text-[11px] tabular-nums text-zinc-400">
                              {new Date(tr.created_at).toLocaleTimeString("zh-CN", { hour12: false })}
                            </td>
                            <td className="max-w-[260px] truncate py-2.5 pr-3 text-zinc-800" title={tr.query}>
                              {tr.query}
                            </td>
                            <td className="whitespace-nowrap py-2.5 pr-3">
                              <span className="rounded border border-zinc-200 bg-zinc-50 px-1.5 py-0.5 font-mono text-[10.5px] text-zinc-600">
                                {tr.intent || "—"}
                              </span>
                            </td>
                            <td className="whitespace-nowrap py-2.5 pr-3">
                              <span className="inline-flex items-center gap-1.5 text-[11.5px] text-zinc-700">
                                <StatusDot status={tr.status} />
                                {tr.status}
                              </span>
                            </td>
                            <td className="py-2.5 pr-3">
                              {spans.length > 0 ? (
                                <div className="flex h-2 w-full overflow-hidden rounded-full bg-zinc-100">
                                  {spans.map((sp, i) => {
                                    const widthPct = Math.max(4, Math.round(((sp.duration_ms || 0) / denom) * 100));
                                    const barColor =
                                      sp.status === "error"
                                        ? "bg-rose-500"
                                        : i % 2 === 0
                                        ? "bg-zinc-900"
                                        : "bg-blue-500";
                                    return (
                                      <span
                                        key={`${sp.name}-${i}`}
                                        title={`${sp.name}: ${sp.duration_ms}ms`}
                                        className={`h-full border-r border-white last:border-r-0 ${barColor}`}
                                        style={{ width: `${widthPct}%` }}
                                      />
                                    );
                                  })}
                                </div>
                              ) : (
                                <div className="h-2 w-full rounded-full bg-zinc-100" />
                              )}
                            </td>
                            <td className="whitespace-nowrap py-2.5 pr-3 text-right font-mono text-[11px] tabular-nums text-zinc-700">
                              {tr.total_ms}ms
                            </td>
                            <td className="whitespace-nowrap py-2.5 pr-3 text-right font-mono text-[11px] tabular-nums text-zinc-500">
                              {tr.total_tokens}
                            </td>
                            <td className="whitespace-nowrap py-2.5 pr-4 text-right font-mono text-[11px]">
                              {tr.guardrail_blocked ? (
                                <span className="inline-flex items-center gap-1 text-amber-700">
                                  <ShieldAlert size={11} /> 拦截
                                </span>
                              ) : (
                                <span className="inline-flex items-center gap-1 text-zinc-500">
                                  <ShieldCheck size={11} className="text-emerald-600" />
                                  RAG:{tr.rag_hits}
                                </span>
                              )}
                            </td>
                          </tr>

                          {isOpen && spans.length > 0 && (
                            <tr className="bg-zinc-50/70">
                              <td colSpan={9} className="px-10 py-3">
                                <div className="space-y-1.5">
                                  <div className="mb-2 flex items-center justify-between text-[10.5px] font-medium text-zinc-400">
                                    <span>Trace Waterfall · ID: <code className="font-mono text-zinc-500">{tr.trace_id}</code></span>
                                    <span>mode: {tr.mode} {tr.sandbox_mode ? `· sandbox: ${tr.sandbox_mode}` : ""}</span>
                                  </div>
                                  {(() => {
                                    let cursor = 0;
                                    return spans.map((sp, i) => {
                                      const leftPct = Math.min(96, Math.round((cursor / denom) * 100));
                                      const widthPct = Math.max(2, Math.min(100 - leftPct, Math.round(((sp.duration_ms || 0) / denom) * 100)));
                                      cursor += sp.duration_ms || 0;
                                      return (
                                        <div key={`${sp.name}-wf-${i}`} className="grid grid-cols-[180px_1fr_76px] items-center gap-3 text-[11px]">
                                          <div className="flex min-w-0 items-center gap-2">
                                            <StatusDot status={sp.status} />
                                            <span className="truncate font-mono text-zinc-700">{sp.name}</span>
                                          </div>
                                          <div className="relative h-4 rounded bg-zinc-200/50">
                                            <div
                                              className={`absolute top-0.5 h-3 rounded-sm ${
                                                sp.status === "error" ? "bg-rose-500" : i % 2 === 0 ? "bg-zinc-900" : "bg-blue-500"
                                              }`}
                                              style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                                            />
                                          </div>
                                          <span className="text-right font-mono tabular-nums text-zinc-500">
                                            {sp.duration_ms}ms
                                          </span>
                                        </div>
                                      );
                                    });
                                  })()}
                                </div>
                              </td>
                            </tr>
                          )}
                        </React.Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        ) : (
          <div className="rounded-xl border border-zinc-200 bg-white px-5 py-4 text-[12.5px] text-zinc-500">
            登录管理员账号（<code className="rounded bg-zinc-100 px-1.5 py-0.5 font-mono text-[11.5px] text-zinc-700">admin</code>）后可查看完整 Trace 瀑布图、P50/P95 延迟与 AST 护栏统计。
          </div>
        )}

        {/* Semantic Layer & Warehouse Catalog */}
        {semantic && (
          <section className="overflow-hidden rounded-2xl border border-zinc-200/85 bg-white shadow-[0_2px_10px_-4px_rgba(15,23,42,0.06)]">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-200/80 px-5 py-3.5">
              <div className="flex items-center gap-2.5">
                <Database size={15} className="text-zinc-500" />
                <div>
                  <h2 className="text-[13.5px] font-semibold text-zinc-950">
                    语义层与数仓目录 · {semantic.engine.toUpperCase()}
                  </h2>
                  <p className="font-mono text-[10.5px] text-zinc-400">
                    {semantic.tables.length} 表/视图 · {totalRows.toLocaleString()} 行 · {semantic.metrics.length} 认证指标
                  </p>
                </div>
              </div>

              <div className="flex items-center rounded-lg bg-zinc-100 p-0.5">
                <button
                  type="button"
                  onClick={() => setCatalogTab("tables")}
                  className={`rounded-md px-3 py-1 text-[11.5px] font-medium transition-all ${
                    catalogTab === "tables"
                      ? "bg-white text-zinc-950 shadow-[0_1px_2px_rgba(0,0,0,0.06)]"
                      : "text-zinc-500 hover:text-zinc-900"
                  }`}
                >
                  数据表 ({semantic.tables.length})
                </button>
                <button
                  type="button"
                  onClick={() => setCatalogTab("metrics")}
                  className={`rounded-md px-3 py-1 text-[11.5px] font-medium transition-all ${
                    catalogTab === "metrics"
                      ? "bg-white text-zinc-950 shadow-[0_1px_2px_rgba(0,0,0,0.06)]"
                      : "text-zinc-500 hover:text-zinc-900"
                  }`}
                >
                  认证指标 ({semantic.metrics.length})
                </button>
              </div>
            </div>

            {catalogTab === "tables" ? (
              <div className="grid grid-cols-1 divide-y divide-zinc-100 sm:grid-cols-2 sm:divide-y-0 lg:grid-cols-3">
                {semantic.tables.map((t, idx) => (
                  <div
                    key={t.name}
                    className={`border-zinc-100 p-4 transition-colors hover:bg-zinc-50/70 ${
                      idx >= 1 ? "sm:border-t" : ""
                    } ${idx % 2 === 1 ? "sm:border-l lg:border-l-0" : ""} ${
                      idx % 3 !== 0 ? "lg:border-l" : ""
                    } ${idx < 3 ? "lg:border-t-0" : "lg:border-t"} ${idx < 2 ? "sm:border-t-0" : ""}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex min-w-0 items-center gap-1.5">
                        <Table2 size={13} className="shrink-0 text-zinc-400" />
                        <code className="truncate font-mono text-[12px] font-medium text-zinc-900">{t.name}</code>
                      </span>
                      <span className="shrink-0 font-mono text-[10.5px] tabular-nums text-zinc-400">
                        {typeof t.row_count === "number" ? t.row_count.toLocaleString() : "view"}
                      </span>
                    </div>
                    <p className="mt-1.5 line-clamp-2 text-[11.5px] leading-relaxed text-zinc-500">
                      {t.description}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <div className="divide-y divide-zinc-100">
                {semantic.metrics.map((m) => (
                  <div key={m.id} className="flex flex-col gap-1 px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-[12.5px] font-medium text-zinc-900">{m.name}</span>
                        <code className="rounded bg-zinc-100 px-1.5 py-0.5 font-mono text-[10px] text-zinc-500">
                          {m.id}
                        </code>
                      </div>
                      <p className="mt-0.5 text-[11.5px] text-zinc-500">{m.description}</p>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
