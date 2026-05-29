"use client";
import React, { useState } from "react";
import { MessageSquare, LayoutDashboard, History, Settings, ExternalLink, Menu, X } from "lucide-react";
import { useAuth } from "@/lib/contexts/AuthContext";
import HistoryDialog from "@/components/chat/HistoryDialog";

export default function Sidebar() {
  const { user } = useAuth();
  const [collapsed, setCollapsed] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);

  return (
    <>
      <div className={`relative flex flex-col bg-slate-900 text-slate-300 transition-all duration-300 ${collapsed ? "w-16" : "w-64"} shrink-0 h-full`}>
        <div className="h-16 flex items-center justify-between px-4 border-b border-slate-800">
          {!collapsed && <span className="font-bold text-white tracking-wider">A-BI Agent</span>}
          <button onClick={() => setCollapsed(!collapsed)} className="p-1 hover:bg-slate-800 rounded-md text-slate-400 hover:text-white transition-colors">
            {collapsed ? <Menu size={20} /> : <X size={20} />}
          </button>
        </div>

        <div className="flex-1 overflow-y-auto py-4 flex flex-col gap-2 px-3">
          <a href="#" className="flex items-center gap-3 px-3 py-2.5 bg-blue-600/20 text-blue-400 rounded-xl hover:bg-blue-600/30 transition-colors">
            <MessageSquare size={18} />
            {!collapsed && <span className="text-sm font-medium">新数据洞察</span>}
          </a>

          {/* 历史对话 — 打开弹窗 */}
          <button
            onClick={() => setHistoryOpen(true)}
            className="flex items-center gap-3 px-3 py-2.5 text-slate-400 hover:text-slate-100 hover:bg-slate-800 rounded-xl transition-colors text-left w-full"
          >
            <History size={18} />
            {!collapsed && <span className="text-sm font-medium">历史对话</span>}
          </button>

          {user && (
            <>
              <a href="#" className="flex items-center gap-3 px-3 py-2.5 text-slate-400 hover:text-slate-100 hover:bg-slate-800 rounded-xl transition-colors">
                <LayoutDashboard size={18} />
                {!collapsed && <span className="text-sm font-medium">我的仪表盘</span>}
              </a>

              <a href="#" className="flex items-center gap-3 px-3 py-2.5 text-slate-400 hover:text-slate-100 hover:bg-slate-800 rounded-xl transition-colors">
                <ExternalLink size={18} />
                {!collapsed && <span className="text-sm font-medium">联网资料搜集 <span className="ml-2 text-[10px] bg-blue-600/30 text-blue-400 px-1.5 py-0.5 rounded">Pro</span></span>}
              </a>
            </>
          )}
        </div>

        <div className="p-4 border-t border-slate-800">
          <a href="#" className="flex items-center gap-3 px-3 py-2 text-slate-400 hover:text-slate-100 hover:bg-slate-800 rounded-xl transition-colors">
            <Settings size={18} />
            {!collapsed && <span className="text-sm font-medium">工作站设置</span>}
          </a>
        </div>
      </div>

      <HistoryDialog isOpen={historyOpen} onClose={() => setHistoryOpen(false)} />
    </>
  );
}
