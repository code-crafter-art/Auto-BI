"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/contexts/AuthContext";
import LoginModal from "@/components/auth/LoginModal";
import {
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Code2,
  Cpu,
  Database,
  FileCheck2,
  FileSpreadsheet,
  Gauge,
  Layers3,
  LockKeyhole,
  MessageSquareText,
  Play,
  ShieldCheck,
  Sparkles,
  Workflow,
  Zap,
} from "lucide-react";

type LandingPageProps = {
  isLoggedIn: boolean;
  userName: string | null;
  onLogin: () => void;
  onOpenWorkspace: () => void;
  onOpenClassic: () => void;
};

function InitializingScreen() {
  const steps = ["连接分析引擎", "读取用户工作区", "准备数据面板"];

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-x-hidden bg-[#0b1020] px-4 py-6 text-white sm:px-6">
      <div className="pointer-events-none absolute inset-0">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_50%_22%,rgba(124,58,237,0.35),transparent_32%),radial-gradient(circle_at_18%_76%,rgba(14,165,233,0.16),transparent_28%),linear-gradient(180deg,#0b1020_0%,#111827_100%)]" />
        <div className="absolute inset-0 bg-[linear-gradient(rgba(255,255,255,0.045)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,0.035)_1px,transparent_1px)] bg-[size:56px_56px] opacity-40" />
      </div>

      <div className="relative w-full max-w-md rounded-[2rem] border border-white/12 bg-[#111827] p-6 shadow-[0_34px_100px_rgba(0,0,0,0.42)] ring-1 ring-white/8">
        <div className="flex items-center gap-4">
          <div className="relative flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-white text-[#7c3aed] shadow-[0_18px_45px_rgba(124,58,237,0.36)]">
            <Database size={24} />
            <span className="absolute -right-1 -top-1 h-4 w-4 rounded-full bg-emerald-300 ring-4 ring-[#111827] animate-pulse-dot" />
          </div>
          <div className="text-left">
            <p className="text-lg font-black tracking-[-0.02em]">Auto-BI 正在启动</p>
            <p className="mt-1 text-sm font-medium text-slate-300">正在准备你的智能分析工作台</p>
          </div>
        </div>

        <div className="mt-6 overflow-hidden rounded-full bg-white/10">
          <div className="h-2 rounded-full bg-[#a78bfa] animate-progress" />
        </div>

        <div className="mt-6 space-y-3">
          {steps.map((step, index) => (
            <div key={step} className="flex items-center gap-3 rounded-2xl border border-white/8 bg-slate-950/28 px-3 py-2.5">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-xl bg-[#7c3aed]/18 text-[#c4b5fd]">
                {index === 0 ? <Cpu size={14} /> : index === 1 ? <ShieldCheck size={14} /> : <BarChart3 size={14} />}
              </span>
              <span className="text-sm font-bold text-slate-100">{step}</span>
              <span className="ml-auto h-1.5 w-1.5 rounded-full bg-emerald-300 animate-pulse-dot" />
            </div>
          ))}
        </div>

        <div className="mt-5 rounded-2xl bg-[#070b15] p-3 font-mono text-[10px] leading-5 text-slate-300 ring-1 ring-white/8">
          <p className="text-cyan-200">boot workspace</p>
          <p>profile files, restore session, prepare charts</p>
          <p className="text-emerald-300">status: initializing</p>
        </div>
      </div>
    </div>
  );
}

function WorkspacePicker({ userName, onOpenWorkspace, onOpenClassic }: Pick<LandingPageProps, "userName" | "onOpenWorkspace" | "onOpenClassic">) {
  const modes = [
    {
      title: "新版工作区",
      subtitle: "推荐用于文件上传、多数据源分析和结果复核",
      detail: "三栏工作台会同时保留数据文件、Agent 执行过程、图表和报告，适合完整分析任务。",
      action: "进入新版工作区",
      icon: Workflow,
      tone: "bg-[#7c3aed] text-white",
      surface: "border-[#7c3aed]/22 bg-white shadow-[0_24px_70px_rgba(124,58,237,0.16)]",
      onClick: onOpenWorkspace,
      points: ["上传 CSV / Excel / JSON", "查看代码执行过程", "集中管理生成结果"],
    },
    {
      title: "经典对话模式",
      subtitle: "适合快速提问、查看历史会话和延续旧流程",
      detail: "保留聊天式 BI 分析体验，适合不需要多面板操作的临时查询和历史会话复盘。",
      action: "进入经典模式",
      icon: MessageSquareText,
      tone: "bg-slate-900 text-white",
      surface: "border-[#d8dde7] bg-[#f8fafc] shadow-sm",
      onClick: onOpenClassic,
      points: ["自然语言提问", "历史会话侧栏", "快速生成图表"],
    },
  ];

  return (
    <div className="min-h-screen bg-[#f1f3f6] text-[#1e2330]">
      <div className="mx-auto flex min-h-screen max-w-7xl flex-col px-4 py-4 sm:px-8 lg:px-10">
        <header className="flex items-center justify-between gap-3 rounded-3xl border border-[#e2e6ed] bg-white px-3 py-3 shadow-sm sm:px-4">
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-[#ede9fe] text-[#7c3aed]">
              <Database size={19} />
            </span>
            <div>
              <p className="text-sm font-black leading-none">Auto-BI</p>
              <p className="mt-1 text-[11px] font-semibold text-[#5b6478]">工作台入口</p>
            </div>
          </div>
          <div className="min-w-0 max-w-[44vw] truncate flex items-center gap-2 rounded-full border border-[#d8dde7] bg-[#f8fafc] px-3 py-1.5 text-xs font-bold text-[#3b4252] sm:max-w-none">
            <ShieldCheck size={14} className="text-emerald-600" />
            {userName || "已登录"}
          </div>
        </header>

        <main className="grid flex-1 gap-4 py-5 sm:gap-6 sm:py-8 lg:grid-cols-[0.72fr_1.28fr] lg:items-stretch">
          <section className="rounded-[1.5rem] border border-[#e2e6ed] bg-[#111827] p-5 text-white shadow-[0_24px_80px_rgba(17,24,39,0.18)] sm:rounded-[2rem] sm:p-8">
            <div className="flex h-full flex-col justify-between gap-10">
              <div>
                <div className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1.5 text-xs font-bold text-slate-100 ring-1 ring-white/12">
                  <Gauge size={14} className="text-[#c4b5fd]" />
                  选择今天的分析入口
                </div>
                <h1 className="mt-6 max-w-xl text-2xl font-black leading-tight tracking-[-0.03em] sm:mt-7 sm:text-4xl">
                  欢迎回来，选择你要进入的工作台。
                </h1>
                <p className="mt-5 max-w-lg text-sm leading-7 text-slate-300 sm:text-base">
                  新版适合完整的数据分析流程，经典模式适合快速问答。两个入口共用同一套后端能力和账号体系。
                </p>
              </div>

              <div className="rounded-3xl border border-white/10 bg-white/[0.06] p-4">
                <p className="text-xs font-black text-slate-100">当前准备状态</p>
                <div className="mt-4 space-y-3">
                  {[
                    { label: "用户身份已确认", icon: ShieldCheck },
                    { label: "业务数据库已连接", icon: Database },
                    { label: "分析组件可用", icon: BarChart3 },
                  ].map(({ label, icon: Icon }) => (
                    <div key={label} className="flex items-center gap-3 text-sm font-semibold text-slate-200">
                      <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-emerald-300/14 text-emerald-200">
                        <Icon size={15} />
                      </span>
                      {label}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </section>

          <section className="rounded-[1.5rem] border border-[#e2e6ed] bg-white p-3 shadow-sm sm:rounded-[2rem] sm:p-5">
            <div className="mb-5 flex flex-col justify-between gap-3 border-b border-[#eef0f4] pb-5 sm:flex-row sm:items-end">
              <div>
                <h2 className="text-xl font-black tracking-[-0.025em] sm:text-2xl">选择分析模式</h2>
                <p className="mt-2 text-sm leading-6 text-[#5b6478]">根据任务复杂度选择入口，进入后可以随时回到首页切换。</p>
              </div>
              <span className="w-fit rounded-full bg-[#ede9fe] px-3 py-1.5 text-xs font-black text-[#6d28d9]">2 个可用入口</span>
            </div>

            <div className="grid gap-4">
              {modes.map(({ title, subtitle, detail, action, icon: Icon, tone, surface, onClick, points }) => (
                <button
                  key={title}
                  type="button"
                  onClick={onClick}
                  className={`group w-full rounded-2xl border p-4 text-left transition-all duration-200 hover:-translate-y-0.5 hover:border-[#7c3aed]/45 hover:shadow-[0_22px_60px_rgba(30,35,48,0.12)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7c3aed] focus-visible:ring-offset-2 active:translate-y-0 sm:rounded-3xl sm:p-5 ${surface}`}
                >
                  <div className="grid gap-4 sm:gap-5 lg:grid-cols-[auto_1fr_auto] lg:items-start">
                    <span className={`flex h-13 w-13 items-center justify-center rounded-2xl ${tone}`}>
                      <Icon size={22} />
                    </span>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-lg font-black tracking-[-0.02em] text-[#1e2330]">{title}</h3>
                        {title === "新版工作区" ? (
                          <span className="rounded-full bg-emerald-50 px-2 py-1 text-[11px] font-black text-emerald-700">推荐</span>
                        ) : null}
                      </div>
                      <p className="mt-2 text-sm font-bold text-[#3b4252]">{subtitle}</p>
                      <p className="mt-2 max-w-2xl text-sm leading-6 text-[#5b6478]">{detail}</p>
                      <div className="mt-4 flex flex-wrap gap-2">
                        {points.map((point) => (
                          <span key={point} className="rounded-full border border-[#e2e6ed] bg-white px-3 py-1 text-xs font-bold text-[#5b6478]">
                            {point}
                          </span>
                        ))}
                      </div>
                    </div>
                    <span className="inline-flex items-center gap-1 text-sm font-black text-[#6d28d9] lg:pt-1">
                      {action}
                      <ArrowRight size={16} className="transition-transform group-hover:translate-x-0.5" />
                    </span>
                  </div>
                </button>
              ))}
            </div>
          </section>
        </main>
      </div>
    </div>
  );
}

function LandingPage({ isLoggedIn, userName, onLogin, onOpenWorkspace, onOpenClassic }: LandingPageProps) {
  const pipeline = [
    { label: "读取数据", detail: "900 行订单样本", icon: FileSpreadsheet, state: "完成" },
    { label: "生成代码", detail: "Python 分析脚本", icon: Code2, state: "执行中" },
    { label: "沉淀结果", detail: "图表、表格、报告", icon: BarChart3, state: "待复核" },
  ];

  const bars = [54, 78, 46, 88, 64, 72, 58, 94, 70, 82, 52, 76];

  if (isLoggedIn) {
    return <WorkspacePicker userName={userName} onOpenWorkspace={onOpenWorkspace} onOpenClassic={onOpenClassic} />;
  }

  return (
    <div className="relative min-h-screen overflow-x-hidden bg-[#0b1020] text-white">
      <div className="pointer-events-none absolute inset-0">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_18%_18%,rgba(124,58,237,0.35),transparent_30%),radial-gradient(circle_at_78%_12%,rgba(14,165,233,0.22),transparent_26%),linear-gradient(135deg,#0b1020_0%,#12172a_48%,#eef3fa_48%,#f6f7fa_100%)]" />
        <div className="absolute inset-0 bg-[linear-gradient(rgba(255,255,255,0.045)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,0.04)_1px,transparent_1px)] bg-[size:64px_64px] opacity-45" />
        <div className="absolute left-1/2 top-0 h-full w-px bg-white/10" />
      </div>

      <nav className="relative mx-auto flex max-w-7xl items-center justify-between px-4 py-4 sm:px-8 sm:py-5 lg:px-10">
        <div className="flex items-center gap-3">
          <span className="flex h-11 w-11 items-center justify-center rounded-2xl bg-white text-[#7c3aed] shadow-[0_18px_40px_rgba(124,58,237,0.32)] ring-1 ring-white/70">
            <Database size={20} />
          </span>
          <div>
            <p className="text-base font-black leading-none tracking-[-0.01em]">Auto-BI</p>
            <p className="mt-1 text-[11px] font-medium text-slate-300">智能业务数据分析工作站</p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {isLoggedIn ? (
            <div className="hidden items-center gap-2 rounded-full border border-white/12 bg-white/8 px-4 py-2 text-sm font-semibold text-slate-100 shadow-sm sm:flex">
              <ShieldCheck size={15} className="text-emerald-300" />
              {userName || "已登录"}
            </div>
          ) : (
            <span className="hidden rounded-full border border-white/12 bg-white/8 px-4 py-2 text-xs font-semibold text-slate-200 sm:inline-flex">
              本地数据分析工作台
            </span>
          )}
        </div>
      </nav>

      <main className="relative mx-auto grid max-w-7xl grid-cols-1 gap-7 px-4 pb-10 pt-4 sm:px-8 sm:pb-12 sm:pt-5 lg:min-h-[calc(100vh-86px)] lg:grid-cols-[0.9fr_1.1fr] lg:items-center lg:gap-9 lg:px-10">
        <section className="max-w-3xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-white/14 bg-white/8 px-3 py-1.5 text-xs font-semibold text-slate-100 shadow-[0_10px_28px_rgba(0,0,0,0.18)]">
            <Sparkles size={14} className="text-[#a78bfa]" />
            数据接入、代码执行、结果复核集中完成
          </div>

          <h1 className="mt-6 max-w-3xl text-[2.45rem] font-black leading-[1.05] tracking-[-0.032em] text-white sm:mt-7 md:text-5xl lg:text-[4.75rem] lg:leading-[0.98]">
            让业务数据分析，像观看一场实时演示。
          </h1>

          <p className="mt-6 max-w-2xl text-base leading-8 text-slate-300 md:text-lg">
            上传文件，选择分析范围，用中文提出问题。Auto-BI 会写代码、执行分析，并把图表、表格和报告留在工作区中复核。
          </p>

          {isLoggedIn ? (
            <div className="mt-9 grid gap-3 sm:grid-cols-2">
              <button
                type="button"
                onClick={onOpenWorkspace}
                className="group flex h-full flex-col items-start rounded-3xl border border-white/14 bg-white p-5 text-left text-[#1e2330] shadow-[0_24px_70px_rgba(0,0,0,0.28)] transition-all duration-200 hover:-translate-y-0.5 hover:border-[#a78bfa] hover:shadow-[0_30px_85px_rgba(124,58,237,0.28)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#a78bfa] focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b1020] active:translate-y-0"
              >
                <span className="mb-4 flex h-11 w-11 items-center justify-center rounded-2xl bg-[#ede9fe] text-[#7c3aed]">
                  <Workflow size={19} />
                </span>
                <span className="text-base font-black">打开新版工作区</span>
                <span className="mt-2 text-sm leading-6 text-[#5b6478]">进入三栏工作台，上传文件、执行 Agent、预览生成结果。</span>
                <span className="mt-5 inline-flex items-center gap-1 text-sm font-black text-[#6d28d9]">
                  进入工作区
                  <ArrowRight size={15} className="transition-transform group-hover:translate-x-0.5" />
                </span>
              </button>
              <button
                type="button"
                onClick={onOpenClassic}
                className="group flex h-full flex-col items-start rounded-3xl border border-white/14 bg-white/10 p-5 text-left text-white shadow-[0_18px_55px_rgba(0,0,0,0.18)] transition-all duration-200 hover:-translate-y-0.5 hover:border-white/35 hover:bg-white/14 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#a78bfa] focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b1020] active:translate-y-0"
              >
                <span className="mb-4 flex h-11 w-11 items-center justify-center rounded-2xl bg-sky-400/14 text-sky-200 ring-1 ring-sky-300/20">
                  <MessageSquareText size={19} />
                </span>
                <span className="text-base font-black">打开经典对话</span>
                <span className="mt-2 text-sm leading-6 text-slate-300">保留聊天式分析体验，适合快速提问和查看历史会话。</span>
                <span className="mt-5 inline-flex items-center gap-1 text-sm font-black text-slate-100">
                  进入经典模式
                  <ArrowRight size={15} className="transition-transform group-hover:translate-x-0.5" />
                </span>
              </button>
            </div>
          ) : (
            <div className="mt-9 flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={onLogin}
                className="group inline-flex items-center justify-center gap-2 rounded-2xl bg-white px-6 py-3.5 text-sm font-black text-[#1e2330] shadow-[0_24px_60px_rgba(255,255,255,0.18)] transition-all duration-200 hover:-translate-y-0.5 hover:bg-[#f8fafc] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b1020] active:translate-y-0"
              >
                <LockKeyhole size={17} className="text-[#7c3aed]" />
                登录并开始分析
                <ArrowRight size={17} className="transition-transform group-hover:translate-x-0.5" />
              </button>
              <span className="text-sm font-medium text-slate-300">支持 CSV、Excel、SQLite、JSON</span>
            </div>
          )}

          <div className="mt-9 grid max-w-xl grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              { label: "文件画像", icon: FileCheck2 },
              { label: "Python 沙箱", icon: Cpu },
              { label: "图表生成", icon: Gauge },
              { label: "报告归档", icon: Layers3 },
            ].map(({ label, icon: Icon }) => (
              <div key={label} className="rounded-2xl border border-white/16 bg-[#111827] px-3 py-3 text-sm font-black text-white shadow-[0_14px_34px_rgba(0,0,0,0.24)] ring-1 ring-white/8">
                <Icon size={16} className="mb-2 text-[#c4b5fd]" />
                {label}
              </div>
            ))}
          </div>
        </section>

        <section className="relative">
          <div className="absolute -inset-5 rounded-[2.25rem] bg-[#7c3aed]/25 blur-3xl" />
          <div className="relative overflow-hidden rounded-[1.5rem] border border-white/15 bg-[#12182b] shadow-[0_34px_110px_rgba(0,0,0,0.42)] sm:rounded-[2rem]">
            <div className="flex items-center justify-between gap-4 border-b border-white/10 bg-white/[0.03] px-4 py-3 sm:px-5">
              <div className="flex items-center gap-2">
                <span className="h-3 w-3 rounded-full bg-red-400" />
                <span className="h-3 w-3 rounded-full bg-amber-300" />
                <span className="h-3 w-3 rounded-full bg-emerald-400" />
              </div>
              <div className="flex items-center gap-2 rounded-full border border-white/10 bg-white/8 px-3 py-1 text-[11px] font-bold text-slate-200">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-300 animate-pulse-dot" />
                实时演示画面
              </div>
            </div>

            <div className="relative min-h-[720px] overflow-hidden bg-[#0f172a] sm:min-h-[620px] lg:aspect-[16/10] lg:min-h-0">
              <div className="absolute inset-0 bg-[radial-gradient(circle_at_50%_10%,rgba(124,58,237,0.34),transparent_34%),linear-gradient(180deg,rgba(15,23,42,0.3)_0%,rgba(15,23,42,0.95)_100%)]" />
              <div className="absolute inset-0 bg-[linear-gradient(rgba(255,255,255,0.06)_1px,transparent_1px)] bg-[size:100%_42px] opacity-30" />

              <div className="relative grid h-full grid-cols-1 gap-3 p-4 sm:p-5 lg:grid-cols-[0.78fr_1.22fr]">
                <div className="flex min-h-0 flex-col gap-3">
                  <div className="rounded-2xl border border-white/10 bg-white/[0.06] p-3 shadow-[0_16px_40px_rgba(0,0,0,0.22)]">
                    <div className="mb-3 flex items-center justify-between">
                      <p className="text-xs font-black text-white">分析文件</p>
                      <span className="rounded-full bg-emerald-400/14 px-2 py-0.5 text-[10px] font-bold text-emerald-200">3 个已选</span>
                    </div>
                    <div className="space-y-2">
                      {["orders_2026.csv", "channel_profit.xlsx", "region_score.json"].map((file, index) => (
                        <div key={file} className="flex items-center gap-2 rounded-xl border border-white/8 bg-slate-950/34 p-2">
                          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[#7c3aed]/18 text-[#c4b5fd]">
                            <FileSpreadsheet size={13} />
                          </span>
                          <div className="min-w-0 flex-1">
                            <p className="truncate text-[11px] font-semibold text-slate-100">{file}</p>
                            <p className="text-[9px] text-slate-400">已加入分析范围</p>
                          </div>
                          {index < 2 ? <CheckCircle2 size={14} className="text-emerald-300" /> : null}
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="rounded-2xl border border-white/10 bg-white/[0.06] p-3">
                    <div className="flex items-center gap-2 text-xs font-black text-white">
                      <Zap size={14} className="text-amber-200" />
                      自动生成结论
                    </div>
                    <p className="mt-2 text-[11px] leading-5 text-slate-300">系统正在整理销售趋势、渠道利润率和异常订单。</p>
                  </div>
                </div>

                <div className="flex min-h-0 flex-col gap-3">
                  <div className="rounded-2xl border border-white/10 bg-white/[0.07] p-4 shadow-[0_20px_60px_rgba(0,0,0,0.24)]">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <p className="text-xs font-black text-[#c4b5fd]">Agent Pipeline</p>
                        <h2 className="mt-1 text-xl font-black tracking-[-0.03em] text-white sm:text-2xl">销售趋势与利润率分析</h2>
                      </div>
                      <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-white text-[#7c3aed] shadow-[0_12px_30px_rgba(255,255,255,0.12)]">
                        <Play size={18} fill="currentColor" />
                      </span>
                    </div>

                    <div className="mt-4 grid grid-cols-3 gap-2">
                      {pipeline.map(({ label, detail, icon: Icon, state }) => (
                        <div key={label} className="rounded-2xl border border-white/8 bg-slate-950/30 p-3">
                          <div className="mb-2 flex items-center justify-between gap-2">
                            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-white/8 text-[#c4b5fd]">
                              <Icon size={15} />
                            </span>
                            <span className="text-[9px] font-bold text-slate-400">{state}</span>
                          </div>
                          <p className="text-[11px] font-black text-white">{label}</p>
                          <p className="mt-1 text-[9px] leading-4 text-slate-400">{detail}</p>
                        </div>
                      ))}
                    </div>

                    <div className="mt-4 rounded-2xl bg-[#070b15] p-3 font-mono text-[10px] leading-5 text-slate-200 ring-1 ring-white/8">
                      <p className="text-cyan-200">python analysis.py</p>
                      <p>load selected files, profile columns, build charts</p>
                      <p className="text-emerald-300">status: artifacts ready for review</p>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-[1.05fr_0.95fr]">
                    <div className="rounded-2xl border border-white/10 bg-white/[0.07] p-4">
                      <div className="flex items-center justify-between">
                        <p className="text-[11px] font-black text-white">渠道利润率</p>
                        <p className="text-[10px] font-bold text-emerald-200">已生成图表</p>
                      </div>
                      <div className="mt-5 flex h-24 items-end gap-1.5">
                        {bars.map((height, index) => (
                          <span
                            key={index}
                            className="flex-1 rounded-t-lg bg-[#a78bfa] shadow-[0_0_20px_rgba(167,139,250,0.26)]"
                            style={{ height: `${height}%` }}
                          />
                        ))}
                      </div>
                    </div>
                    <div className="rounded-2xl border border-white/10 bg-white/[0.07] p-4">
                      <p className="text-[11px] font-black text-white">复核清单</p>
                      <div className="mt-3 space-y-2 text-[10px] text-slate-300">
                        {["字段结构已读取", "样本质量已检查", "图表文件可下载"].map((item) => (
                          <p key={item} className="flex items-center gap-2">
                            <CheckCircle2 size={12} className="text-emerald-300" />
                            {item}
                          </p>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              <div className="absolute bottom-0 left-0 right-0 border-t border-white/10 bg-slate-950/70 px-4 py-3">
                <div className="flex items-center gap-3">
                  <button
                    type="button"
                    aria-label="播放产品演示"
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white text-[#0f172a] transition-transform hover:scale-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-[#0f172a] active:scale-100"
                  >
                    <Play size={16} fill="currentColor" />
                  </button>
                  <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-white/12">
                    <div className="h-full rounded-full bg-[#a78bfa] animate-progress" />
                  </div>
                  <span className="font-mono text-[10px] font-bold text-slate-300">00:42</span>
                </div>
              </div>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}

export default function Home() {
  const router = useRouter();
  const { user, isInitialized } = useAuth();
  const [loginOpen, setLoginOpen] = useState(false);

  const openLogin = () => {
    setLoginOpen(true);
  };

  if (!isInitialized) {
    return <InitializingScreen />;
  }

  return (
    <>
      <LandingPage
        isLoggedIn={Boolean(user)}
        userName={user?.nickname || user?.username || null}
        onLogin={openLogin}
        onOpenWorkspace={() => router.push("/workspace")}
        onOpenClassic={() => router.push("/classic")}
      />
      <LoginModal isOpen={loginOpen} onClose={() => setLoginOpen(false)} />
    </>
  );
}
