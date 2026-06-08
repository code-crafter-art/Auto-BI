"use client";

import { useEffect, useState } from "react";
import { X, MessageSquare, Trash2, Clock, Loader2 } from "lucide-react";

import { clearChatSessions, deleteChatSession, listChatSessions } from "@/lib/api/client";
import type { ChatSessionSummary } from "@/lib/api/types";

export function formatTime(ts?: string | null) {
  if (!ts) return "未知时间";
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return "未知时间";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

interface HistoryDialogProps {
  isOpen: boolean;
  onClose: () => void;
  onSelectConversation: (sessionId: string) => void;
}

export default function HistoryDialog({ isOpen, onClose, onSelectConversation }: HistoryDialogProps) {
  const [conversations, setConversations] = useState<ChatSessionSummary[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!isOpen) return;
    let cancelled = false;

    async function loadConversations() {
      setLoading(true);
      setError("");
      try {
        const data = await listChatSessions(50, 0);
        if (!cancelled) setConversations(data.sessions || []);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "加载历史失败");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void loadConversations();
    return () => { cancelled = true; };
  }, [isOpen]);

  if (!isOpen) return null;

  const handleClear = async () => {
    if (!confirm("确认清除所有历史对话记录？")) return;
    try {
      await clearChatSessions();
      setConversations([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "清空历史失败");
    }
  };

  const handleDeleteOne = async (sessionId: string) => {
    try {
      await deleteChatSession(sessionId);
      setConversations((prev) => prev.filter((item) => item.id !== sessionId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "删除历史失败");
    }
  };

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-900/50 backdrop-blur-sm p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-lg overflow-hidden animate-in fade-in zoom-in-95 duration-200">
        {/* Header */}
        <div className="flex items-center justify-between p-5 border-b border-slate-100">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-blue-50 text-blue-600 rounded-xl">
              <MessageSquare size={18} />
            </div>
            <div>
              <h2 className="text-lg font-bold text-slate-800">历史对话</h2>
              <p className="text-xs text-slate-400">共 {conversations.length} 条记录</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {conversations.length > 0 && (
              <button
                onClick={handleClear}
                className="p-2 text-slate-400 hover:text-red-500 hover:bg-red-50 rounded-lg transition-colors"
                title="清除历史"
              >
                <Trash2 size={16} />
              </button>
            )}
            <button
              onClick={onClose}
              className="p-2 text-slate-400 hover:text-slate-600 hover:bg-slate-100 rounded-lg transition-colors"
            >
              <X size={18} />
            </button>
          </div>
        </div>

        {/* List */}
        <div className="max-h-[60vh] overflow-y-auto p-4 space-y-2">
          {loading ? (
            <div className="text-center py-12 text-slate-400">
              <Loader2 size={28} className="mx-auto mb-3 animate-spin" />
              <p className="text-sm">正在加载历史对话...</p>
            </div>
          ) : error ? (
            <div className="text-center py-12 text-red-400">
              <p className="text-sm">{error}</p>
            </div>
          ) : conversations.length === 0 ? (
            <div className="text-center py-12 text-slate-400">
              <MessageSquare size={40} className="mx-auto mb-3 opacity-40" />
              <p className="text-sm">暂无历史对话</p>
              <p className="text-xs mt-1">发送一条分析请求后，对话将自动保存至此</p>
            </div>
          ) : (
            conversations.map((conv) => (
              <div
                key={conv.id}
                role="button"
                tabIndex={0}
                onClick={() => {
                  onSelectConversation(conv.id);
                  onClose();
                }}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    onSelectConversation(conv.id);
                    onClose();
                  }
                }}
                className="group flex items-start gap-3 p-3 rounded-xl hover:bg-slate-50 border border-transparent hover:border-slate-200 transition-all cursor-pointer text-left w-full"
              >
                <div className="p-1.5 bg-blue-50 text-blue-600 rounded-lg shrink-0 mt-0.5">
                  <MessageSquare size={14} />
                </div>
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-semibold text-slate-700 truncate">{conv.title}</p>
                  <p className="text-xs text-slate-400 truncate mt-0.5">{conv.preview}</p>
                  <div className="flex items-center gap-3 mt-1.5">
                    <span className="flex items-center gap-1 text-[11px] text-slate-400">
                      <Clock size={11} />
                      {formatTime(conv.updated_at || conv.created_at)}
                    </span>
                    <span className="text-[11px] text-slate-400">{conv.message_count} 条消息</span>
                  </div>
                </div>
                <span
                  role="button"
                  tabIndex={0}
                  onClick={(event) => {
                    event.stopPropagation();
                    void handleDeleteOne(conv.id);
                  }}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === " ") {
                      event.preventDefault();
                      event.stopPropagation();
                      void handleDeleteOne(conv.id);
                    }
                  }}
                  className="opacity-0 group-hover:opacity-100 p-1.5 text-slate-300 hover:text-red-500 hover:bg-red-50 rounded-lg transition-all"
                  title="删除此对话"
                >
                  <Trash2 size={14} />
                </span>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
