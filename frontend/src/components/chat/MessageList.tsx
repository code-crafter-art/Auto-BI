"use client";

import { useEffect, useRef } from "react";
import { AlertCircle, Activity, BarChart3, Bot, Funnel, LayoutDashboard, LayoutGrid, LineChart, PieChart, User, Grid3X3, ScatterChart } from "lucide-react";
import ThinkingIndicator from "@/components/ThinkingIndicator";

import EChartsRenderer from "@/components/EChartsRenderer";
import MarkdownText from "@/components/chat/MarkdownText";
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
      className="group bg-white rounded-xl border border-slate-200/70 shadow-sm hover:shadow-xl hover:border-slate-300 transition-all duration-300 overflow-hidden hover:-translate-y-0.5"
    >
      {/* Accent bar */}
      <div className={`h-1.5 w-full bg-gradient-to-r ${meta.accent}`} />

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
    <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-8 space-y-6 bg-gradient-to-b from-slate-50/90 via-white/50 to-slate-50/80 relative">
      {messages.map((msg) => (
        <div
          key={msg.id}
          className={`flex w-full gap-3 items-start animate-fade-in-up ${msg.role === "user" ? "flex-row-reverse" : ""}`}
        >
          {/* Avatar */}
          <div
            className={`flex-shrink-0 w-8 h-8 md:w-9 md:h-9 rounded-full flex items-center justify-center ring-2 ring-white shadow-sm ${
              msg.role === "user"
                ? "bg-gradient-to-br from-slate-300 to-slate-400 text-white"
                : msg.isError
                  ? "bg-gradient-to-br from-red-500 to-red-600 text-white"
                  : "bg-gradient-to-br from-blue-600 to-indigo-600 text-white shadow-blue-200"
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
                className={`relative px-4 py-3 text-[15px] leading-relaxed whitespace-pre-wrap ${
                  msg.role === "user"
                    ? "bg-gradient-to-br from-blue-600 to-blue-700 text-white rounded-2xl rounded-br-md shadow-md shadow-blue-200/50"
                    : msg.isError
                      ? "bg-red-50 text-red-700 border border-red-200/80 rounded-2xl rounded-tl-md shadow-sm"
                      : "glass-strong text-slate-700 rounded-2xl rounded-tl-md shadow-sm"
                }`}
              >
                <MarkdownText text={msg.text} />
              </div>
            )}

            {/* SQL block */}
            {msg.sqlQuery && (
              <div className="w-full mt-1 bg-slate-900 rounded-xl overflow-hidden border border-slate-700/50 shadow-lg shadow-slate-900/20">
                <div className="flex items-center justify-between px-4 py-2.5 bg-slate-800/90 border-b border-slate-700/50">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><polyline points="16 3 21 3 21 8"/><line x1="4" y1="20" x2="21" y2="3"/><polyline points="21 16 21 21 16 21"/><line x1="15" y1="15" x2="21" y2="21"/><line x1="4" y1="4" x2="9" y2="9"/></svg>
                    Generated SQL
                  </span>
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="text-slate-500"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
                </div>
                <pre className="p-4 text-xs md:text-sm font-mono text-emerald-400 overflow-x-auto overflow-y-auto max-h-48 leading-relaxed bg-gradient-to-b from-slate-900 to-slate-900/95">
                  <code>{msg.sqlQuery}</code>
                </pre>
              </div>
            )}

            {/* SQL error */}
            {msg.sqlError && (
              <div className="w-full rounded-xl border border-amber-200/70 bg-amber-50/80 px-4 py-2.5 text-sm text-amber-700 backdrop-blur-sm animate-fade-in">
                <span className="font-medium">SQL 执行提示：</span>{msg.sqlError}
              </div>
            )}

            {/* Chit-chat note */}
            {msg.intent === "chit_chat" && !msg.isError && (
              <div className="text-xs text-slate-400 px-1 animate-fade-in">已识别为普通对话，未触发数据分析链路。</div>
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

      {/* Dynamic thinking indicator */}
      {loading && <ThinkingIndicator status={streamingStatus} />}

      <div ref={bottomRef} className="h-4 w-full" />
    </div>
  );
}
