"use client";

import { useState } from "react";
import { useAuth } from "@/lib/contexts/AuthContext";
import LoginModal from "@/components/auth/LoginModal";
import { ArrowRight, Database, BarChart3, Cpu, Sparkles, Zap, ArrowLeft, LayoutDashboard, FlaskConical } from "lucide-react";

function LandingPage({ onLogin }: { onLogin: () => void }) {
  return (
    <div className="min-h-screen flex flex-col bg-gradient-to-br from-slate-50 via-white to-[#ede9fe]/30">
      {/* Nav */}
      <nav className="flex items-center justify-between px-6 md:px-12 py-4">
        <div className="flex items-center gap-2.5">
          <span className="w-8 h-8 rounded-xl bg-gradient-to-br from-[#7c3aed] to-[#6d28d9] text-white flex items-center justify-center text-sm font-bold shadow-md">
            <Database size={16} />
          </span>
          <span className="font-bold text-lg text-slate-800">Auto-BI</span>
        </div>
        <button
          onClick={onLogin}
          className="text-sm font-medium text-white bg-gradient-to-r from-[#7c3aed] to-[#6d28d9] hover:from-[#6d28d9] hover:to-[#5b21b6] px-5 py-2 rounded-full transition-all shadow-lg shadow-[#7c3aed]/20 hover:shadow-xl active:scale-95"
        >
          登录 / 注册
        </button>
      </nav>

      {/* Hero */}
      <main className="flex-1 flex flex-col items-center justify-center px-6 text-center">
        <div className="max-w-3xl mx-auto">
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#ede9fe] border border-[#7c3aed]/10 text-[#7c3aed] text-xs font-medium mb-6">
            <Sparkles size={12} />
            AI 驱动的智能数据分析
          </div>
          <h1 className="text-4xl md:text-5xl lg:text-6xl font-extrabold text-slate-900 leading-tight mb-6">
            用自然语言
            <br />
            <span className="bg-gradient-to-r from-[#7c3aed] to-[#a78bfa] bg-clip-text text-transparent">
              分析你的数据
            </span>
          </h1>
          <p className="text-lg text-slate-500 max-w-xl mx-auto mb-10 leading-relaxed">
            上传数据文件，用日常语言提问，AI 自动完成数据分析、
            生成可视化图表和业务洞察报告。
          </p>
          <button
            onClick={onLogin}
            className="group inline-flex items-center gap-2 px-8 py-3.5 bg-gradient-to-r from-[#7c3aed] to-[#6d28d9] text-white text-base font-semibold rounded-2xl hover:from-[#6d28d9] hover:to-[#5b21b6] transition-all shadow-xl shadow-[#7c3aed]/30 hover:shadow-2xl hover:shadow-[#7c3aed]/40 active:scale-[0.98]"
          >
            开始使用
            <ArrowRight size={18} className="group-hover:translate-x-0.5 transition-transform" />
          </button>
        </div>

        {/* Features */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mt-20 max-w-4xl mx-auto w-full px-4">
          {[
            { icon: Zap, title: "自然语言查询", desc: "用日常语言提问，无需掌握 SQL 或 Python" },
            { icon: BarChart3, title: "自动可视化", desc: "AI 自动选择最佳图表展示数据洞察" },
            { icon: Cpu, title: "双版本可选", desc: "经典对话版与新版 OmniData 工作站自由切换" },
          ].map(({ icon: Icon, title, desc }) => (
            <div key={title} className="p-6 rounded-2xl bg-white border border-slate-100 shadow-sm hover:shadow-md hover:border-[#7c3aed]/20 transition-all">
              <div className="w-10 h-10 rounded-xl bg-[#ede9fe] text-[#7c3aed] flex items-center justify-center mb-3">
                <Icon size={18} />
              </div>
              <h3 className="text-sm font-semibold text-slate-800 mb-1">{title}</h3>
              <p className="text-xs text-slate-400 leading-relaxed">{desc}</p>
            </div>
          ))}
        </div>
      </main>
    </div>
  );
}

function VersionChooser() {
  return (
    <div className="min-h-screen flex flex-col items-center justify-center bg-gradient-to-br from-slate-50 via-white to-[#ede9fe]/30 px-6">
      <div className="max-w-2xl mx-auto text-center mb-10">
        <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#ede9fe] border border-[#7c3aed]/10 text-[#7c3aed] text-xs font-medium mb-4">
          <Sparkles size={12} />
          欢迎回来
        </span>
        <h1 className="text-3xl md:text-4xl font-extrabold text-slate-900 mb-3">
          选择工作模式
        </h1>
        <p className="text-sm text-slate-400">根据需求选择适合的分析界面</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 max-w-2xl w-full">
        {/* Classic version */}
        <a
          href="/classic"
          className="group relative p-8 rounded-2xl bg-white border-2 border-slate-100 hover:border-[#7c3aed]/30 hover:shadow-xl hover:shadow-[#7c3aed]/10 transition-all duration-300"
        >
          <div className="w-12 h-12 rounded-xl bg-[#ede9fe] text-[#7c3aed] flex items-center justify-center mb-4 group-hover:scale-110 transition-transform">
            <LayoutDashboard size={24} />
          </div>
          <h2 className="text-lg font-bold text-slate-800 mb-2">经典版</h2>
          <p className="text-xs text-slate-400 leading-relaxed mb-4">
            基于 LangGraph 多智能体编排，自动生成 SQL 查询数据库，
            支持多轮对话，ECharts 可视化图表与业务洞察。
          </p>
          <div className="flex items-center gap-1 text-sm font-medium text-[#7c3aed] group-hover:gap-2 transition-all">
            进入经典版 <ArrowRight size={14} />
          </div>
        </a>

        {/* New version */}
        <a
          href="/workspace"
          className="group relative p-8 rounded-2xl bg-gradient-to-br from-white to-[#ede9fe]/20 border-2 border-[#7c3aed]/20 hover:border-[#7c3aed]/50 hover:shadow-xl hover:shadow-[#7c3aed]/20 transition-all duration-300"
        >
          <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-[#7c3aed] to-[#6d28d9] text-white flex items-center justify-center mb-4 group-hover:scale-110 transition-transform shadow-lg shadow-[#7c3aed]/20">
            <FlaskConical size={24} />
          </div>
          <h2 className="text-lg font-bold text-slate-800 mb-2">
            新版 OmniData
            <span className="ml-2 text-[10px] font-medium text-white bg-gradient-to-r from-[#7c3aed] to-[#6d28d9] px-2 py-0.5 rounded-full">New</span>
          </h2>
          <p className="text-xs text-slate-400 leading-relaxed mb-4">
            全新数据科学工作台：上传文件、AI 自动分析、
            生成图表与报告，三步完成端到端数据分析流程。
          </p>
          <div className="flex items-center gap-1 text-sm font-medium text-[#7c3aed] group-hover:gap-2 transition-all">
            进入新版 <ArrowRight size={14} />
          </div>
        </a>
      </div>
    </div>
  );
}

export default function Home() {
  const { user } = useAuth();
  const [loginOpen, setLoginOpen] = useState(false);
  const isLoggedIn = !!user;

  if (!isLoggedIn) {
    return (
      <>
        <LandingPage onLogin={() => setLoginOpen(true)} />
        <LoginModal isOpen={loginOpen} onClose={() => setLoginOpen(false)} />
      </>
    );
  }

  // Logged in → show version chooser instead of directly entering old chat
  return <VersionChooser />;
}
