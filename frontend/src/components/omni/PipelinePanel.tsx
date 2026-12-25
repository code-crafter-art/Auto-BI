"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import MarkdownText from "@/components/chat/MarkdownText";
import EChartsRenderer from "@/components/EChartsRenderer";
import {
  ArrowRight,
  ArrowUp,
  ArrowUpRight,
  BarChart3,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Code2,
  Copy,
  Database,
  Download,
  FileSpreadsheet,
  Globe,
  Layers,
  Loader2,
  PanelLeft,
  PanelRight,
  Play,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Square,
  Star,
  TrendingUp,
} from "lucide-react";
import { omniDownloadGeneratedFile, saveGoldenSQL } from "@/lib/api/client";
import SqlHighlight from "@/components/ui/SqlHighlight";
import MultiAgentTimeline from "./MultiAgentTimeline";
import type {
  InterruptPayload,
  OmniArtifactRef,
  OmniChatMessage,
  OmniMode,
  OmniOutputType,
  OmniTaskOptions,
  StageId,
  StageStatus,
  TechDetails,
  WorkspaceRouteMode,
} from "./types";

interface PipelinePanelProps {
  onSendMessage: (query: string, options: OmniTaskOptions) => void;
  onResumeInterrupt?: (threadId: string, answer: string, originalQuery: string, options: OmniTaskOptions) => void;
  onCancel: () => void;
  onRunCode: (code: string) => void;
  loading: boolean;
  streamingStatus: string | null;
  stageStatuses: Record<StageId, StageStatus>;
  messages: OmniChatMessage[];
  executableCode: string | null;
  techDetails?: TechDetails;
  contextFilenames: string[];
  sessionId?: string | null;
  sidebarOpen?: boolean;
  onToggleSidebar?: () => void;
  inspectorOpen?: boolean;
  onToggleInspector?: () => void;
  onRegenerate?: (anchorMessageId: string, options: OmniTaskOptions) => void;
  externalDraft?: string | null;
  onConsumeExternalDraft?: () => void;
}

const MODES: { id: WorkspaceRouteMode; label: string; tip: string }[] = [
  { id: "auto", label: "智能", tip: "自动判断走文件沙箱或数仓" },
  { id: "warehouse", label: "数仓", tip: "Olist 9 表 DuckDB + 语义层" },
  { id: "file", label: "文件", tip: "CSV / Excel / Parquet / PDF 沙箱" },
  { id: "deep", label: "深度归因", tip: "LangGraph Send 并行拆题" },
];

const STARTER_CARDS = [
  {
    Icon: BarChart3,
    badge: "bg-blue-50 text-blue-600 ring-blue-100",
    title: "区域销量分布",
    prompt: "统计各州订单量与客户分布 Top 10",
  },
  {
    Icon: ShieldCheck,
    badge: "bg-emerald-50 text-emerald-600 ring-emerald-100",
    title: "物流履约时效",
    prompt: "计算已送达订单的准时送达率与平均配送天数",
  },
  {
    Icon: TrendingUp,
    badge: "bg-amber-50 text-amber-600 ring-amber-100",
    title: "品类营收排行",
    prompt: "营收最高的产品分类 Top 10（英文品类）",
  },
  {
    Icon: Layers,
    badge: "bg-indigo-50 text-indigo-600 ring-indigo-100",
    title: "多维深度归因",
    prompt: "全面深度分析 Olist 订单趋势、地域分布与延迟对评分的影响",
  },
];

