"use client";
import React, { useState } from "react";
import { MessageSquare, LayoutDashboard, History, Settings, ExternalLink, Menu, X, FlaskConical } from "lucide-react";
import ProfileModal from "@/components/auth/ProfileModal";
import { useAuth } from "@/lib/contexts/AuthContext";
import HistoryDialog from "@/components/chat/HistoryDialog";

interface SidebarProps {
  onSelectConversation?: (sessionId: string) => void;
  onNewConversation?: () => void;
}

export default function Sidebar({ onSelectConversation, onNewConversation }: SidebarProps) {
  const { user } = useAuth();
  const [profileOpen, setProfileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);

  return (
    <>
      <div className={`relative flex flex-col bg-gradient-to-b from-slate-900 via-slate-900 to-slate-800 text-slate-300 transition-all duration-300 ${collapsed ? "w-16" : "w-16 md:w-64"} shrink-0 h-full shadow-xl`}>
        <div className="h-16 flex items-center justify-between px-4 border-b border-slate-700/50">
          {!collapsed && <span className="hidden font-bold text-white tracking-wider md:flex items-center gap-2"><span className="w-6 h-6 bg-gradient-to-br from-blue-500 to-indigo-500 rounded-md flex items-center justify-center text-[10px] font-bold text-white">A</span>A-BI Agent</span>}
          <button onClick={() => setCollapsed(!collapsed)} className="p-1 hover:bg-slate-800 rounded-md text-slate-400 hover:text-white transition-colors">
            {collapsed ? <Menu size={20} /> : <X size={20} />}
          </button>
        </div>

        <div className="flex-1 overflow-y-auto py-4 flex flex-col gap-2 px-3">
          <button
            type="button"
            onClick={onNewConversation}
            className="flex items-center gap-3 px-3 py-2.5 bg-blue-600/20 text-blue-400 rounded-xl hover:bg-blue-600/30 transition-all border border-blue-500/10 text-left"
          >
            <MessageSquare size={18} />
            {!collapsed && <span className="hidden text-sm font-medium md:inline">新数据洞察</span>}
          </button>

          {/* 历史对话 — 打开弹窗 */}
          <button
            onClick={() => setHistoryOpen(true)}
            className="flex items-center gap-3 px-3 py-2.5 text-slate-400 hover:text-slate-100 hover:bg-slate-800 rounded-xl transition-colors text-left w-full"
          >
            <History size={18} />
            {!collapsed && <span className="hidden text-sm font-medium md:inline">历史对话</span>}
          </button>

          {user && (
            <>
              <button
                type="button"
                onClick={() => setProfileOpen(true)}
                className="flex items-center gap-3 px-3 py-2.5 text-slate-400 hover:text-slate-100 hover:bg-slate-800 rounded-xl transition-colors text-left"
              >
                <LayoutDashboard size={18} />
                {!collapsed && <span className="hidden text-sm font-medium md:inline">我的仪表盘</span>}
              </button>

              <a href="#" className="flex items-center gap-3 px-3 py-2.5 text-slate-400 hover:text-slate-100 hover:bg-slate-800 rounded-xl transition-colors">
                <ExternalLink size={18} />
                {!collapsed && <span className="hidden text-sm font-medium md:inline">联网资料搜集 <span className="ml-2 text-[10px] bg-blue-600/30 text-blue-400 px-1.5 py-0.5 rounded">Pro</span></span>}
              </a>
            </>
          )}
        </div>

        <div className="p-4 border-t border-slate-700/50 flex flex-col gap-1">
          <a
            href="/workspace"
            className="flex items-center gap-3 px-3 py-2 text-slate-300 hover:text-white hover:bg-slate-800 rounded-xl transition-colors"
          >
            <FlaskConical size={18} className="text-emerald-400" />
            {!collapsed && <span className="hidden text-sm font-medium md:inline">OmniData 科学分析</span>}
          </a>
          <a href="#" className="flex items-center gap-3 px-3 py-2 text-slate-400 hover:text-slate-100 hover:bg-slate-800 rounded-xl transition-colors">
            <Settings size={18} />
            {!collapsed && <span className="hidden text-sm font-medium md:inline">工作站设置</span>}
          </a>
        </div>
      </div>

      <HistoryDialog
        isOpen={historyOpen}
        onClose={() => setHistoryOpen(false)}
        onSelectConversation={(sessionId) => {
          onSelectConversation?.(sessionId);
          setHistoryOpen(false);
        }}
      />
      <ProfileModal isOpen={profileOpen} onClose={() => setProfileOpen(false)} />
    </>
  );
}
