"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  Check,
  Database,
  FileSpreadsheet,
  GitBranch,
  Layers,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Table2,
  Terminal,
  Zap,
} from "lucide-react";
import { useAuth } from "@/lib/contexts/AuthContext";
import LoginModal from "@/components/auth/LoginModal";
import SqlHighlight from "@/components/ui/SqlHighlight";

function BrandMark({ size = "md" }: { size?: "sm" | "md" }) {
  const cls = size === "sm" ? "h-6 w-6 rounded-md" : "h-7 w-7 rounded-lg";
  return (
    <span
      className={`flex ${cls} items-center justify-center bg-gradient-to-br from-zinc-950 via-zinc-900 to-blue-950 text-white shadow-[0_2px_8px_-2px_rgba(37,99,235,0.45)] ring-1 ring-white/15`}
    >
      <svg width={size === "sm" ? "12" : "14"} height={size === "sm" ? "12" : "14"} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
        <path d="M4 18V10" strokeLinecap="round" />
        <path d="M10 18V5" strokeLinecap="round" />
        <path d="M16 18v-5" strokeLinecap="round" />
        <path d="M22 18V8" strokeLinecap="round" />
      </svg>
    </span>
  );
}

type ScenarioId = "states" | "delivery" | "categories";
type PreviewTab = "chart" | "table" | "sql" | "trace";

interface ScenarioData {
  id: ScenarioId;
  label: string;
  tag: string;
  prompt: string;
  latency: string;
  narrative: React.ReactNode;
  kpis: { label: string; value: string; delta?: string }[];
  tableCols: string[];
  tableRows: (string | number)[][];
  sql: string;
  trace: { name: string; ms: number; status: "ok" | "guard" }[];
}

const STATE_BARS = [
  { key: "SP", label: "圣保罗 SP", val: 41746, share: "41.98%" },
  { key: "RJ", label: "里约 RJ", val: 12852, share: "12.92%" },
  { key: "MG", label: "米纳斯 MG", val: 11635, share: "11.70%" },
  { key: "RS", label: "南里奥格兰德 RS", val: 5466, share: "5.50%" },
  { key: "PR", label: "巴拉那 PR", val: 5045, share: "5.07%" },
  { key: "SC", label: "圣卡塔琳娜 SC", val: 3637, share: "3.66%" },
  { key: "BA", label: "巴伊亚 BA", val: 3380, share: "3.40%" },
  { key: "DF", label: "联邦区 DF", val: 2140, share: "2.15%" },
];

const DELIVERY_POINTS = [
  { m: "01", rate: 91.2, days: 12.1 },
  { m: "02", rate: 89.4, days: 13.4 },
  { m: "03", rate: 83.6, days: 15.8 },
  { m: "04", rate: 92.8, days: 11.2 },
  { m: "05", rate: 94.1, days: 10.6 },
  { m: "06", rate: 95.3, days: 9.8 },
  { m: "07", rate: 94.7, days: 10.1 },
  { m: "08", rate: 96.0, days: 9.3 },
];

const CATEGORY_BARS = [
  { name: "health_beauty · 美妆健康", pct: 92, share: "14.2%" },
  { name: "watches_gifts · 腕表礼品", pct: 84, share: "12.8%" },
  { name: "bed_bath_table · 家纺家居", pct: 76, share: "11.4%" },
  { name: "sports_leisure · 运动户外", pct: 68, share: "10.1%" },
  { name: "computers_acc · 电脑配件", pct: 61, share: "9.2%" },
];

