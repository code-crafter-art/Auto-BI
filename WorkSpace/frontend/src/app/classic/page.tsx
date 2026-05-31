"use client";

import { useAuth } from "@/lib/contexts/AuthContext";
import ChatShell from "@/components/chat/ChatShell";
import Header from "@/components/layout/Header";
import Sidebar from "@/components/layout/Sidebar";
import { FlaskConical } from "lucide-react";

export default function ClassicPage() {
  const { user, isInitialized } = useAuth();
  const isLoggedIn = !!user;

  // Redirect to home if not logged in
  if (typeof window !== "undefined" && isInitialized && !isLoggedIn) {
    window.location.href = "/";
    return null;
  }

  // Show loading state while initializing
  if (!isInitialized) {
    return <div className="flex h-screen items-center justify-center" />;
  }

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50">
      <Sidebar />
      <main className="flex-1 flex flex-col relative min-w-0">
        <Header>
          <a
            href="/"
            className="flex items-center gap-1.5 px-3 py-1.5 bg-gradient-to-r from-[#7c3aed] to-[#6d28d9] text-white text-xs font-medium rounded-lg hover:from-[#6d28d9] hover:to-[#5b21b6] transition-all shadow-sm ml-auto"
          >
            <FlaskConical size={12} />
            新版 OmniData
          </a>
        </Header>
        <div className="flex-1 overflow-y-auto">
          <div className="z-10 w-full max-w-5xl mx-auto font-sans text-sm p-4 md:px-8 md:pt-8 md:pb-4">
            <h1 className="flex items-center justify-center gap-3 text-2xl md:text-3xl font-extrabold tracking-tight text-slate-800 sm:justify-start">
              <span className="block rounded-lg bg-[#7c3aed] p-2 text-white shadow-md shadow-[#7c3aed]/20">
                Auto-BI
              </span>
              智能分析工作站
            </h1>
            <p className="mt-2 text-center font-medium text-slate-500 sm:text-left">
              基于 Olist 数据集、LangGraph Agent 与 ECharts 的企业级分析平台。
            </p>
          </div>

          <div className="max-w-5xl mx-auto w-full px-4 md:px-8 pb-8">
            <ChatShell />
          </div>
        </div>
      </main>
    </div>
  );
}
