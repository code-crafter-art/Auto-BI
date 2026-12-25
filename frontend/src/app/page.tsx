"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/contexts/AuthContext";
import LoginModal from "@/components/auth/LoginModal";
import { checkPetPermission } from "@/lib/api/pet";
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
  PawPrint,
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
};

function InitializingScreen() {
  const steps = ["连接分析引擎", "读取用户工作区", "准备数据面板"];

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-x-hidden bg-slate-50 px-4 py-6 sm:px-6">
      <div className="relative w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-4">
          <div className="relative flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-blue-600 text-white shadow-sm">
            <Database size={24} />
          </div>
          <div className="text-left">
            <p className="text-lg font-semibold tracking-tight text-slate-900">Auto-BI 正在启动</p>
            <p className="mt-1 text-sm font-medium text-slate-500">正在准备你的智能分析工作台</p>
          </div>
        </div>

        <div className="mt-6 overflow-hidden rounded-full bg-slate-100">
          <div className="h-1.5 rounded-full bg-blue-600 animate-progress" />
        </div>

        <div className="mt-6 space-y-2.5">
          {steps.map((step, index) => (
            <div key={step} className="flex items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600">
                {index === 0 ? <Cpu size={14} /> : index === 1 ? <ShieldCheck size={14} /> : <BarChart3 size={14} />}
              </span>
              <span className="text-sm font-medium text-slate-700">{step}</span>
              <span className="ml-auto h-1.5 w-1.5 rounded-full bg-blue-600/40" />
            </div>
          ))}
        </div>

        <div className="mt-5 rounded-xl bg-slate-900 p-3 font-mono text-[10px] leading-5 text-slate-300">
          <p className="text-slate-400">boot workspace</p>
          <p>profile files, restore session, prepare charts</p>
          <p className="text-emerald-400">status: initializing</p>
        </div>
      </div>
    </div>
  );
}