const SCENARIOS: Record<ScenarioId, ScenarioData> = {
  states: {
    id: "states",
    label: "各州订单分布",
    tag: "地域分析",
    prompt: "统计各州订单量 Top 8，并说明区域集中度",
    latency: "42ms",
    narrative: (
      <>
        圣保罗州（<strong className="font-semibold text-zinc-950">SP</strong>）贡献了全平台{" "}
        <strong className="font-semibold tabular-nums text-blue-700">41.98%</strong> 的订单（41,746 单），
        前三大州（SP / RJ / MG）合计占比超过{" "}
        <strong className="font-semibold tabular-nums text-zinc-950">66%</strong>，呈现显著区域集中特征。
      </>
    ),
    kpis: [
      { label: "Total Orders", value: "99,441", delta: "9 tables" },
      { label: "Top State (SP)", value: "41,746", delta: "41.98%" },
      { label: "Tables Linked", value: "2 / 9", delta: "Dynamic" },
      { label: "AST Safety", value: "Verified", delta: "Read-only" },
    ],
    tableCols: ["customer_state", "order_count", "share"],
    tableRows: STATE_BARS.slice(0, 6).map((s) => [s.key, s.val.toLocaleString(), s.share]),
    sql: `-- Verified by SQLGlot AST Guardrail (DuckDB dialect)
SELECT
  c.customer_state,
  COUNT(DISTINCT o.order_id) AS order_count,
  ROUND(COUNT(DISTINCT o.order_id) * 100.0 / SUM(COUNT(DISTINCT o.order_id)) OVER (), 2) AS share_pct
FROM olist_orders o
JOIN olist_customers c ON o.customer_id = c.customer_id
GROUP BY c.customer_state
ORDER BY order_count DESC
LIMIT 8;`,
    trace: [
      { name: "semantic_link (Hybrid RAG)", ms: 14, status: "ok" },
      { name: "sql_architect (Structured)", ms: 16, status: "ok" },
      { name: "sqlglot_guardrail (AST)", ms: 3, status: "guard" },
      { name: "duckdb_execute (OLAP)", ms: 9, status: "ok" },
    ],
  },
  delivery: {
    id: "delivery",
    label: "准时送达趋势",
    tag: "示例预览",
    prompt: "按月查看已送达订单的准时送达率与配送时效变化",
    latency: "56ms",
    narrative: (
      <>
        严格限定 <code className="rounded bg-zinc-100 px-1 py-0.5 font-mono text-[11px] text-zinc-700">order_status = &apos;delivered&apos;</code>{" "}
        语义口径（示例曲线）：履约准时率自 03 月低点回升，至 08 月达到{" "}
        <strong className="font-semibold tabular-nums text-emerald-700">96.0%</strong>，平均耗时下降至 9.3 天。
      </>
    ),
    kpis: [
      { label: "Semantic Filter", value: "delivered", delta: "Certified" },
      { label: "Latest Rate", value: "96.0%", delta: "Demo" },
      { label: "Avg Transit", value: "9.3 d", delta: "-2.8 d" },
      { label: "Guardrail", value: "Passed", delta: "LIMIT 500" },
    ],
    tableCols: ["month", "on_time_rate", "avg_days"],
    tableRows: DELIVERY_POINTS.slice(2, 8).map((p) => [`2018-${p.m}`, `${p.rate}%`, `${p.days}d`]),
    sql: `-- Certified metric: 准时送达率 (YAML semantic layer)
SELECT
  STRFTIME(order_purchase_timestamp, '%Y-%m') AS month,
  ROUND(
    AVG(CASE WHEN order_delivered_customer_date <= order_estimated_delivery_date THEN 1 ELSE 0 END) * 100,
    1
  ) AS on_time_rate,
  ROUND(AVG(DATEDIFF('day', order_purchase_timestamp, order_delivered_customer_date)), 1) AS avg_days
FROM olist_orders
WHERE order_status = 'delivered'
GROUP BY 1
ORDER BY 1
LIMIT 12;`,
    trace: [
      { name: "rag_metric (准时送达率)", ms: 18, status: "ok" },
      { name: "sql_architect (Structured)", ms: 19, status: "ok" },
      { name: "sqlglot_guardrail (AST)", ms: 4, status: "guard" },
      { name: "duckdb_execute (OLAP)", ms: 15, status: "ok" },
    ],
  },
  categories: {
    id: "categories",
    label: "品类营收结构",
    tag: "示例预览",
    prompt: "对比英语化品类 Top 5 的营收占比与集中特征",
    latency: "49ms",
    narrative: (
      <>
        自动关联 <code className="rounded bg-zinc-100 px-1 py-0.5 font-mono text-[11px] text-zinc-700">v_products_enriched</code>{" "}
        视图完成葡→英品类映射（示例数据）：Top 5 品类贡献约{" "}
        <strong className="font-semibold tabular-nums text-blue-700">57.7%</strong> 销售额，头部呈均衡梯队分布。
      </>
    ),
    kpis: [
      { label: "View Used", value: "enriched", delta: "PT → EN" },
      { label: "Top 5 Share", value: "57.7%", delta: "Demo" },
      { label: "Order Items", value: "112,650", delta: "Verified" },
      { label: "SQL Dialect", value: "DuckDB", delta: "Transpiled" },
    ],
    tableCols: ["category_en", "share_pct", "rank"],
    tableRows: CATEGORY_BARS.map((c, i) => [c.name.split(" · ")[0], c.share, `#${i + 1}`]),
    sql: `-- Auto-joined enriched view for Portuguese -> English names
SELECT
  COALESCE(p.category_en, 'unknown') AS category_en,
  ROUND(SUM(oi.price), 2) AS gmv
FROM olist_order_items oi
JOIN olist_orders o ON oi.order_id = o.order_id
JOIN v_products_enriched p ON oi.product_id = p.product_id
WHERE o.order_status NOT IN ('canceled', 'unavailable')
GROUP BY 1
ORDER BY gmv DESC
LIMIT 5;`,
    trace: [
      { name: "semantic_link (v_products)", ms: 15, status: "ok" },
      { name: "sql_architect (Structured)", ms: 17, status: "ok" },
      { name: "sqlglot_guardrail (AST)", ms: 3, status: "guard" },
      { name: "duckdb_execute (OLAP)", ms: 14, status: "ok" },
    ],
  },
};

