"use client";

import { useEffect, useState } from "react";
import { Bot, Search, Database, Brain, Loader2, BarChart3, Sparkles } from "lucide-react";

interface ThinkingIndicatorProps {
  status?: string | null;
  /** When true, shows a compact inline layout instead of the full chat-bubble style */
  inline?: boolean;
}

function ThinkingIndicator({ status, inline }: ThinkingIndicatorProps) {
  const [dotCount, setDotCount] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => setDotCount((c) => (c + 1) % 4), 500);
    return () => clearInterval(timer);
  }, []);

  // Map common status texts to stages
  const stageMap: Record<string, { icon: React.ElementType; label: string }> = {
    "分析查询":  { icon: Search, label: "意图分析" },
    "查询意图":  { icon: Search, label: "意图分析" },
    "理解":      { icon: Search, label: "理解数据" },
    "检索":      { icon: Database, label: "知识检索" },
    "指标":      { icon: Database, label: "指标匹配" },
    "RAG":       { icon: Database, label: "知识检索" },
    "方案":      { icon: Brain, label: "制定方案" },
    "生成 SQL":  { icon: Brain, label: "SQL 生成" },
    "生成代码":  { icon: Brain, label: "生成代码" },
    "代码":      { icon: Brain, label: "代码生成" },
    "SQL":       { icon: Brain, label: "SQL 生成" },
    "执行":      { icon: Loader2, label: "执行查询" },
    "查询数据":  { icon: Loader2, label: "执行查询" },
    "分析结果":  { icon: BarChart3, label: "结果分析" },
    "生成图表":  { icon: BarChart3, label: "图表生成" },
    "洞察":      { icon: Sparkles, label: "洞察生成" },
    "图表":      { icon: BarChart3, label: "图表生成" },
    "报告":      { icon: Sparkles, label: "生成报告" },
  };

  const matched = status ? Object.entries(stageMap).find(([key]) => status.includes(key)) : null;
  const StageIcon = matched?.[1]?.icon ?? Bot;
  const stageLabel = matched?.[1]?.label ?? "思考";

  if (inline) {
    return (
      <div className="flex items-center gap-2.5">
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-blue-50 border border-blue-200/50 text-xs font-medium text-blue-700">
          <StageIcon size={11} className={matched ? "animate-spin" : ""} />
          {stageLabel}
        </span>
        <span className="text-xs text-slate-500">
          {status || `${stageLabel}中`}
          <span className="text-blue-400 font-mono">
            {dotCount >= 1 ? " ." : "  "}{dotCount >= 2 ? "." : " "}{dotCount >= 3 ? "." : " "}
          </span>
        </span>
        <div className="w-16 h-1 bg-slate-100 rounded-full overflow-hidden">
          <div className="h-full bg-gradient-to-r from-blue-400 via-indigo-400 to-blue-400 rounded-full animate-progress" />
        </div>
      </div>
    );
  }

  return (
    <div className="flex w-full gap-3 items-start animate-fade-in-up">
      <div className="flex-shrink-0 w-8 h-8 md:w-9 md:h-9 rounded-full bg-gradient-to-br from-blue-600 to-indigo-600 text-white flex items-center justify-center ring-2 ring-white shadow-md shadow-blue-200/50">
        <Bot size={16} />
      </div>
      <div className="flex flex-col gap-2 max-w-[85%] md:max-w-[75%]">
        {/* Stage badge */}
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-blue-50 border border-blue-200/60 text-xs font-medium text-blue-700 shadow-sm">
            <StageIcon size={12} className={matched ? "animate-spin" : ""} />
            {stageLabel}
          </span>
        </div>

        {/* Animated content */}
        <div className="px-5 py-3.5 rounded-2xl glass-strong rounded-tl-md shadow-sm border border-slate-200/50 bg-white/90">
          <div className="flex items-center gap-3">
            {/* Animated dots */}
            <span className="relative flex h-3 w-6 items-center justify-center">
              <span className="text-blue-500 font-mono text-sm font-bold tracking-[0.2em]">
                {".".repeat(dotCount)}
              </span>
              <span className="absolute inset-0 rounded-full bg-blue-400/10 animate-pulse" />
            </span>
            <span className="text-sm text-slate-500 font-medium">
              {status || `${stageLabel}中`}
              <span className="text-blue-400 font-mono">
                {dotCount >= 1 ? " ." : "  "}{dotCount >= 2 ? "." : " "}{dotCount >= 3 ? "." : " "}
              </span>
            </span>
          </div>
          {/* Progress bar */}
          <div className="mt-2.5 h-0.5 w-full bg-slate-100 rounded-full overflow-hidden">
            <div className="h-full bg-gradient-to-r from-blue-400 via-indigo-400 to-blue-400 rounded-full animate-progress" />
          </div>
        </div>
      </div>
    </div>
  );
}

export { ThinkingIndicator };
export default ThinkingIndicator;
