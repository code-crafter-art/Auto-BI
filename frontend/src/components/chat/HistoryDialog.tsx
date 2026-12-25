"use client";

import { useEffect, useRef, useState } from "react";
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
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  });

  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onCloseRef.current();
    };
    window.addEventListener("keydown", onKey);
    let cancelled = false;
    async function load() {
      setLoading(true);
      setError("");
      try {
        const data = await listChatSessions(50, 0);
        if (!cancelled) setConversations(data.sessions || []);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "加载失败");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
      window.removeEventListener("keydown", onKey);
    };
  }, [isOpen]);

  if (!isOpen) return null;

  const handleClear = async () => {
    if (!confirm("确认清除全部历史会话？")) return;
    try {
      await clearChatSessions();
      setConversations([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "清空失败");
    }
  };

  const handleDeleteOne = async (sessionId: string) => {
    try {
      await deleteChatSession(sessionId);
      setConversations((prev) => prev.filter((item) => item.id !== sessionId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "删除失败");
    }
  };

  return (
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-950/35 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="bezel-outer w-full max-w-lg animate-fade-in-up rounded-[20px] p-1.5"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="bezel-inner overflow-hidden rounded-[15px] bg-white">
        <div className="flex items-center justify-between border-b border-zinc-100 bg-[#fafbfc] px-5 py-4">
          <div>
            <h2 className="text-[15px] font-semibold text-zinc-950">历史会话</h2>
            <p className="text-[11.5px] text-zinc-500">共 {conversations.length} 条持久化记录</p>
          </div>
          <div className="flex items-center gap-1">
            {conversations.length > 0 && (
              <button
                type="button"
                onClick={() => void handleClear()}
                className="rounded-lg p-1.5 text-zinc-400 transition-colors hover:bg-rose-50 hover:text-rose-600"
                title="清空全部"
              >
                <Trash2 size={15} />
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg p-1.5 text-zinc-400 transition-colors hover:bg-zinc-100 hover:text-zinc-700"
            >
              <X size={16} />
            </button>
          </div>
        </div>

        <div className="max-h-[60vh] overflow-y-auto p-3">
          {loading ? (
            <div className="py-12 text-center text-zinc-400">
              <Loader2 size={22} className="mx-auto mb-2 animate-spin" />
              <p className="text-xs">加载中...</p>
            </div>
          ) : error ? (
            <p className="py-10 text-center text-xs text-rose-600">{error}</p>
          ) : conversations.length === 0 ? (
            <div className="py-12 text-center text-zinc-400">
              <MessageSquare size={28} className="mx-auto mb-2 opacity-40" />
              <p className="text-xs">暂无历史会话</p>
            </div>
          ) : (
            <div className="space-y-0.5">
              {conversations.map((conv) => (
                <div
                  key={conv.id}
                  role="button"
                  tabIndex={0}
                  onClick={() => {
                    onSelectConversation(conv.id);
                    onClose();
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      onSelectConversation(conv.id);
                      onClose();
                    }
                  }}
                  className="group flex items-start gap-3 rounded-lg px-3 py-2.5 transition-colors hover:bg-zinc-50"
                >
                  <MessageSquare size={14} className="mt-1 shrink-0 text-zinc-400" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[13px] font-medium text-zinc-900">{conv.title}</p>
                    <p className="mt-0.5 truncate text-[11.5px] text-zinc-500">{conv.preview}</p>
                    <div className="mt-1 flex items-center gap-3 text-[11px] tabular-nums text-zinc-400">
                      <span className="inline-flex items-center gap-1">
                        <Clock size={10} /> {formatTime(conv.updated_at || conv.created_at)}
                      </span>
                      <span>{conv.message_count} 条消息</span>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      void handleDeleteOne(conv.id);
                    }}
                    className="rounded-md p-1 text-zinc-300 opacity-0 transition-opacity hover:bg-rose-50 hover:text-rose-600 group-hover:opacity-100"
                    title="删除"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
        </div>
      </div>
    </div>
  );
}