function StatesChart() {
  const [hoverIdx, setHoverIdx] = useState<number | null>(0);
  const maxVal = 41746;

  return (
    <div className="relative px-4 pb-3 pt-6">
      {/* Horizontal dashed gridlines */}
      <div className="pointer-events-none absolute inset-x-4 bottom-9 top-6 flex flex-col justify-between">
        {["40k", "20k", "0"].map((tick) => (
          <div key={tick} className="flex items-center gap-2">
            <span className="w-7 text-right font-mono text-[9.5px] tabular-nums text-zinc-400">{tick}</span>
            <span className="h-px flex-1 border-b border-dashed border-zinc-200/80" />
          </div>
        ))}
      </div>

      {/* Interactive bars */}
      <div className="relative ml-9 flex h-36 items-end gap-2 sm:gap-3.5">
        {STATE_BARS.map((b, i) => {
          const pct = Math.max(8, Math.round((b.val / maxVal) * 100));
          const active = hoverIdx === i;
          return (
            <div
              key={b.key}
              onMouseEnter={() => setHoverIdx(i)}
              className="group relative flex h-full flex-1 cursor-pointer flex-col items-center justify-end"
            >
              {active && (
                <div className="absolute -top-9 z-10 whitespace-nowrap rounded-lg bg-[#0b101b] px-2.5 py-1 text-[10px] text-white shadow-lg">
                  <span className="font-medium">{b.key}</span>
                  <span className="mx-1.5 text-zinc-500">·</span>
                  <span className="font-mono tabular-nums text-sky-300">{b.val.toLocaleString()}</span>
                  <span className="ml-1.5 font-mono text-zinc-400">{b.share}</span>
                </div>
              )}
              <div
                className={`w-full max-w-[40px] rounded-t-[6px] transition-all duration-300 ${
                  active
                    ? "bg-gradient-to-b from-blue-600 to-blue-500/85 shadow-[0_6px_18px_-4px_rgba(37,99,235,0.45)]"
                    : i === 0
                    ? "bg-gradient-to-b from-zinc-900 to-zinc-700"
                    : "bg-gradient-to-b from-zinc-300/90 to-zinc-200/70 group-hover:from-blue-400 group-hover:to-blue-300"
                }`}
                style={{ height: `${pct}%` }}
              />
            </div>
          );
        })}
      </div>

      <div className="ml-9 mt-2 flex gap-2 sm:gap-3.5">
        {STATE_BARS.map((b, i) => (
          <span
            key={b.key}
            className={`flex-1 text-center font-mono text-[10px] font-medium transition-colors ${
              hoverIdx === i ? "text-blue-700" : "text-zinc-500"
            }`}
          >
            {b.key}
          </span>
        ))}
      </div>
    </div>
  );
}

function DeliveryCurve() {
  const [hoverIdx, setHoverIdx] = useState<number>(7);
  const w = 520;
  const h = 132;
  const padX = 22;
  const padY = 16;
  const minR = 80;
  const maxR = 98;
  const pts = DELIVERY_POINTS.map((p, i) => {
    const x = padX + (i / (DELIVERY_POINTS.length - 1)) * (w - padX * 2);
    const y = h - padY - ((p.rate - minR) / (maxR - minR)) * (h - padY * 2);
    return { ...p, x, y };
  });

  const linePath = pts
    .map((p, i) => {
      if (i === 0) return `M ${p.x} ${p.y}`;
      const prev = pts[i - 1];
      const cx = (prev.x + p.x) / 2;
      return `C ${cx} ${prev.y}, ${cx} ${p.y}, ${p.x} ${p.y}`;
    })
    .join(" ");

  const areaPath = `${linePath} L ${pts[pts.length - 1].x} ${h - 6} L ${pts[0].x} ${h - 6} Z`;
  const cur = pts[hoverIdx];

  return (
    <div className="px-4 pb-3 pt-4">
      <div className="mb-1 flex items-center justify-between px-1 text-[10.5px]">
        <span className="font-mono text-zinc-400">2018-01 → 2018-08 · 示例趋势</span>
        <span className="inline-flex items-center gap-2 rounded-md bg-emerald-50 px-2 py-0.5 font-mono text-emerald-700">
          2018-{cur.m} · {cur.rate}% · {cur.days}d
        </span>
      </div>
      <svg viewBox={`0 0 ${w} ${h + 20}`} className="h-[168px] w-full overflow-visible">
        <defs>
          <linearGradient id="deliveryFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#059669" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#059669" stopOpacity="0.01" />
          </linearGradient>
        </defs>
        {[0, 0.5, 1].map((t) => {
          const gy = padY + t * (h - padY * 2);
          return (
            <line
              key={t}
              x1={padX}
              x2={w - padX}
              y1={gy}
              y2={gy}
              stroke="#e4e4e7"
              strokeDasharray="4 4"
            />
          );
        })}
        <path d={areaPath} fill="url(#deliveryFill)" />
        <path d={linePath} fill="none" stroke="#059669" strokeWidth="2.5" strokeLinecap="round" />
        {pts.map((p, i) => (
          <g key={p.m} className="cursor-pointer" onMouseEnter={() => setHoverIdx(i)}>
            <circle cx={p.x} cy={p.y} r="14" fill="transparent" />
            <circle
              cx={p.x}
              cy={p.y}
              r={hoverIdx === i ? 5 : 3.2}
              fill={hoverIdx === i ? "#059669" : "#ffffff"}
              stroke="#059669"
              strokeWidth="2"
            />
            <text
              x={p.x}
              y={h + 14}
              textAnchor="middle"
              className={`font-mono text-[10px] ${hoverIdx === i ? "fill-emerald-700 font-semibold" : "fill-zinc-400"}`}
            >
              {p.m}月
            </text>
          </g>
        ))}
      </svg>
    </div>
  );
}

