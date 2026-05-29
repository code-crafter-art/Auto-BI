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
    <div className="border-t border-gray-200 bg-white p-4">
      <div className="max-w-4xl mx-auto w-full">
        <div className="flex space-x-3 items-end bg-gray-50 p-2 border border-gray-300 rounded-3xl overflow-hidden focus-within:ring-2 focus-within:ring-blue-500/50 focus-within:border-blue-500 transition-all">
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
            className="flex-1 max-h-32 min-h-[44px] bg-transparent outline-none resize-none text-[15px] px-3 py-2.5 text-gray-800 placeholder-gray-400"
          />
          <button
            type="button"
            onClick={loading ? onCancel : onSubmit}
            className={`p-3 rounded-full focus:outline-none focus:ring-2 focus:ring-offset-2 transition-colors self-end mb-0.5 shadow-sm ${
              loading
                ? "bg-red-500 text-white hover:bg-red-600 focus:ring-red-400"
                : "bg-blue-600 text-white hover:bg-blue-700 focus:ring-blue-500 disabled:opacity-50 disabled:cursor-not-allowed"
            }`}
            disabled={!loading && !query.trim()}
            title={loading ? "取消" : "发送"}
          >
            {loading ? <Square className="w-5 h-5" /> : <Send className="w-5 h-5" />}
          </button>
        </div>
        <p className="text-center text-xs text-gray-400 mt-3">
          Auto-BI 基于 LangGraph + LLM，生成的业务内容可能有误，仅供参考。
        </p>
      </div>
    </div>
  );
}