function WorkspacePicker({ userName, onOpenWorkspace }: Pick<LandingPageProps, "userName" | "onOpenWorkspace">) {
  const modes = [
    {
      title: "智能分析工作台",
      subtitle: "一站式数据分析解决方案",
      detail: "三栏工作台会同时保留数据文件、Agent 执行过程、图表和报告，适合完整分析任务。",
      action: "进入工作区",
      icon: Workflow,
      tone: "bg-blue-600 text-white",
      surface: "border-slate-200 bg-white shadow-sm hover:shadow-md hover:border-blue-600/40",
      onClick: onOpenWorkspace,
      points: ["上传 CSV / Excel / JSON / PDF", "查看代码执行过程", "集中管理生成结果"],
    },
  ];

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <div className="mx-auto flex min-h-screen max-w-7xl flex-col px-4 py-4 sm:px-8 lg:px-10">
        <header className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-50 text-blue-600">
              <Database size={18} />
            </span>
            <div>
              <p className="text-sm font-semibold leading-none tracking-tight">Auto-BI</p>
              <p className="mt-1 text-[11px] font-medium text-slate-500">工作台入口</p>
            </div>
          </div>
          <div className="min-w-0 max-w-[44vw] truncate flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-600 sm:max-w-none">
            <ShieldCheck size={14} className="text-emerald-600" />
            {userName || "已登录"}
          </div>
        </header>

        <main className="grid flex-1 gap-4 py-5 sm:gap-6 sm:py-8 lg:grid-cols-[0.72fr_1.28fr] lg:items-stretch">
          <section className="rounded-2xl border border-slate-200 bg-slate-900 p-6 text-white shadow-sm sm:p-8">
            <div className="flex h-full flex-col justify-between gap-10">
              <div>
                <div className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium text-slate-200">
                  <Gauge size={14} className="text-blue-400" />
                  选择今天的分析入口
                </div>
                <h1 className="mt-6 max-w-xl text-2xl font-semibold leading-tight tracking-tight sm:mt-7 sm:text-3xl">
                  欢迎回来，准备开始数据分析。
                </h1>
                <p className="mt-5 max-w-lg text-sm leading-7 text-slate-400 sm:text-base">
                  上传数据文件，用中文提出分析需求，系统将自动生成代码，执行分析并展示可视化结果。
                </p>
              </div>

              <div className="rounded-xl border border-white/10 bg-white/5 p-4">
                <p className="text-xs font-semibold text-slate-200">当前准备状态</p>
                <div className="mt-4 space-y-3">
                  {[
                    { label: "用户身份已确认", icon: ShieldCheck },
                    { label: "业务数据库已连接", icon: Database },
                    { label: "分析组件可用", icon: BarChart3 },
                  ].map(({ label, icon: Icon }) => (
                    <div key={label} className="flex items-center gap-3 text-sm font-medium text-slate-300">
                      <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-400">
                        <Icon size={15} />
                      </span>
                      {label}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </section>

          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            <div className="mb-5 flex flex-col justify-between gap-3 border-b border-slate-100 pb-5 sm:flex-row sm:items-end">
              <div>
                <h2 className="text-xl font-semibold tracking-tight sm:text-2xl">开始分析</h2>
                <p className="mt-2 text-sm leading-6 text-slate-500">一站式完成数据分析全流程。</p>
              </div>
              <span className="w-fit rounded-full bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-700">智能分析入口</span>
            </div>

            <div className="grid gap-4">
              {modes.map(({ title, subtitle, detail, action, icon: Icon, tone, surface, onClick, points }) => (
                <button
                  key={title}
                  type="button"
                  onClick={onClick}
                  className={`group w-full rounded-xl border p-5 text-left transition-all duration-200 hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:ring-offset-2 active:translate-y-0 ${surface}`}
                >
                  <div className="grid gap-4 sm:gap-5 lg:grid-cols-[auto_1fr_auto] lg:items-start">
                    <span className={`flex h-12 w-12 items-center justify-center rounded-xl ${tone}`}>
                      <Icon size={22} />
                    </span>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-lg font-semibold tracking-tight text-slate-900">{title}</h3>
                        {title === "新版工作区" ? (
                          <span className="rounded-full bg-emerald-50 px-2 py-1 text-[11px] font-semibold text-emerald-700">推荐</span>
                        ) : null}
                      </div>
                      <p className="mt-2 text-sm font-medium text-slate-700">{subtitle}</p>
                      <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-500">{detail}</p>
                      <div className="mt-4 flex flex-wrap gap-2">
                        {points.map((point) => (
                          <span key={point} className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-600">
                            {point}
                          </span>
                        ))}
                      </div>
                    </div>
                    <span className="inline-flex items-center gap-1 text-sm font-semibold text-blue-700 lg:pt-1">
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

function LandingPage({ isLoggedIn, userName, onLogin, onOpenWorkspace }: LandingPageProps) {
  const [hasPetPermission, setHasPetPermission] = useState(false);

  // 检查宠物权限
  useEffect(() => {
    if (isLoggedIn) {
      checkPetPermission()
        .then((perm) => setHasPetPermission(perm.has_permission))
        .catch(() => setHasPetPermission(false));
    }
  }, [isLoggedIn]);

  const pipeline = [
    { label: "读取数据", detail: "900 行订单样本", icon: FileSpreadsheet, state: "完成" },
    { label: "生成代码", detail: "Python 分析脚本", icon: Code2, state: "执行中" },
    { label: "沉淀结果", detail: "图表、表格、报告", icon: BarChart3, state: "待复核" },
  ];

  const bars = [54, 78, 46, 88, 64, 72, 58, 94, 70, 82, 52, 76];

  if (isLoggedIn) {
    return <WorkspacePicker userName={userName} onOpenWorkspace={onOpenWorkspace} />;
  }

  return (
    <div className="relative min-h-screen overflow-x-hidden bg-slate-50 text-slate-900">
      <nav className="relative mx-auto flex max-w-7xl items-center justify-between px-4 py-4 sm:px-8 sm:py-5 lg:px-10">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600 text-white shadow-sm">
            <Database size={20} />
          </span>
          <div>
            <p className="text-base font-semibold leading-none tracking-tight">Auto-BI</p>
            <p className="mt-1 text-[11px] font-medium text-slate-500">智能业务数据分析工作站</p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {isLoggedIn ? (
            <>
              {hasPetPermission && (
                <button
                  type="button"
                  onClick={() => window.open('/pet', '_blank')}
                  className="hidden items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-600 transition-colors hover:bg-slate-50 hover:text-slate-900 sm:flex"
                >
                  <PawPrint size={15} className="text-blue-600" />
                  我的宠物
                </button>
              )}
              <div className="hidden items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 sm:flex">
                <ShieldCheck size={15} className="text-emerald-600" />
                {userName || "已登录"}
              </div>
            </>
          ) : (
            <span className="hidden rounded-lg border border-slate-200 bg-white px-4 py-2 text-xs font-medium text-slate-500 sm:inline-flex">
              本地数据分析工作台
            </span>
          )}
        </div>
      </nav>

      <main className="relative mx-auto grid max-w-7xl grid-cols-1 gap-10 px-4 pb-12 pt-4 sm:px-8 sm:pt-5 lg:min-h-[calc(100vh-86px)] lg:grid-cols-[0.95fr_1.05fr] lg:items-center lg:gap-12 lg:px-10">
        <section className="max-w-3xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 shadow-sm">
            <Sparkles size={14} className="text-blue-600" />
            数据接入、代码执行、结果复核集中完成
          </div>

          <h1 className="mt-6 max-w-3xl text-[2.4rem] font-semibold leading-[1.08] tracking-tight text-slate-900 sm:mt-7 md:text-5xl lg:text-[4.25rem] lg:leading-[1.02]">
            让业务数据分析，像观看一场实时演示。
          </h1>

          <p className="mt-6 max-w-2xl text-base leading-8 text-slate-600 md:text-lg">
            上传文件，选择分析范围，用中文提出问题。Auto-BI 会写代码、执行分析，并把图表、表格和报告留在工作区中复核。
          </p>

          {isLoggedIn ? (
            <div className="mt-9 grid gap-3 sm:grid-cols-1">
              <button
                type="button"
                onClick={onOpenWorkspace}
                className="group flex h-full flex-col items-start rounded-xl border border-slate-200 bg-white p-5 text-left text-slate-900 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:border-blue-600/40 hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:ring-offset-2 active:translate-y-0"
              >
                <span className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-blue-50 text-blue-600">
                  <Workflow size={19} />
                </span>
                <span className="text-base font-semibold">智能分析工作台</span>
                <span className="mt-2 text-sm leading-6 text-slate-500">上传文件，用中文提问，查看代码执行过程，管理分析结果。</span>
                <span className="mt-5 inline-flex items-center gap-1 text-sm font-semibold text-blue-700">
                  开始分析
                  <ArrowRight size={15} className="transition-transform group-hover:translate-x-0.5" />
                </span>
              </button>
            </div>
          ) : (
            <div className="mt-9 flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={onLogin}
                className="group inline-flex items-center justify-center gap-2 rounded-xl bg-blue-600 px-6 py-3.5 text-sm font-semibold text-white shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:ring-offset-2 active:translate-y-0"
              >
                <LockKeyhole size={17} />
                登录并开始分析
                <ArrowRight size={17} className="transition-transform group-hover:translate-x-0.5" />
              </button>
              <span className="text-sm font-medium text-slate-500">支持 CSV、Excel、SQLite、JSON</span>
            </div>
          )}

          <div className="mt-9 grid max-w-xl grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              { label: "文件画像", icon: FileCheck2 },
              { label: "Python 沙箱", icon: Cpu },
              { label: "图表生成", icon: Gauge },
              { label: "报告归档", icon: Layers3 },
            ].map(({ label, icon: Icon }) => (
              <div key={label} className="rounded-xl border border-slate-200 bg-white px-3 py-3 text-sm font-semibold text-slate-700 shadow-sm">
                <Icon size={16} className="mb-2 text-blue-600" />
                {label}
              </div>
            ))}
          </div>
        </section>

        <section className="relative">
          <div className="relative overflow-hidden rounded-2xl border border-slate-200 bg-slate-900 shadow-sm">
            <div className="flex items-center justify-between gap-4 border-b border-white/10 bg-white/5 px-4 py-3 sm:px-5">
              <div className="flex items-center gap-2 text-xs font-medium text-slate-300">
                <span className="flex h-5 w-5 items-center justify-center rounded bg-blue-600 text-white">
                  <Database size={12} />
                </span>
                Auto-BI Workspace
              </div>
              <div className="flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-[11px] font-medium text-slate-300">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                实时演示画面
              </div>
            </div>

            <div className="relative min-h-[620px] overflow-hidden bg-slate-900 p-4 sm:p-5 lg:aspect-[16/10] lg:min-h-0">
              <div className="relative grid h-full grid-cols-1 gap-3 lg:grid-cols-[0.78fr_1.22fr]">
                <div className="flex min-h-0 flex-col gap-3">
                  <div className="rounded-xl border border-white/10 bg-white/5 p-3">
                    <div className="mb-3 flex items-center justify-between">
                      <p className="text-xs font-semibold text-white">分析文件</p>
                      <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-medium text-emerald-400">3 个已选</span>
                    </div>
                    <div className="space-y-2">
                      {["orders_2026.csv", "channel_profit.xlsx", "region_score.json"].map((file, index) => (
                        <div key={file} className="flex items-center gap-2 rounded-lg border border-white/10 bg-slate-950/40 p-2">
                          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-blue-500/15 text-blue-400">
                            <FileSpreadsheet size={13} />
                          </span>
                          <div className="min-w-0 flex-1">
                            <p className="truncate text-[11px] font-medium text-slate-200">{file}</p>
                            <p className="text-[9px] text-slate-500">已加入分析范围</p>
                          </div>
                          {index < 2 ? <CheckCircle2 size={14} className="text-emerald-400" /> : null}
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="rounded-xl border border-white/10 bg-white/5 p-3">
                    <div className="flex items-center gap-2 text-xs font-semibold text-white">
                      <Zap size={14} className="text-amber-400" />
                      自动生成结论
                    </div>
                    <p className="mt-2 text-[11px] leading-5 text-slate-400">系统正在整理销售趋势、渠道利润率和异常订单。</p>
                  </div>
                </div>

                <div className="flex min-h-0 flex-col gap-3">
                  <div className="rounded-xl border border-white/10 bg-white/5 p-4">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <p className="text-xs font-semibold text-blue-400">Agent Pipeline</p>
                        <h2 className="mt-1 text-xl font-semibold tracking-tight text-white sm:text-2xl">销售趋势与利润率分析</h2>
                      </div>
                      <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-600 text-white">
                        <Play size={16} fill="currentColor" />
                      </span>
                    </div>

                    <div className="mt-4 grid grid-cols-3 gap-2">
                      {pipeline.map(({ label, detail, icon: Icon, state }) => (
                        <div key={label} className="rounded-lg border border-white/10 bg-slate-950/40 p-3">
                          <div className="mb-2 flex items-center justify-between gap-2">
                            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-white/10 text-blue-400">
                              <Icon size={14} />
                            </span>
                            <span className="text-[9px] font-medium text-slate-500">{state}</span>
                          </div>
                          <p className="text-[11px] font-semibold text-white">{label}</p>
                          <p className="mt-1 text-[9px] leading-4 text-slate-500">{detail}</p>
                        </div>
                      ))}
                    </div>

                    <div className="mt-4 rounded-lg bg-slate-950/60 p-3 font-mono text-[10px] leading-5 text-slate-300">
                      <p className="text-slate-400">$ python analysis.py</p>
                      <p>load selected files, profile columns, build charts</p>
                      <p className="text-emerald-400">status: artifacts ready for review</p>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-[1.05fr_0.95fr]">
                    <div className="rounded-xl border border-white/10 bg-white/5 p-4">
                      <div className="flex items-center justify-between">
                        <p className="text-[11px] font-semibold text-white">渠道利润率</p>
                        <p className="text-[10px] font-medium text-emerald-400">已生成图表</p>
                      </div>
                      <div className="mt-5 flex h-24 items-end gap-1.5">
                        {bars.map((height, index) => (
                          <span
                            key={index}
                            className="flex-1 rounded-t bg-blue-500"
                            style={{ height: `${height}%` }}
                          />
                        ))}
                      </div>
                    </div>
                    <div className="rounded-xl border border-white/10 bg-white/5 p-4">
                      <p className="text-[11px] font-semibold text-white">复核清单</p>
                      <div className="mt-3 space-y-2 text-[10px] text-slate-400">
                        {["字段结构已读取", "样本质量已检查", "图表文件可下载"].map((item) => (
                          <p key={item} className="flex items-center gap-2">
                            <CheckCircle2 size={12} className="text-emerald-400" />
                            {item}
                          </p>
                        ))}
                      </div>
                    </div>
                  </div>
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
      />
      <LoginModal isOpen={loginOpen} onClose={() => setLoginOpen(false)} />
    </>
  );
}