function CategoryBars() {
  return (
    <div className="space-y-3 px-5 py-5">
      {CATEGORY_BARS.map((c, i) => (
        <div key={c.name} className="space-y-1">
          <div className="flex items-center justify-between text-[11.5px]">
            <span className="font-medium text-zinc-700">{c.name}</span>
            <span className="font-mono tabular-nums text-zinc-500">{c.share}</span>
          </div>
          <div className="h-2.5 w-full overflow-hidden rounded-full bg-zinc-100">
            <div
              className={`h-full rounded-full ${
                i === 0
                  ? "bg-gradient-to-r from-blue-600 to-sky-500"
                  : i === 1
                  ? "bg-gradient-to-r from-zinc-900 to-zinc-700"
                  : "bg-gradient-to-r from-blue-400/80 to-sky-300/80"
              }`}
              style={{ width: `${c.pct}%` }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}

function ShowcaseFrame() {
  const [scenarioId, setScenarioId] = useState<ScenarioId>("states");
  const [tab, setTab] = useState<PreviewTab>("chart");
  const scenario = SCENARIOS[scenarioId];
  const totalMs = scenario.trace.reduce((acc, s) => acc + s.ms, 0) || 1;

  return (
    <div className="bezel-outer mx-auto mt-14 max-w-5xl rounded-[22px] p-1.5 sm:p-2">
      <div className="bezel-inner overflow-hidden rounded-[16px] bg-white">
        {/* Window Chrome */}
        <div className="flex items-center justify-between border-b border-zinc-200/80 bg-[#f8f9fb] px-4 py-2.5">
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#ff5f57]/80" />
              <span className="h-2.5 w-2.5 rounded-full bg-[#febc2e]/80" />
              <span className="h-2.5 w-2.5 rounded-full bg-[#28c840]/80" />
            </div>
            <span className="h-3.5 w-px bg-zinc-200" />
            <span className="font-mono text-[11px] text-zinc-500">workspace / olist-analytics</span>
          </div>
          <div className="hidden items-center gap-2 sm:flex">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200/80 bg-emerald-50/70 px-2.5 py-0.5 font-mono text-[10px] font-medium text-emerald-700">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              DuckDB · 1.55M rows
            </span>
          </div>
        </div>

        {/* App Preview Body */}
        <div className="grid grid-cols-1 md:grid-cols-[224px_1fr]">
          {/* Interactive Scenario Rail */}
          <aside className="border-b border-zinc-200/80 bg-[#f5f6f9] p-3 text-left md:border-b-0 md:border-r">
            <p className="mb-2 px-2 text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
              交互示例场景
            </p>
            <div className="flex gap-1.5 overflow-x-auto md:flex-col md:gap-1">
              {(Object.values(SCENARIOS) as ScenarioData[]).map((s) => {
                const active = s.id === scenarioId;
                return (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => {
                      setScenarioId(s.id);
                      setTab("chart");
                    }}
                    className={`flex shrink-0 items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-[12px] transition-all ${
                      active
                        ? "bg-white font-semibold text-zinc-950 shadow-[0_1px_3px_rgba(15,23,42,0.08)] ring-1 ring-zinc-200/90"
                        : "text-zinc-600 hover:bg-white/60 hover:text-zinc-950"
                    }`}
                  >
                    <span className="flex items-center gap-2 truncate">
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${
                          active ? "bg-blue-600" : "bg-zinc-300"
                        }`}
                      />
                      {s.label}
                    </span>
                    <span className="hidden font-mono text-[9.5px] text-zinc-400 md:inline">
                      {s.latency}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="mt-5 hidden md:block">
              <p className="mb-2 px-2 text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
                数仓表 (9+1)
              </p>
              <div className="space-y-0.5 font-mono text-[10.5px]">
                {[
                  { name: "olist_orders", rows: "99.4k" },
                  { name: "olist_customers", rows: "99.4k" },
                  { name: "olist_order_items", rows: "112.6k" },
                  { name: "olist_payments", rows: "103.9k" },
                  { name: "v_products_enriched", rows: "32.9k" },
                ].map((t) => (
                  <div key={t.name} className="flex items-center justify-between rounded-md px-2 py-1 text-zinc-500">
                    <span className="truncate">{t.name}</span>
                    <span className="tabular-nums text-zinc-400">{t.rows}</span>
                  </div>
                ))}
              </div>
              <div className="mt-4 flex items-center gap-1.5 rounded-lg border border-dashed border-zinc-300/80 bg-white/70 px-2 py-1.5 text-[10.5px] text-zinc-500">
                <FileSpreadsheet size={12} className="shrink-0 text-blue-500" />
                <span className="truncate">支持 CSV / Excel / PDF</span>
              </div>
            </div>
          </aside>

          {/* Interactive Canvas */}
          <div className="bg-white p-5 text-left sm:p-6">
            <div className="flex justify-end">
              <div className="rounded-2xl bg-gradient-to-br from-zinc-900 to-zinc-800 px-4 py-2 text-[12.5px] font-medium text-white shadow-sm">
                {scenario.prompt}
              </div>
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200/80 bg-emerald-50/70 px-2.5 py-0.5 text-[11px] font-medium text-emerald-700">
                <Check size={11} /> 已完成 · 4 步 · {scenario.latency}
              </span>
              <span className="rounded-full border border-zinc-200 bg-zinc-50 px-2 py-0.5 text-[10.5px] text-zinc-500">
                {scenario.tag}
              </span>
            </div>

            <p className="mt-3 text-[13px] leading-[1.7] text-zinc-600">{scenario.narrative}</p>

            {/* Elevated KPI Strip */}
            <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
              {scenario.kpis.map((k) => (
                <div
                  key={k.label}
                  className="rounded-xl border border-zinc-200/80 bg-[#fafafa] px-3 py-2.5 transition-colors hover:border-blue-200 hover:bg-blue-50/30"
                >
                  <p className="text-[10px] font-medium text-zinc-400">{k.label}</p>
                  <div className="mt-0.5 flex items-baseline justify-between gap-1">
                    <span className="font-mono text-[14.5px] font-semibold tabular-nums text-zinc-950">
                      {k.value}
                    </span>
                    {k.delta && (
                      <span className="font-mono text-[9.5px] text-zinc-400">{k.delta}</span>
                    )}
                  </div>
                </div>
              ))}
            </div>

            {/* Real Tabbed Interactive Artifact Card */}
            <div className="mt-4 overflow-hidden rounded-xl border border-zinc-200/90 bg-white shadow-[0_1px_3px_rgba(15,23,42,0.03)]">
              <div className="flex items-center justify-between border-b border-zinc-200/80 bg-[#f8f9fb] px-3.5">
                <div className="flex items-center gap-4 text-[11.5px] font-medium">
                  {(
                    [
                      { id: "chart", label: "图表" },
                      { id: "table", label: "数据表" },
                      { id: "sql", label: "SQL" },
                      { id: "trace", label: "Trace" },
                    ] as const
                  ).map((item) => {
                    const active = tab === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => setTab(item.id)}
                        className={`relative py-2.5 transition-colors ${
                          active ? "text-zinc-950" : "text-zinc-400 hover:text-zinc-700"
                        }`}
                      >
                        {item.label}
                        {active && (
                          <span className="absolute inset-x-0 bottom-0 h-[2px] rounded-full bg-blue-600" />
                        )}
                      </button>
                    );
                  })}
                </div>
                <span className="hidden items-center gap-1 font-mono text-[10px] text-emerald-700 sm:inline-flex">
                  <ShieldCheck size={11} /> SQLGlot AST
                </span>
              </div>

              {tab === "chart" && (
                <div key={scenario.id} className="animate-fade-in">
                  {scenario.id === "states" && <StatesChart />}
                  {scenario.id === "delivery" && <DeliveryCurve />}
                  {scenario.id === "categories" && <CategoryBars />}
                </div>
              )}

              {tab === "table" && (
                <div className="animate-fade-in overflow-x-auto">
                  <table className="w-full border-collapse text-left text-[11.5px] tabular-nums">
                    <thead className="bg-zinc-50 text-[10.5px] font-medium text-zinc-400">
                      <tr>
                        {scenario.tableCols.map((c) => (
                          <th key={c} className="border-b border-zinc-200/80 px-4 py-2 font-mono">{c}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-zinc-100 font-mono text-zinc-700">
                      {scenario.tableRows.map((row, idx) => (
                        <tr key={idx} className="hover:bg-blue-50/30">
                          {row.map((val, j) => (
                            <td key={j} className="px-4 py-2">{val}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {tab === "sql" && (
                <div className="animate-fade-in">
                  <SqlHighlight code={scenario.sql} className="max-h-[210px] py-3" />
                </div>
              )}

              {tab === "trace" && (
                <div className="animate-fade-in space-y-2.5 p-4">
                  {(() => {
                    let cursor = 0;
                    return scenario.trace.map((sp) => {
                      const leftPct = Math.round((cursor / totalMs) * 100);
                      const widthPct = Math.max(6, Math.round((sp.ms / totalMs) * 100));
                      cursor += sp.ms;
                      return (
                        <div key={sp.name} className="grid grid-cols-[175px_1fr_54px] items-center gap-3 text-[11px]">
                          <span className="truncate font-mono text-zinc-700">{sp.name}</span>
                          <div className="relative h-3.5 rounded bg-zinc-100">
                            <div
                              className={`absolute top-0.5 h-2.5 rounded-sm ${
                                sp.status === "guard"
                                  ? "bg-amber-500"
                                  : "bg-gradient-to-r from-blue-600 to-sky-500"
                              }`}
                              style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                            />
                          </div>
                          <span className="text-right font-mono tabular-nums text-zinc-500">{sp.ms}ms</span>
                        </div>
                      );
                    });
                  })()}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function Home() {
  const router = useRouter();
  const { user, isInitialized } = useAuth();
  const [loginOpen, setLoginOpen] = useState(false);

  if (!isInitialized) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#fbfbfd] text-[13px] text-zinc-400">
        Loading workspace...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#fbfbfd] text-zinc-950">
      {/* Frosted Sticky Nav */}
      <header className="sticky top-0 z-40 border-b border-zinc-200/60 bg-[#fbfbfd]/80 backdrop-blur-xl">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-5 sm:px-8">
          <Link href="/" className="flex items-center gap-2.5">
            <BrandMark />
            <span className="text-[14px] font-semibold tracking-tight text-zinc-950">Auto-BI</span>
            <span className="rounded-md border border-blue-200/70 bg-blue-50/70 px-1.5 py-0.5 font-mono text-[10px] font-medium text-blue-700">
              v3
            </span>
          </Link>

          <nav className="flex items-center gap-1 sm:gap-2">
            <Link
              href="/observability"
              className="hidden rounded-lg px-3 py-1.5 text-[13px] font-medium text-zinc-500 transition-colors hover:bg-zinc-200/50 hover:text-zinc-950 sm:inline-flex"
            >
              可观测性
            </Link>
            <Link
              href="/workspace"
              className="hidden rounded-lg px-3 py-1.5 text-[13px] font-medium text-zinc-500 transition-colors hover:bg-zinc-200/50 hover:text-zinc-950 sm:inline-flex"
            >
              工作台
            </Link>
            {user ? (
              <button
                type="button"
                onClick={() => router.push("/workspace")}
                className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-950 px-3.5 py-1.5 text-[13px] font-medium text-white shadow-[0_1px_2px_rgba(0,0,0,0.2),0_1px_0_rgba(255,255,255,0.14)_inset] transition-all hover:bg-zinc-800"
              >
                打开工作台
                <ArrowRight size={13} />
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setLoginOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-950 px-3.5 py-1.5 text-[13px] font-medium text-white shadow-[0_1px_2px_rgba(0,0,0,0.2),0_1px_0_rgba(255,255,255,0.14)_inset] transition-all hover:bg-zinc-800"
              >
                登录
                <ArrowRight size={13} />
              </button>
            )}
          </nav>
        </div>
      </header>

      {/* Luminous Atmospheric Hero */}
      <section className="hero-atmosphere relative overflow-hidden">
        <div
          className="bg-dot-grid pointer-events-none absolute inset-x-0 top-0 h-[560px]"
          style={{ maskImage: "radial-gradient(ellipse 68% 68% at 50% 24%, black 22%, transparent 100%)" }}
        />

        <div className="relative mx-auto max-w-6xl px-5 pb-20 pt-14 text-center sm:px-8 sm:pt-20">
          <div className="inline-flex items-center gap-2 rounded-full border border-zinc-200/90 bg-white/90 px-3.5 py-1 text-[11.5px] font-medium text-zinc-600 shadow-[0_2px_8px_-2px_rgba(15,23,42,0.06)] backdrop-blur">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-500" />
            </span>
            LangGraph 1.0+ · DuckDB · SQLGlot · FastMCP
          </div>

          <h1 className="mx-auto mt-6 max-w-3xl text-[34px] font-semibold leading-[1.14] tracking-[-0.035em] text-zinc-950 sm:text-[52px]">
            让每一次业务提问，
            <br />
            都成为{" "}
            <span className="bg-gradient-to-r from-blue-700 via-blue-600 to-sky-500 bg-clip-text text-transparent">
              可验证的数据洞察
            </span>
          </h1>

          <p className="mx-auto mt-5 max-w-2xl text-[15px] leading-[1.75] text-zinc-500 sm:text-[16px]">
            面向企业数仓与本地业务表格的 Agentic BI 工作站。语义层动态剪枝、SQLGlot 只读护栏、
            并行多维归因与交互式图表，每一步都透明可追溯。
          </p>

          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <button
              type="button"
              onClick={() => (user ? router.push("/workspace") : setLoginOpen(true))}
              className="inline-flex items-center gap-2 rounded-xl bg-zinc-950 px-5 py-2.5 text-[13.5px] font-medium text-white shadow-[0_8px_20px_-6px_rgba(15,23,42,0.45),0_1px_0_rgba(255,255,255,0.16)_inset] transition-all hover:-translate-y-[1px] hover:bg-zinc-800"
            >
              {user ? "进入分析工作台" : "登录并开始分析"}
              <ArrowRight size={14} />
            </button>
            <Link
              href="/observability"
              className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-200/90 bg-white/90 px-5 py-2.5 text-[13.5px] font-medium text-zinc-700 shadow-[0_2px_6px_-2px_rgba(15,23,42,0.06)] transition-all hover:-translate-y-[1px] hover:border-zinc-300 hover:bg-white"
            >
              <Activity size={14} className="text-blue-600" />
              查看语义层与 Trace
            </Link>
          </div>

          {/* Verified Proof Strip */}
          <div className="mx-auto mt-9 flex max-w-2xl flex-wrap items-center justify-center gap-x-6 gap-y-2 text-[12px] text-zinc-500">
            {[
              { label: "DuckDB 数仓", value: "1,550,922 行" },
              { label: "RAG Recall@3", value: "8 / 8" },
              { label: "SQL 拦截率", value: "7 / 7" },
              { label: "Gold SQL 执行", value: "6 / 6" },
            ].map((item) => (
              <span key={item.label} className="inline-flex items-center gap-1.5">
                <span className="font-mono font-semibold tabular-nums text-zinc-900">{item.value}</span>
                <span className="text-zinc-400">{item.label}</span>
              </span>
            ))}
          </div>

          <ShowcaseFrame />
        </div>
      </section>

      {/* Visual Architecture Bento Grid */}
      <section className="border-t border-zinc-200/70 bg-white py-20">
        <div className="mx-auto max-w-6xl px-5 sm:px-8">
          <div className="max-w-xl">
            <span className="inline-flex items-center gap-1.5 font-mono text-[11px] font-medium uppercase tracking-wider text-blue-600">
              <Zap size={12} /> Architecture
            </span>
            <h2 className="mt-2 text-[26px] font-semibold tracking-[-0.025em] text-zinc-950 sm:text-[32px]">
              为可信赖的企业级分析而构建
            </h2>
            <p className="mt-2.5 text-[14.5px] leading-relaxed text-zinc-500">
              拒绝黑盒 Prompt 拼凑，将语义治理、AST 安全护栏、并行编排与可观测性做成一等公民。
            </p>
          </div>

          <div className="mt-10 grid grid-cols-1 gap-4 md:grid-cols-2">
            {/* Bento 1: Semantic Layer & Hybrid RAG */}
            <div className="group flex flex-col justify-between overflow-hidden rounded-2xl border border-zinc-200/90 bg-[#fafafa] p-6 transition-all hover:border-blue-200 hover:shadow-[0_12px_36px_-16px_rgba(37,99,235,0.16)]">
              <div>
                <div className="mb-4 flex h-9 w-9 items-center justify-center rounded-xl bg-blue-50 text-blue-600 ring-1 ring-blue-100">
                  <Layers size={16} />
                </div>
                <h3 className="text-[16px] font-semibold tracking-tight text-zinc-950">YAML 语义层与 Hybrid RAG</h3>
                <p className="mt-1.5 text-[13px] leading-[1.68] text-zinc-500">
                  指标口径与中英葡枚举映射版本化管理，结合 BM25 + Dense + RRF 融合排序与相关性阈值截断，阻止无效上下文污染。
                </p>
              </div>
              <div className="mt-6 space-y-2 rounded-xl border border-zinc-200/80 bg-white p-3.5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
                {[
                  { name: "准时送达率 · delivered", score: "0.94", width: "94%", ok: true },
                  { name: "GMV 有效成交口径", score: "0.89", width: "89%", ok: true },
                  { name: "无关噪声文档（已截断）", score: "0.21", width: "21%", ok: false },
                ].map((r) => (
                  <div key={r.name} className="space-y-1">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className={r.ok ? "font-medium text-zinc-800" : "text-zinc-400 line-through"}>{r.name}</span>
                      <span className={`font-mono tabular-nums ${r.ok ? "text-blue-600" : "text-zinc-400"}`}>{r.score}</span>
                    </div>
                    <div className="h-1.5 rounded-full bg-zinc-100">
                      <div
                        className={`h-full rounded-full ${r.ok ? "bg-gradient-to-r from-blue-600 to-sky-400" : "bg-zinc-200"}`}
                        style={{ width: r.width }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Bento 2: SQLGlot AST Guardrail */}
            <div className="group flex flex-col justify-between overflow-hidden rounded-2xl border border-zinc-200/90 bg-[#fafafa] p-6 transition-all hover:border-emerald-200 hover:shadow-[0_12px_36px_-16px_rgba(16,185,129,0.14)]">
              <div>
                <div className="mb-4 flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600 ring-1 ring-emerald-100">
                  <ShieldCheck size={16} />
                </div>
                <h3 className="text-[16px] font-semibold tracking-tight text-zinc-950">SQLGlot AST 与受限沙箱</h3>
                <p className="mt-1.5 text-[13px] leading-[1.68] text-zinc-500">
                  单语句只读语法树白名单、表名隔离与 LIMIT 自动收紧；Python 分析支持 Docker 隔离或静态 AST 加固子进程。
                </p>
              </div>
              <div className="mt-6 space-y-2 rounded-xl border border-zinc-200/80 bg-white p-3.5 font-mono text-[11px] shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
                <div className="flex items-center justify-between gap-2 rounded-lg border border-rose-100 bg-rose-50/70 px-3 py-2 text-rose-700">
                  <span className="truncate">DROP TABLE olist_orders;</span>
                  <span className="inline-flex shrink-0 items-center gap-1 rounded bg-white px-1.5 py-0.5 text-[10px] font-medium text-rose-600 ring-1 ring-rose-200">
                    <ShieldAlert size={10} /> BLOCKED
                  </span>
                </div>
                <div className="flex items-center justify-between gap-2 rounded-lg border border-emerald-100 bg-emerald-50/70 px-3 py-2 text-emerald-800">
                  <span className="truncate">SELECT state, COUNT(*) ... LIMIT 500</span>
                  <span className="inline-flex shrink-0 items-center gap-1 rounded bg-white px-1.5 py-0.5 text-[10px] font-medium text-emerald-700 ring-1 ring-emerald-200">
                    <Check size={10} /> VERIFIED
                  </span>
                </div>
              </div>
            </div>

            {/* Bento 3: LangGraph Send Fan-out */}
            <div className="group flex flex-col justify-between overflow-hidden rounded-2xl border border-zinc-200/90 bg-[#fafafa] p-6 transition-all hover:border-indigo-200 hover:shadow-[0_12px_36px_-16px_rgba(99,102,241,0.15)]">
              <div>
                <div className="mb-4 flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 ring-1 ring-indigo-100">
                  <GitBranch size={16} />
                </div>
                <h3 className="text-[16px] font-semibold tracking-tight text-zinc-950">HITL 澄清与并行扇出</h3>
                <p className="mt-1.5 text-[13px] leading-[1.68] text-zinc-500">
                  面对模糊问题自动断点暂停等待点选确认；深度归因经 LangGraph Send API 并行下钻子问题并汇总报告。
                </p>
              </div>
              <div className="mt-6 rounded-xl border border-zinc-200/80 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
                <div className="flex items-center justify-between gap-2 text-[10.5px] font-mono">
                  <span className="rounded-lg bg-zinc-950 px-2.5 py-1.5 text-white">Planner</span>
                  <span className="h-px flex-1 bg-gradient-to-r from-zinc-300 to-blue-400" />
                  <div className="flex flex-col gap-1.5">
                    {["SQL Worker · 趋势", "SQL Worker · 地域", "SQL Worker · 时效"].map((w) => (
                      <span key={w} className="inline-flex items-center gap-1.5 rounded-md border border-blue-200/80 bg-blue-50/70 px-2.5 py-1 text-blue-800">
                        <span className="h-1.5 w-1.5 rounded-full bg-blue-500" />
                        {w}
                      </span>
                    ))}
                  </div>
                  <span className="h-px flex-1 bg-gradient-to-r from-blue-400 to-emerald-400" />
                  <span className="rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1.5 font-medium text-emerald-800">Synthesize</span>
                </div>
              </div>
            </div>

            {/* Bento 4: DuckDB + FastMCP */}
            <div className="group flex flex-col justify-between overflow-hidden rounded-2xl border border-zinc-200/90 bg-[#fafafa] p-6 transition-all hover:border-amber-200 hover:shadow-[0_12px_36px_-16px_rgba(245,158,11,0.14)]">
              <div>
                <div className="mb-4 flex h-9 w-9 items-center justify-center rounded-xl bg-amber-50 text-amber-600 ring-1 ring-amber-100">
                  <Terminal size={16} />
                </div>
                <h3 className="text-[16px] font-semibold tracking-tight text-zinc-950">DuckDB OLAP & FastMCP</h3>
                <p className="mt-1.5 text-[13px] leading-[1.68] text-zinc-500">
                  内嵌列式数仓秒级分析 155 万行数据；原生暴露 FastMCP Server，可一键接入 Claude Desktop / Cursor。
                </p>
              </div>
              <div className="mt-6 overflow-hidden rounded-xl bg-[#0b101b] p-3.5 font-mono text-[11px] leading-relaxed text-slate-300 shadow-sm">
                <p className="text-slate-500">$ mcp call auto-bi-analytics</p>
                <p className="mt-1">
                  <span className="text-sky-400">tool:</span> query_warehouse_sql
                </p>
                <p>
                  <span className="text-sky-400">rows:</span> <span className="text-amber-300">10</span>
                  <span className="mx-2 text-slate-600">|</span>
                  <span className="text-sky-400">time:</span> <span className="text-emerald-300">38ms</span>
                  <span className="mx-2 text-slate-600">|</span>
                  <span className="text-emerald-400">status: ok</span>
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Dark Editorial CTA Banner */}
      <section className="px-5 pb-16 pt-4 sm:px-8">
        <div className="dark-cta-glow mx-auto max-w-6xl overflow-hidden rounded-3xl border border-white/10 px-6 py-14 text-center shadow-[0_24px_60px_-20px_rgba(11,16,27,0.45)] sm:px-12 sm:py-16">
          <div className="mx-auto inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/5 px-3 py-1 font-mono text-[10.5px] text-sky-300">
            <Sparkles size={11} /> Ready to Explore
          </div>
          <h2 className="mx-auto mt-4 max-w-xl text-[26px] font-semibold tracking-[-0.025em] text-white sm:text-[34px]">
            开始你的第一次可验证智能分析
          </h2>
          <p className="mx-auto mt-3 max-w-lg text-[14px] leading-relaxed text-slate-400">
            直连内置 155 万行 Olist DuckDB 数仓，或拖入你自己的 CSV / Excel / PDF 即刻探索。
          </p>
          <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
            <button
              type="button"
              onClick={() => (user ? router.push("/workspace") : setLoginOpen(true))}
              className="inline-flex items-center gap-2 rounded-xl bg-white px-5 py-2.5 text-[13.5px] font-semibold text-zinc-950 transition-all hover:bg-zinc-100"
            >
              {user ? "进入工作台" : "立即登录体验"}
              <ArrowRight size={14} />
            </button>
            <Link
              href="/observability"
              className="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/5 px-5 py-2.5 text-[13.5px] font-medium text-white transition-colors hover:bg-white/10"
            >
              <Activity size={14} /> 浏览可观测控制台
            </Link>
          </div>
        </div>
      </section>

      {/* Minimal Footer */}
      <footer className="border-t border-zinc-200/70 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-6 text-[12px] text-zinc-400 sm:px-8">
          <div className="flex items-center gap-2">
            <Database size={13} className="text-zinc-500" />
            <span>Auto-BI v3 · Open Source Agentic BI Workstation</span>
          </div>
          <div className="flex items-center gap-4">
            <Link href="/workspace" className="inline-flex items-center gap-1 transition-colors hover:text-zinc-950">
              <Sparkles size={12} /> Workspace
            </Link>
            <Link href="/observability" className="inline-flex items-center gap-1 transition-colors hover:text-zinc-950">
              <Table2 size={12} /> Semantic Layer
            </Link>
            <Link href="/admin" className="inline-flex items-center gap-1 transition-colors hover:text-zinc-950">
              Admin <ArrowUpRight size={11} />
            </Link>
          </div>
        </div>
      </footer>

      <LoginModal isOpen={loginOpen} onClose={() => setLoginOpen(false)} />
    </div>
  );
}
