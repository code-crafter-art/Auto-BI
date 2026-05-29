"use client";

import { useEffect, useRef } from "react";
import { AlertCircle, Activity, BarChart3, Bot, Funnel, LayoutDashboard, LayoutGrid, LineChart, Loader2, PieChart, User, Grid3X3, ScatterChart } from "lucide-react";

import EChartsRenderer from "@/components/EChartsRenderer";
import type { ChatMessage, ChartConfig } from "@/lib/api/types";

interface MessageListProps {
  messages: ChatMessage[];
  loading: boolean;
  streamingStatus?: string | null;
}

const CHART_META: Record<string, { label: string; icon: React.ElementType; accent: string }> = {
  bar:      { label: "柱状图",   icon: BarChart3,      accent: "from-blue-500 to-blue-600" },
  line:     { label: "折线图",   icon: LineChart,      accent: "from-emerald-500 to-emerald-600" },
  pie:      { label: "饼图",     icon: PieChart,       accent: "from-violet-500 to-violet-600" },
  area:     { label: "面积图",   icon: Grid3X3,        accent: "from-orange-500 to-orange-600" },
  scatter:  { label: "散点图",   icon: ScatterChart,   accent: "from-cyan-500 to-cyan-600" },
  radar:    { label: "雷达图",   icon: Activity,       accent: "from-pink-500 to-pink-600" },
  funnel:   { label: "漏斗图",   icon: Funnel,         accent: "from-rose-500 to-rose-600" },
  treemap:  { label: "矩形树图", icon: LayoutGrid,     accent: "from-teal-500 to-teal-600" },
  heatmap:  { label: "热力图",   icon: LayoutDashboard, accent: "from-red-500 to-red-600" },
};

function ChartCard({ chartConfig, messageId, index }: { chartConfig: ChartConfig; messageId: string; index: number }) {
  const chartType = chartConfig.type || chartConfig.series?.[0]?.type || "bar";
  const meta = CHART_META[chartType] || CHART_META.bar;
  const Icon = meta.icon;

  return (
    <div
      key={`${messageId}-${index}`}
      className="group bg-white rounded-xl border border-slate-200/70 shadow-sm hover:shadow-lg hover:border-slate-300 transition-all duration-300 overflow-hidden"
    >
      {/* Accent bar */}
      <div className={`h-1 w-full bg-gradient-to-r ${meta.accent}`} />

      {/* Card header */}
      <div className="flex items-center justify-between px-5 pt-4 pb-2">
        <h4 className="text-sm font-semibold text-slate-800 leading-tight truncate">
          {chartConfig.title || "数据分析"}
        </h4>
        <span
          className={`inline-flex items-center gap-1.5 rounded-full bg-gradient-to-r ${meta.accent} px-2.5 py-0.5 text-[11px] font-semibold text-white shadow-sm shrink-0 ml-3`}
        >
          <Icon size={12} />
          {meta.label}
        </span>
      </div>

      {/* Chart body */}
      <div className="px-2 pb-3">
        <EChartsRenderer option={chartConfig} />
      </div>
    </div>
  );
}

export default function MessageList({ messages, loading, streamingStatus }: MessageListProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  return (
    <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-8 space-y-6 bg-slate-50/80 relative">
      {messages.map((msg) => (
        <div
          key={msg.id}
          className={`flex w-full gap-3 items-start ${msg.role === "user" ? "flex-row-reverse" : ""}`}
        >
          {/* Avatar */}
          <div
            className={`flex-shrink-0 w-8 h-8 md:w-9 md:h-9 rounded-full flex items-center justify-center ring-2 ring-white shadow-sm ${
              msg.role === "user"
                ? "bg-slate-200 text-slate-600"
                : msg.isError
                  ? "bg-red-500 text-white"
                  : "bg-gradient-to-br from-blue-600 to-blue-700 text-white"
            }`}
          >
            {msg.role === "user" ? (
              <User size={16} />
            ) : msg.isError ? (
              <AlertCircle size={16} />
            ) : (
              <Bot size={16} />
            )}
          </div>

          {/* Content */}
          <div
            className={`flex flex-col gap-2 max-w-[85%] md:max-w-[75%] ${
              msg.role === "user" ? "items-end" : "items-start"
            }`}
          >
            {/* Text bubble */}
            {msg.text && (
              <div
                className={`px-4 py-2.5 text-[15px] leading-relaxed whitespace-pre-wrap ${
                  msg.role === "user"
                    ? "bg-blue-600 text-white rounded-2xl rounded-br-md shadow-sm"
                    : msg.isError
                      ? "bg-red-50 text-red-700 border border-red-200 rounded-2xl rounded-tl-md"
                      : "bg-white text-slate-700 border border-slate-200/70 rounded-2xl rounded-tl-md shadow-sm"
                }`}
              >
                {msg.text}
              </div>
            )}

            {/* SQL block */}
            {msg.sqlQuery && (
              <div className="w-full mt-1 bg-slate-900 rounded-xl overflow-hidden border border-slate-700/50 shadow-sm">
                <div className="flex items-center justify-between px-4 py-2 bg-slate-800/80 border-b border-slate-700/50">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Generated SQL
                  </span>
                  <span className="text-[11px] font-mono text-slate-500">AI Execution</span>
                </div>
                <pre className="p-4 text-xs md:text-sm font-mono text-emerald-400 overflow-x-auto overflow-y-auto max-h-48 leading-relaxed">
                  <code>{msg.sqlQuery}</code>
                </pre>
              </div>
            )}

            {/* SQL error */}
            {msg.sqlError && (
              <div className="w-full rounded-xl border border-amber-200/70 bg-amber-50/80 px-4 py-2.5 text-sm text-amber-700 backdrop-blur-sm">
                SQL 执行提示：{msg.sqlError}
              </div>
            )}

            {/* Chit-chat note */}
            {msg.intent === "chit_chat" && !msg.isError && (
              <div className="text-xs text-slate-400 px-1">已识别为普通对话，未触发数据分析链路。</div>
            )}

            {/* Chart cards */}
            {msg.charts && msg.charts.length > 0 && (
              <div className="w-full flex flex-col gap-4 mt-1">
                {msg.charts.map((chartConfig, idx) => (
                  <ChartCard key={`${msg.id}-${idx}`} chartConfig={chartConfig} messageId={msg.id} index={idx} />
                ))}
              </div>
            )}
          </div>
        </div>
      ))}

      {/* Loading indicator */}
      {loading && (
        <div className="flex w-full gap-3 items-start">
          <div className="flex-shrink-0 w-8 h-8 md:w-9 md:h-9 rounded-full bg-gradient-to-br from-blue-600 to-blue-700 text-white flex items-center justify-center ring-2 ring-white shadow-sm">
            <Bot size={16} />
          </div>
          <div className="px-5 py-3 rounded-2xl bg-white border border-slate-200/70 text-slate-500 rounded-tl-md shadow-sm flex items-center gap-3">
            <Loader2 className="animate-spin text-blue-500 h-4 w-4" />
            <span className="text-sm">{streamingStatus || "BI 引擎正在思考与查询底层知识网..."}</span>
          </div>
        </div>
      )}

      <div ref={bottomRef} className="h-4 w-full" />
    </div>
  );
}
