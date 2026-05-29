"use client";

import { useEffect, useState } from "react";
import { X, MessageSquare, Trash2, Clock } from "lucide-react";

interface SavedConversation {
  id: string;
  title: string;
  preview: string;
  timestamp: number;
  messageCount: number;
}

const STORAGE_KEY = "autobi_conversations";

export function saveConversation(messages: { role: string; text: string }[]) {
  if (messages.length < 2) return;

  const existing: SavedConversation[] = JSON.parse(
    localStorage.getItem(STORAGE_KEY) || "[]",
  );

  // 找到第一条用户消息作为标题
  const firstUserMsg = messages.find((m) => m.role === "user");
  const title = firstUserMsg?.text.slice(0, 40) || "新对话";
  const lastMsg = messages[messages.length - 1];

  existing.unshift({
    id: Date.now().toString(36),
    title,
    preview: lastMsg.text.slice(0, 80),
    timestamp: Date.now(),
    messageCount: messages.length,
  });

  // 只保留最近 20 条
  localStorage.setItem(STORAGE_KEY, JSON.stringify(existing.slice(0, 20)));
}

export function getConversations(): SavedConversation[] {
  if (typeof window === "undefined") return [];
  return JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
}

export function clearConversations() {
  localStorage.removeItem(STORAGE_KEY);
}

export function formatTime(ts: number) {
  const d = new Date(ts);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

interface HistoryDialogProps {
  isOpen: boolean;
  onClose: () => void;
}

export default function HistoryDialog({ isOpen, onClose }: HistoryDialogProps) {
  const [conversations, setConversations] = useState<SavedConversation[]>([]);

  useEffect(() => {
    if (isOpen) setConversations(getConversations());
  }, [isOpen]);

  if (!isOpen) return null;

  const handleClear = () => {
    if (confirm("确认清除所有历史对话记录？")) {
      clearConversations();
      setConversations([]);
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
          {conversations.length === 0 ? (
            <div className="text-center py-12 text-slate-400">
              <MessageSquare size={40} className="mx-auto mb-3 opacity-40" />
              <p className="text-sm">暂无历史对话</p>
              <p className="text-xs mt-1">发送一条分析请求后，对话将自动保存至此</p>
            </div>
          ) : (
            conversations.map((conv) => (
              <div
                key={conv.id}
                className="group flex items-start gap-3 p-3 rounded-xl hover:bg-slate-50 border border-transparent hover:border-slate-200 transition-all cursor-pointer"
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
                      {formatTime(conv.timestamp)}
                    </span>
                    <span className="text-[11px] text-slate-400">{conv.messageCount} 条消息</span>
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