function exportRowsToCsv(columns: string[], rows: Record<string, unknown>[], filename = "result.csv") {
  const esc = (v: unknown) => {
    const s = v == null ? "" : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const csv = [columns.join(","), ...rows.map((r) => columns.map((c) => esc(r[c])).join(","))].join("\n");
  const blob = new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

async function downloadArtifact(filename: string) {
  const blob = await omniDownloadGeneratedFile(filename);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/* Signature Hex/Databricks-inspired Tabbed Artifact Card */
function ArtifactCard({
  msg,
  loading,
  onRunCode,
}: {
  msg: OmniChatMessage;
  loading: boolean;
  onRunCode: (code: string) => void;
}) {
  const hasCharts = Boolean((msg.charts && msg.charts.length > 0) || (msg.chartImages && msg.chartImages.length > 0));
  const sqlCols = useMemo(
    () => (msg.sqlColumns?.length ? msg.sqlColumns : msg.sqlRows?.length ? Object.keys(msg.sqlRows[0]) : []),
    [msg.sqlColumns, msg.sqlRows]
  );
  const hasTable = Boolean(msg.sqlRows && msg.sqlRows.length > 0 && sqlCols.length > 0);
  const hasSql = Boolean(msg.sqlQuery);
  const hasCode = Boolean(msg.techDetails?.code || msg.techDetails?.stdout || msg.techDetails?.stderr);
  const hasSubs = Boolean(msg.subResults && msg.subResults.length > 0);

  const tabs = useMemo(() => {
    const t: { id: "chart" | "table" | "sql" | "subs" | "code"; label: string }[] = [];
    if (hasCharts) t.push({ id: "chart", label: "图表" });
    if (hasTable) t.push({ id: "table", label: `数据表 (${msg.sqlRowCount ?? msg.sqlRows?.length ?? 0})` });
    if (hasSql) t.push({ id: "sql", label: "SQL" });
    if (hasSubs) t.push({ id: "subs", label: `并行子查询 (${msg.subResults?.length || 0})` });
    if (hasCode) t.push({ id: "code", label: "Python" });
    return t;
  }, [hasCharts, hasTable, hasSql, hasSubs, hasCode, msg.sqlRowCount, msg.sqlRows?.length, msg.subResults?.length]);

  const [selectedTab, setSelectedTab] = useState<"chart" | "table" | "sql" | "subs" | "code">(tabs[0]?.id || "sql");
  const [copied, setCopied] = useState(false);
  const [goldenSaved, setGoldenSaved] = useState(Boolean(msg.goldenSaved));
  const [editedCode, setEditedCode] = useState<string | null>(null);
  const activeTab = tabs.some((x) => x.id === selectedTab) ? selectedTab : tabs[0]?.id || "sql";
  const codeDraft = editedCode ?? msg.techDetails?.code ?? "";

  if (tabs.length === 0) return null;

  const handleSaveGolden = async () => {
    if (!msg.sqlQuery || !msg.originalQuery || goldenSaved) return;
    try {
      await saveGoldenSQL({ question: msg.originalQuery, sql: msg.sqlQuery });
      setGoldenSaved(true);
    } catch {
      alert("仅允许保存通过安全校验的只读 SQL");
    }
  };

  return (
    <div className="mt-4 overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-[0_1px_3px_rgba(0,0,0,0.03)]">
      {/* Tab bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-200/80 bg-zinc-50/70 px-3.5">
        <div className="flex items-center gap-4">
          {tabs.map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setSelectedTab(tab.id)}
                className={`relative py-2.5 text-[12px] font-medium transition-colors ${
                  active ? "text-zinc-950" : "text-zinc-400 hover:text-zinc-700"
                }`}
              >
                {tab.label}
                {active && <span className="absolute inset-x-0 bottom-0 h-[2px] rounded-full bg-blue-600" />}
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-2 py-1.5">
          {activeTab === "sql" && (
            <>
              <span
                className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10.5px] font-medium ${
                  msg.guardrailBlocked ? "bg-amber-50 text-amber-700" : "bg-emerald-50 text-emerald-700"
                }`}
              >
                {msg.guardrailBlocked ? <ShieldAlert size={10.5} /> : <ShieldCheck size={10.5} />}
                {msg.guardrailBlocked ? "AST 已拦截" : "只读已校验"}
              </span>
              {!msg.guardrailBlocked && msg.originalQuery && (
                <button
                  type="button"
                  onClick={() => void handleSaveGolden()}
                  disabled={goldenSaved}
                  className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[10.5px] font-medium transition-colors ${
                    goldenSaved ? "bg-amber-50 text-amber-700" : "text-zinc-500 hover:bg-zinc-200/60 hover:text-zinc-900"
                  }`}
                >
                  <Star size={10.5} className={goldenSaved ? "fill-amber-500 text-amber-500" : ""} />
                  {goldenSaved ? "已收藏" : "存为 Golden"}
                </button>
              )}
              <button
                type="button"
                onClick={async () => {
                  await navigator.clipboard.writeText(msg.sqlQuery || "");
                  setCopied(true);
                  setTimeout(() => setCopied(false), 1600);
                }}
                className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-[10.5px] text-zinc-500 hover:bg-zinc-200/60 hover:text-zinc-900"
              >
                {copied ? <Check size={11} /> : <Copy size={11} />}
                {copied ? "已复制" : "复制"}
              </button>
            </>
          )}
          {activeTab === "table" && hasTable && (
            <button
              type="button"
              onClick={() => exportRowsToCsv(sqlCols, msg.sqlRows || [])}
              className="inline-flex items-center gap-1 rounded border border-zinc-200 bg-white px-2 py-0.5 text-[10.5px] font-medium text-zinc-600 hover:bg-zinc-50 hover:text-zinc-950"
            >
              <Download size={10.5} /> 导出 CSV
            </button>
          )}
          {activeTab === "code" && codeDraft && (
            <button
              type="button"
              disabled={loading}
              onClick={() => onRunCode(codeDraft)}
              className="inline-flex items-center gap-1 rounded bg-zinc-900 px-2 py-0.5 text-[10.5px] font-medium text-white hover:bg-zinc-700 disabled:opacity-50"
            >
              <Play size={10} /> 重跑
            </button>
          )}
        </div>
      </div>

      {/* Tab Body */}
      {activeTab === "chart" && (
        <div className="space-y-4 p-4">
          {msg.charts?.map((c, idx) => (
            <div key={idx}>
              <p className="mb-2 text-[12.5px] font-semibold text-zinc-900">{c.title}</p>
              <EChartsRenderer option={c} style={{ height: "300px" }} />
            </div>
          ))}
          {msg.chartImages?.map((img, idx) => (
            <figure key={idx} className="overflow-hidden rounded-lg border border-zinc-100">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={img.src} alt={img.title} className="max-h-[400px] w-full object-contain bg-white" />
              <figcaption className="border-t border-zinc-100 bg-zinc-50 px-3 py-1.5 text-[11px] text-zinc-500">
                {img.title}
              </figcaption>
            </figure>
          ))}
        </div>
      )}

      {activeTab === "table" && hasTable && (
        <div className="max-h-[340px] overflow-auto">
          <table className="w-full border-collapse text-left text-[12px] tabular-nums">
            <thead className="sticky top-0 bg-zinc-50">
              <tr>
                {sqlCols.map((c) => (
                  <th key={c} className="whitespace-nowrap border-b border-zinc-200 px-3.5 py-2 text-[11px] font-medium text-zinc-500">
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 font-mono text-zinc-700">
              {(msg.sqlRows || []).slice(0, 50).map((row, idx) => (
                <tr key={idx} className="hover:bg-zinc-50/80">
                  {sqlCols.map((c) => (
                    <td key={c} className="whitespace-nowrap px-3.5 py-2">
                      {row[c] == null ? <span className="text-zinc-300">null</span> : String(row[c])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {activeTab === "sql" && (
        <div className="bg-[#0b101b]">
          <div className="flex items-center justify-between border-b border-white/[0.06] px-3.5 py-1.5 text-[10.5px] font-mono text-slate-400">
            <span>query.sql</span>
            <span className="text-slate-500">{msg.engineUsed || "duckdb"} · read-only</span>
          </div>
          <SqlHighlight code={msg.sqlQuery || ""} className="max-h-72 py-3" />
        </div>
      )}

      {activeTab === "subs" && hasSubs && (
        <div className="divide-y divide-zinc-100">
          {(msg.subResults || []).map((sr, i) => (
            <div key={i} className="space-y-2 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[12px]">
                <div className="flex min-w-0 items-center gap-2">
                  <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${sr.ok ? "bg-emerald-500" : "bg-rose-500"}`} />
                  <span className="font-semibold text-zinc-900">{sr.question}</span>
                </div>
                <span className="shrink-0 font-mono text-[10.5px] tabular-nums text-zinc-400">
                  {sr.ok ? `${sr.row_count ?? 0} 行 · ${sr.duration_ms ?? 0}ms` : "失败"}
                </span>
              </div>
              {sr.error && (
                <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-[11.5px] text-rose-700">
                  {sr.error}
                </p>
              )}
              {sr.sql_query && (
                <div className="overflow-hidden rounded-lg border border-zinc-800 bg-[#0b101b]">
                  <SqlHighlight code={sr.sql_query} className="max-h-40 py-2" />
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {activeTab === "code" && (
        <div className="space-y-2 p-3">
          {codeDraft && (
            <textarea
              value={codeDraft}
              onChange={(e) => setEditedCode(e.target.value)}
              spellCheck={false}
              className="code-editor min-h-[120px] w-full resize-y rounded-lg bg-[#0f1117] p-3 text-zinc-200"
            />
          )}
          {msg.techDetails?.stdout && (
            <pre className="max-h-40 overflow-auto whitespace-pre-wrap rounded-lg border border-zinc-200 bg-zinc-50 p-2.5 font-mono text-[11px] text-zinc-700">
              {msg.techDetails.stdout}
            </pre>
          )}
          {msg.techDetails?.stderr && (
            <pre className="max-h-40 overflow-auto whitespace-pre-wrap rounded-lg border border-rose-200 bg-rose-50 p-2.5 font-mono text-[11px] text-rose-700">
              {msg.techDetails.stderr}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}

function ClarifyPanel({
  interrupt,
  threadId,
  disabled,
  onSelect,
}: {
  interrupt: InterruptPayload;
  threadId: string;
  disabled: boolean;
  onSelect: (tid: string, answer: string, orig: string) => void;
}) {
  const [custom, setCustom] = useState("");
  return (
    <div className="mt-3 rounded-xl border border-zinc-200 bg-zinc-50/70 p-4">
      <p className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
        需要确认口径 · HITL Pause
      </p>
      <p className="mt-1.5 text-[14px] font-medium text-zinc-900">{interrupt.question}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {(interrupt.options || []).map((opt) => (
          <button
            key={opt}
            type="button"
            disabled={disabled}
            onClick={() => onSelect(threadId, opt, interrupt.original_query || "")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-[12.5px] font-medium text-zinc-800 shadow-[0_1px_2px_rgba(0,0,0,0.03)] transition-colors hover:border-zinc-950 hover:bg-zinc-950 hover:text-white disabled:opacity-50"
          >
            {opt}
            <ArrowRight size={12} />
          </button>
        ))}
      </div>
      <div className="mt-3 flex gap-2">
        <input
          type="text"
          value={custom}
          onChange={(e) => setCustom(e.target.value)}
          placeholder="或输入自定义补充..."
          disabled={disabled}
          className="flex-1 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-[12.5px] text-zinc-900 placeholder:text-zinc-400 outline-none focus:border-zinc-900"
        />
        <button
          type="button"
          disabled={disabled || !custom.trim()}
          onClick={() => {
            onSelect(threadId, custom.trim(), interrupt.original_query || "");
            setCustom("");
          }}
          className="rounded-lg bg-zinc-950 px-3.5 py-1.5 text-[12.5px] font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
        >
          继续
        </button>
      </div>
    </div>
  );
}

function StepperSummary({
  msg,
  isLive,
  liveText,
  fallbackTrace,
  executionTime,
  totalTokens,
}: {
  msg: OmniChatMessage;
  isLive: boolean;
  liveText?: string | null;
  fallbackTrace?: TechDetails;
  executionTime?: number;
  totalTokens?: number;
}) {
  const [open, setOpen] = useState(false);
  const trace = msg.techDetails?.reactTrace || (isLive ? fallbackTrace?.reactTrace : undefined) || [];
  const thoughts = msg.techDetails?.reactThoughts || (isLive ? fallbackTrace?.reactThoughts : undefined) || [];
  const hasDetail = trace.length > 0 || thoughts.length > 0;
  const duration = msg.techDetails?.executionTime ?? executionTime;
  const tokens = msg.techDetails?.totalTokens ?? totalTokens;

  return (
    <div className="mb-3">
      <button
        type="button"
        onClick={() => hasDetail && setOpen((v) => !v)}
        className={`inline-flex max-w-full items-center gap-2 rounded-full border border-zinc-200/90 bg-zinc-50 px-3 py-1 text-[11.5px] text-zinc-600 transition-colors ${
          hasDetail ? "hover:border-zinc-300 hover:bg-zinc-100/80" : "cursor-default"
        }`}
      >
        {isLive ? (
          <Loader2 size={12} className="shrink-0 animate-spin text-zinc-700" />
        ) : msg.type === "error" ? (
          <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-rose-500" />
        ) : (
          <CheckCircle2 size={12} className="shrink-0 text-emerald-600" />
        )}
        <span className="truncate">
          {isLive
            ? liveText || "正在执行分析..."
            : `已完成${trace.length ? ` · ${trace.length} 步` : ""}${msg.engineUsed ? ` · ${msg.engineUsed}` : ""}`}
        </span>
        {duration != null && !isLive && (
          <span className="font-mono text-[10.5px] tabular-nums text-zinc-400">{duration.toFixed(2)}s</span>
        )}
        {hasDetail && (
          <span className="text-zinc-400">{open ? <ChevronDown size={12} /> : <ChevronRight size={12} />}</span>
        )}
      </button>

      {open && hasDetail && (
        <div className="mt-2 rounded-xl border border-zinc-200/90 bg-white p-3.5">
          <MultiAgentTimeline
            trace={trace}
            thoughts={thoughts}
            executionTime={duration}
            totalTokens={tokens}
            sandboxMode={msg.sandboxMode || msg.techDetails?.sandboxMode}
          />
        </div>
      )}
    </div>
  );
}

export default function PipelinePanel({
  onSendMessage,
  onResumeInterrupt,
  onCancel,
  onRunCode,
  loading,
  streamingStatus,
  messages,
  techDetails,
  contextFilenames,
  sidebarOpen = true,
  onToggleSidebar,
  inspectorOpen = false,
  onToggleInspector,
  onRegenerate,
  externalDraft,
  onConsumeExternalDraft,
}: PipelinePanelProps) {
  const [query, setQuery] = useState("");
  const [workspaceMode, setWorkspaceMode] = useState<WorkspaceRouteMode>("auto");
  const [selectedMode, setSelectedMode] = useState<OmniMode>("analysis");
  const [outputType, setOutputType] = useState<OmniOutputType>("auto");
  const [allowWebSearch, setAllowWebSearch] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (!externalDraft) return;
    const t = window.setTimeout(() => {
      setQuery(externalDraft);
      onConsumeExternalDraft?.();
      textareaRef.current?.focus();
    }, 0);
    return () => window.clearTimeout(t);
  }, [externalDraft, onConsumeExternalDraft]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const currentOptions = useCallback(
    (): OmniTaskOptions => ({
      mode: selectedMode,
      workspaceMode,
      outputType: selectedMode === "transform" && outputType === "auto" ? "table" : outputType,
      allowWebSearch,
    }),
    [allowWebSearch, outputType, selectedMode, workspaceMode]
  );

  const submit = (e?: React.FormEvent) => {
    e?.preventDefault();
    const trimmed = query.trim();
    if (!trimmed || loading) return;
    onSendMessage(trimmed, currentOptions());
    setQuery("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
  };

  const hasMessages = messages.length > 0;

  return (
    <div className="flex h-full flex-col bg-white">
      {/* Minimal 52px Topbar */}
      <header className="flex h-[52px] shrink-0 items-center justify-between gap-3 border-b border-zinc-200/80 bg-white px-3.5 sm:px-5">
        <div className="flex min-w-0 items-center gap-2">
          {onToggleSidebar && (
            <button
              type="button"
              onClick={onToggleSidebar}
              className={`rounded-md p-1.5 text-zinc-500 transition-colors hover:bg-zinc-100 hover:text-zinc-900 ${
                sidebarOpen ? "md:hidden" : ""
              }`}
              title="展开侧边栏"
            >
              <PanelLeft size={16} />
            </button>
          )}
          <h1 className="truncate text-[13px] font-medium text-zinc-700">
            {hasMessages
              ? messages[0]?.content?.slice(0, 36) || "分析会话"
              : "新分析"}
          </h1>
        </div>

        {/* Clean Segmented Control */}
        <div className="hidden items-center rounded-lg bg-zinc-100 p-0.5 sm:flex">
          {MODES.map((m) => (
            <button
              key={m.id}
              type="button"
              title={m.tip}
              onClick={() => setWorkspaceMode(m.id)}
              className={`rounded-md px-2.5 py-1 text-[11.5px] font-medium transition-all ${
                workspaceMode === m.id
                  ? "bg-white text-zinc-950 shadow-[0_1px_2px_rgba(0,0,0,0.06)]"
                  : "text-zinc-500 hover:text-zinc-900"
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1.5">
          {onToggleInspector && (
            <button
              type="button"
              onClick={onToggleInspector}
              className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[11.5px] font-medium transition-colors ${
                inspectorOpen
                  ? "border-zinc-900 bg-zinc-900 text-white"
                  : "border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-50 hover:text-zinc-950"
              }`}
              title="数据预览与产物面板"
            >
              <PanelRight size={14} />
              <span className="hidden md:inline">检查器</span>
            </button>
          )}
        </div>
      </header>

      {/* Scrollable Canvas */}
      <div className="flex-1 overflow-y-auto">
        {!hasMessages ? (
          <div className="workspace-spotlight mx-auto flex min-h-full max-w-[760px] flex-col items-center justify-center px-6 py-12">
            <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-zinc-950 via-zinc-900 to-blue-950 text-white shadow-[0_10px_28px_-6px_rgba(37,99,235,0.45)] ring-1 ring-white/20">
              <Sparkles size={20} />
            </div>
            <div className="mb-2 inline-flex items-center gap-1.5 rounded-full border border-zinc-200/80 bg-white/90 px-2.5 py-0.5 font-mono text-[10px] text-zinc-500 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              {contextFilenames.length > 0 ? `${contextFilenames.length} 个文件已挂载` : "DuckDB · 1,550,922 行就绪"}
            </div>
            <h2 className="text-center text-[25px] font-semibold tracking-[-0.03em] text-zinc-950 sm:text-[30px]">
              今天想探索什么数据？
            </h2>
            <p className="mt-2 max-w-md text-center text-[13.5px] leading-relaxed text-zinc-500">
              直接用自然语言提问 Olist 数仓，或在左侧挂载本地 CSV / Excel / PDF 自动建表分析
            </p>

            {/* 2x2 Color-Coded Starter Grid */}
            <div className="mt-8 grid w-full grid-cols-1 gap-3 sm:grid-cols-2">
              {STARTER_CARDS.map(({ Icon, badge, title, prompt }) => (
                <button
                  key={title}
                  type="button"
                  onClick={() => onSendMessage(prompt, currentOptions())}
                  className="group relative flex items-start gap-3.5 rounded-2xl border border-zinc-200/85 bg-white p-4 text-left shadow-[0_1px_3px_rgba(15,23,42,0.03)] transition-all hover:-translate-y-[1px] hover:border-blue-200 hover:shadow-[0_10px_28px_-14px_rgba(37,99,235,0.2)]"
                >
                  <span className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl ring-1 ${badge}`}>
                    <Icon size={15} />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-[13px] font-semibold text-zinc-900">{title}</p>
                      <ArrowUpRight size={13} className="shrink-0 text-zinc-300 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-blue-600" />
                    </div>
                    <p className="mt-0.5 text-[12px] leading-relaxed text-zinc-500">{prompt}</p>
                  </div>
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="mx-auto max-w-[780px] space-y-8 px-5 pb-10 pt-8 sm:px-8">
            {messages.map((msg, idx) => {
              const isUser = msg.role === "user";
              const isLast = idx === messages.length - 1;
              if (isUser) {
                return (
                  <div key={msg.id} className="flex justify-end animate-fade-in-up">
                    <div className="max-w-[82%] rounded-2xl bg-gradient-to-br from-zinc-900 to-zinc-800 px-4 py-2.5 text-[14px] leading-relaxed text-white shadow-[0_4px_14px_-6px_rgba(15,23,42,0.45)]">
                      {msg.content}
                    </div>
                  </div>
                );
              }

              return (
                <article key={msg.id} className="group animate-fade-in-up">
                  <StepperSummary
                    msg={msg}
                    isLive={loading && isLast}
                    liveText={streamingStatus}
                    fallbackTrace={techDetails}
                    executionTime={msg.techDetails?.executionTime ?? (isLast ? techDetails?.executionTime : undefined)}
                    totalTokens={msg.techDetails?.totalTokens ?? (isLast ? techDetails?.totalTokens : undefined)}
                  />

                  {/* Subtle semantic tags */}
                  {msg.ragHits && msg.ragHits.length > 0 && (
                    <div className="mb-2.5 flex flex-wrap items-center gap-1.5">
                      <span className="text-[10.5px] text-zinc-400">引用指标:</span>
                      {msg.ragHits.map((h) => (
                        <span
                          key={h.name}
                          className="rounded border border-zinc-200 bg-zinc-50 px-1.5 py-0.5 text-[10.5px] font-medium text-zinc-600"
                        >
                          {h.name}
                        </span>
                      ))}
                    </div>
                  )}

                  {msg.type === "error" ? (
                    <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13.5px] text-rose-700">
                      {msg.content}
                    </div>
                  ) : (
                    <MarkdownText text={msg.content} />
                  )}

                  {/* HITL Clarification */}
                  {msg.interrupt && msg.threadId && onResumeInterrupt && (
                    <ClarifyPanel
                      interrupt={msg.interrupt}
                      threadId={msg.threadId}
                      disabled={loading}
                      onSelect={(tid, ans, orig) => onResumeInterrupt(tid, ans, orig, currentOptions())}
                    />
                  )}

                  {/* Unified Hex-style Tabbed Artifact Card */}
                  <ArtifactCard msg={msg} loading={loading} onRunCode={onRunCode} />

                  {/* Generated Downloadable Artifacts */}
                  {msg.artifacts && msg.artifacts.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {msg.artifacts.map((a: OmniArtifactRef) => (
                        <button
                          key={a.filename}
                          type="button"
                          onClick={() => void downloadArtifact(a.filename).catch(() => alert("下载失败"))}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-zinc-50 px-2.5 py-1 text-[11.5px] text-zinc-700 hover:border-zinc-300 hover:bg-zinc-100"
                        >
                          <Download size={11.5} className="text-zinc-400" />
                          <span>{a.filename}</span>
                        </button>
                      ))}
                    </div>
                  )}

                  {/* Perplexity-style Follow-up List */}
                  {msg.followUpQuestions && msg.followUpQuestions.length > 0 && (
                    <div className="mt-5 border-t border-zinc-100 pt-3">
                      <p className="mb-1.5 text-[11px] font-medium text-zinc-400">继续追问</p>
                      <div className="divide-y divide-zinc-100">
                        {msg.followUpQuestions.map((fq) => (
                          <button
                            key={fq}
                            type="button"
                            disabled={loading}
                            onClick={() => onSendMessage(fq, currentOptions())}
                            className="flex w-full items-center justify-between gap-2 py-2 text-left text-[13px] text-zinc-600 transition-colors hover:text-zinc-950 disabled:opacity-50"
                          >
                            <span>{fq}</span>
                            <ArrowUpRight size={13} className="shrink-0 text-zinc-300" />
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Subtle Hover Actions */}
                  {!loading && onRegenerate && (
                    <div className="mt-2 flex items-center gap-2 opacity-0 transition-opacity group-hover:opacity-100">
                      <button
                        type="button"
                        onClick={() => onRegenerate(msg.id, currentOptions())}
                        className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
                      >
                        <RotateCcw size={11} /> 重新生成
                      </button>
                      {msg.techDetails?.code && (
                        <span className="inline-flex items-center gap-1 text-[11px] text-zinc-400">
                          <Code2 size={11} /> sandbox: {msg.sandboxMode || "subprocess"}
                        </span>
                      )}
                    </div>
                  )}
                </article>
              );
            })}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      {/* Floating Soft-Shadow Composer (Claude / Julius inspired) */}
      <div className="shrink-0 bg-gradient-to-t from-white via-white to-white/0 px-4 pb-5 pt-2 sm:px-8">
        <form
          onSubmit={submit}
          className="mx-auto max-w-[780px] rounded-2xl border border-zinc-200/95 bg-white px-4 pb-2.5 pt-3 shadow-[0_10px_36px_-10px_rgba(15,23,42,0.1)] transition-all focus-within:border-blue-500/45 focus-within:ring-4 focus-within:ring-blue-500/[0.08]"
        >
          {/* Attached Context Pills */}
          {contextFilenames.length > 0 && (
            <div className="mb-2 flex flex-wrap items-center gap-1.5">
              {contextFilenames.slice(0, 4).map((fn) => (
                <span
                  key={fn}
                  className="inline-flex max-w-[180px] items-center gap-1 rounded-md border border-zinc-200 bg-zinc-50 px-2 py-0.5 text-[11px] text-zinc-600"
                >
                  <FileSpreadsheet size={10.5} className="shrink-0 text-zinc-400" />
                  <span className="truncate">{fn}</span>
                </span>
              ))}
              {contextFilenames.length > 4 && (
                <span className="text-[11px] text-zinc-400">+{contextFilenames.length - 4}</span>
              )}
            </div>
          )}

          <textarea
            ref={textareaRef}
            rows={1}
            value={query}
            disabled={loading}
            placeholder={
              contextFilenames.length > 0 && workspaceMode !== "warehouse"
                ? "向已挂载的文件提问，例如：按月趋势分析并绘制图表..."
                : "输入分析问题，Enter 发送，Shift+Enter 换行..."
            }
            onChange={(e) => {
              setQuery(e.target.value);
              e.target.style.height = "auto";
              e.target.style.height = `${Math.min(e.target.scrollHeight, 140)}px`;
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                submit();
              }
            }}
            className="w-full resize-none bg-transparent text-[14px] leading-relaxed text-zinc-900 placeholder:text-zinc-400 outline-none"
          />

          <div className="mt-2 flex items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-zinc-500">
              <button
                type="button"
                onClick={() => setAllowWebSearch((v) => !v)}
                className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 transition-colors ${
                  allowWebSearch
                    ? "border-zinc-900 bg-zinc-900 text-white"
                    : "border-zinc-200 bg-white text-zinc-500 hover:bg-zinc-50 hover:text-zinc-800"
                }`}
              >
                <Globe size={11} /> 联网
              </button>
              <select
                value={workspaceMode}
                onChange={(e) => setWorkspaceMode(e.target.value as WorkspaceRouteMode)}
                className="rounded-md border border-zinc-200 bg-white px-2 py-1 text-[11px] text-zinc-600 outline-none hover:bg-zinc-50 sm:hidden"
              >
                {MODES.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </select>
              <select
                value={selectedMode}
                onChange={(e) => setSelectedMode(e.target.value as OmniMode)}
                className="rounded-md border border-zinc-200 bg-white px-2 py-1 text-[11px] text-zinc-600 outline-none hover:bg-zinc-50"
              >
                <option value="analysis">只读分析</option>
                <option value="transform">清洗导出</option>
              </select>
              <select
                value={outputType}
                onChange={(e) => setOutputType(e.target.value as OmniOutputType)}
                className="hidden rounded-md border border-zinc-200 bg-white px-2 py-1 text-[11px] text-zinc-600 outline-none hover:bg-zinc-50 sm:block"
              >
                <option value="auto">自动输出</option>
                <option value="report">报告</option>
                <option value="chart">图表</option>
                <option value="table">表格</option>
              </select>
              <span className="hidden items-center gap-1 pl-1 font-mono text-[10px] text-zinc-400 md:inline-flex">
                <Database size={10} /> {contextFilenames.length ? `${contextFilenames.length} 文件` : "Olist DuckDB"}
              </span>
            </div>

            {loading ? (
              <button
                type="button"
                onClick={onCancel}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-zinc-900 text-white transition-colors hover:bg-zinc-700"
                title="停止生成"
              >
                <Square size={11} fill="currentColor" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={!query.trim()}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-zinc-950 text-white transition-colors hover:bg-zinc-800 disabled:bg-zinc-200 disabled:text-zinc-400"
                title="发送"
              >
                <ArrowUp size={15} strokeWidth={2.2} />
              </button>
            )}
          </div>
        </form>
        <p className="mt-2 text-center text-[10.5px] text-zinc-400">
          SQL 均经 SQLGlot AST 只读校验 · 分析结果仅供参考
        </p>
      </div>
    </div>
  );
}
