"use client";

import { Send, Square } from "lucide-react";

interface ComposerProps {
  query: string;
  loading: boolean;
  onChange: (value: string) => void;
  onSubmit: () => void;
  onCancel?: () => void;
}

export default function Composer({ query, loading, onChange, onSubmit, onCancel }: ComposerProps) {
  return (
    <div className="border-t border-slate-200/60 bg-white/70 backdrop-blur-md px-4 py-4">
      <div className="max-w-4xl mx-auto w-full">
        {/* Mode Selector */}
        <div className="flex gap-2 mb-3">
            <button 
                onClick={() => onChange(query + " [模式：深度分析]")}
                className="text-[11px] px-2.5 py-1 rounded-full bg-blue-50 text-blue-600 border border-blue-100 hover:bg-blue-100 transition-colors font-medium cursor-pointer"
            >
                📊 深度分析
            </button>
            <button 
                onClick={() => onChange(query + " [模式：整合修改表格]")}
                className="text-[11px] px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-600 border border-emerald-100 hover:bg-emerald-100 transition-colors font-medium cursor-pointer"
            >
                🛠️ 整合修改表格
            </button>
        </div>
        <div className="flex space-x-3 items-end bg-slate-50/90 p-1.5 border border-slate-200/80 rounded-2xl overflow-hidden focus-within:ring-2 focus-within:ring-blue-400/40 focus-within:border-blue-300/60 transition-all shadow-sm hover:shadow-md">
          <textarea
            rows={1}
            value={query}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                onSubmit();
              }
            }}
            placeholder="呼唤您的专属智能数据分析师..."
            className="flex-1 max-h-32 min-h-[44px] bg-transparent outline-none resize-none text-[15px] px-4 py-2.5 text-slate-800 placeholder-slate-400"
          />
          <button
            type="button"
            onClick={loading ? onCancel : onSubmit}
            className={`p-3 rounded-xl focus:outline-none focus:ring-2 focus:ring-offset-2 transition-all self-end mb-0.5 shadow-sm ${
              loading
                ? "bg-red-500 text-white hover:bg-red-600 focus:ring-red-400 hover:shadow-md"
                : "bg-gradient-to-r from-blue-600 to-indigo-600 text-white hover:from-blue-700 hover:to-indigo-700 focus:ring-blue-500 disabled:opacity-50 disabled:cursor-not-allowed hover:shadow-md hover:-translate-y-0.5 active:translate-y-0"
            }`}
            disabled={!loading && !query.trim()}
            title={loading ? "取消" : "发送"}
          >
            {loading ? <Square className="w-5 h-5" /> : <Send className="w-5 h-5" />}
          </button>
        </div>
        <p className="text-center text-xs text-slate-400 mt-3">
          Auto-BI 基于 LangGraph + LLM 生成，业务内容仅供参考
        </p>
      </div>
    </div>
  );
}
