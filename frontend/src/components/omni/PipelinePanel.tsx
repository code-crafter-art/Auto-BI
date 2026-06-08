"use client";

import React, { useState, useCallback, useEffect } from "react";
import MarkdownText from "@/components/chat/MarkdownText";
import { Play, Code2, Copy, Check, StopCircle, ArrowLeft, Download, FileText, Sparkles } from "lucide-react";
import { omniDownloadGeneratedFile } from "@/lib/api/client";
import type { ChatMessage, OmniArtifactRef, OmniMode, OmniOutputType, OmniTaskOptions, StageId, StageStatus } from "./types";

interface PipelineStage {
  id: StageId;
  label: string;
  icon: string;
}

const STAGES: PipelineStage[] = [
  { id: "understand", label: "理解数据", icon: "📖" },
  { id: "execute", label: "执行分析", icon: "⚡" },
  { id: "report", label: "生成报告", icon: "📊" },
];

interface TechDetails {
  analysis?: string;
  code?: string;
  stdout?: string;
  stderr?: string;
}

interface PipelinePanelProps {
  onSendMessage: (query: string, options: OmniTaskOptions) => void;
  onCancel: () => void;
  onRunCode: (code: string) => void;
  loading: boolean;
  streamingStatus: string | null;
  stageStatuses: Record<StageId, StageStatus>;
  messages: ChatMessage[];
  executableCode: string | null;
  techDetails?: TechDetails;
  showTechDetails?: boolean;
  onToggleTechDetails?: () => void;
  contextFilenames: string[];
}

async function downloadArtifact(filename: string) {
  const blob = await omniDownloadGeneratedFile(filename);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function ArtifactChips({ artifacts }: { artifacts?: OmniArtifactRef[] }) {
  if (!artifacts?.length) return null;
  return (
    <div className="mt-3 flex flex-wrap gap-1.5">
      {artifacts.map((artifact) => (
        <button
          key={artifact.filename}
          type="button"
          onClick={() => downloadArtifact(artifact.filename).catch(() => alert("下载失败，请稍后重试"))}
          className="inline-flex max-w-[220px] items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[10px] font-medium text-emerald-700 hover:bg-emerald-100 transition-colors"
          title={`下载 ${artifact.filename}`}
        >
          <FileText size={11} className="shrink-0" />
          <span className="truncate">{artifact.filename}</span>
          <Download size={10} className="shrink-0" />
        </button>
      ))}
    </div>
  );
}

export default function PipelinePanel({
  onSendMessage,
  onCancel,
  onRunCode,
  loading,
  streamingStatus,
  stageStatuses,
  messages,
  executableCode,
  techDetails,
  showTechDetails,
  onToggleTechDetails,
  contextFilenames,
}: PipelinePanelProps) {
  const [query, setQuery] = useState("");
  const [selectedMode, setSelectedMode] = useState<OmniMode>("analysis");
  const [outputType, setOutputType] = useState<OmniOutputType>("auto");
  const [editedCode, setEditedCode] = useState("");
  const [copied, setCopied] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  // Update edited code whenever new executable code arrives
  React.useEffect(() => {
    if (!executableCode) return;
    const timer = window.setTimeout(() => setEditedCode(executableCode), 0);
    return () => window.clearTimeout(timer);
  }, [executableCode]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim() || loading) return;
    const effectiveOutputType: OmniOutputType = selectedMode === "transform" && outputType === "auto" ? "table" : outputType;
    onSendMessage(query.trim(), { mode: selectedMode, outputType: effectiveOutputType });
    setQuery("");
  };

  const handleRunEditedCode = useCallback(() => {
    if (!editedCode.trim() || loading) return;
    onRunCode(editedCode.trim());
  }, [editedCode, loading, onRunCode]);

  const handleCopyCode = useCallback(async () => {
    if (!editedCode) return;
    try {
      await navigator.clipboard.writeText(editedCode);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // fallback
    }
  }, [editedCode]);

  const chatEndRef = React.useRef<HTMLDivElement>(null);
  React.useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const [dotCount, setDotCount] = useState(0);
  useEffect(() => {
    if (!loading) {
      const resetTimer = window.setTimeout(() => setDotCount(0), 0);
      return () => window.clearTimeout(resetTimer);
    }
    const timer = window.setInterval(() => setDotCount((c) => (c + 1) % 4), 500);
    return () => window.clearInterval(timer);
  }, [loading]);

  const getStageStatus = (id: StageId) => stageStatuses[id] || "idle";
  const quickPrompts = selectedMode === "transform"
    ? ["清洗缺失值和重复行，并导出新的结果表", "按关键字段合并多个表，并生成汇总 CSV", "识别异常值，新增标记列并保存处理后的数据"]
    : ["生成一份数据质量和字段概览报告", "找出最重要的业务趋势并生成关键图表", "分析核心指标的分布、相关性和异常点"];

  return (
    <div className="flex flex-col h-full bg-[#eef3fa]">
      {/* Pipeline progress bar */}
      <div className="bg-white border-b border-[#e2e6ed] px-4 pt-3 pb-2 shadow-sm">
        {/* Top bar: version switcher only - Profile moved to Sidebar */}
        <div className="flex justify-between items-center -mt-1 mb-1">
          <a
            href="/classic"
            className="flex items-center gap-1 text-[10px] text-slate-400 hover:text-[#7c3aed] transition-colors px-1.5 py-1 rounded hover:bg-[#ede9fe]/30"
          >
            <ArrowLeft size={10} />
            经典版
          </a>
          <div></div>
        </div>
        {/* Overall progress bar */}
        {STAGES.some((s) => getStageStatus(s.id) !== "idle") && (
          <div className="w-full h-1 bg-slate-100 rounded-full mb-3 overflow-hidden">
            <div
              className="h-full bg-gradient-to-r from-[#7c3aed] via-[#a78bfa] to-[#7c3aed] rounded-full transition-all duration-700 ease-out"
              style={{
                width: `${Math.round(
                  (STAGES.filter((s) => getStageStatus(s.id) === "done").length /
                    STAGES.length) *
                    100
                )}%`,
              }}
            />
          </div>
        )}

        {/* Step indicators */}
        <div className="flex items-center justify-between gap-1">
          {STAGES.map((stage, i) => {
            const status = getStageStatus(stage.id);
            const isActive = status === "active";
            return (
              <React.Fragment key={stage.id}>
                <div className="flex flex-col items-center gap-1 min-w-0">
                  {/* Icon circle */}
                  <div
                    className={`relative w-9 h-9 rounded-full flex items-center justify-center text-xs font-bold transition-all duration-500 ${
                      isActive
                        ? "bg-[#7c3aed] text-white ring-4 ring-[#ede9fe] shadow-lg shadow-[#7c3aed]/20 scale-110"
                        : status === "done"
                        ? "bg-[#5b6478] text-white"
                        : status === "error"
                        ? "bg-red-500 text-white"
                        : "bg-slate-100 text-slate-400"
                    }`}
                    title={`${stage.label}${status === "error" ? " — 出错" : ""}`}
                  >
                    {status === "done" ? (
                      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
                      </svg>
                    ) : status === "error" ? (
                      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M6 18L18 6M6 6l12 12" />
                      </svg>
                    ) : (
                      <span>{stage.icon}</span>
                    )}
                    {/* Active rotating dashed ring */}
                    {isActive && (
                      <span className="absolute -inset-1.5 rounded-full border-2 border-[#7c3aed]/50 border-dashed animate-rotate-dash" />
                    )}
                  </div>
                  {/* Label with animated dots for active step */}
                  <span
                    className={`text-[10px] font-medium whitespace-nowrap transition-colors duration-300 ${
                      isActive
                        ? "text-[#7c3aed] font-semibold"
                        : status === "done"
                        ? "text-[#7c3aed]"
                        : status === "error"
                        ? "text-red-600"
                        : "text-slate-400"
                    }`}
                  >
                    {isActive ? (
                      <span className="flex items-center gap-1">
                        <span className="relative flex h-1.5 w-1.5">
                          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75" />
                          <span className="relative inline-flex rounded-full h-1.5 w-1.5 bg-[#7c3aed]" />
                        </span>
                        {stage.label}
                        <span className="text-blue-400 font-mono">
                          {".".repeat(dotCount)}{" ".repeat(3 - dotCount)}
                        </span>
                      </span>
                    ) : (
                      stage.label
                    )}
                  </span>
                  {/* Streaming status for active step — shown below label */}
                  {isActive && streamingStatus && (
                    <span className="text-[9px] text-[#7c3aed]/70 whitespace-nowrap max-w-[90px] truncate group-hover:max-w-none transition-all">
                      {streamingStatus}
                    </span>
                  )}
                </div>
                {i < STAGES.length - 1 && (
                  <div className="flex-1 mx-1 relative">
                    <div
                      className={`h-0.5 rounded-full transition-colors duration-500 ${
                        status === "done" ? "bg-[#7c3aed]/30" : "bg-slate-200"
                      }`}
                    />
                    {isActive && (
                      <div className="absolute top-0 left-0 h-0.5 rounded-full bg-[#a78bfa] animate-pulse" style={{ width: "60%" }} />
                    )}
                  </div>
                )}
              </React.Fragment>
            );
          })}

        </div>
      </div>

      {/* Chat / Output area */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4" id="omni-chat-area">
        {messages.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full text-center text-slate-400">
            <div className="w-16 h-16 rounded-full bg-slate-100 flex items-center justify-center mb-3">
              <span className="text-2xl">🔬</span>
            </div>
            <p className="text-sm font-medium">OmniData-Agent</p>
            <p className="text-xs mt-1 max-w-xs">
              上传数据文件，输入分析需求，AI 将自动完成数据分析全流程
            </p>
            <div className="mt-5 grid w-full max-w-xl grid-cols-1 gap-2 px-2 sm:grid-cols-3">
              {quickPrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => setQuery(prompt)}
                  className="rounded-2xl border border-white bg-white/70 p-3 text-left text-[11px] leading-relaxed text-slate-500 shadow-sm hover:border-[#7c3aed]/20 hover:text-[#7c3aed] hover:shadow-md transition-all"
                >
                  <span className="mb-1 flex items-center gap-1 font-semibold text-slate-600">
                    <Sparkles size={12} className="text-[#7c3aed]" />
                    快捷任务
                  </span>
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg) => (
          <div key={msg.id} className="animate-fade-in-up">
            {msg.type === "image" && msg.imageData ? (
              <div className="flex justify-center">
                <img
                  src={msg.imageData}
                  alt="分析图表"
                  className="rounded-xl border border-slate-200 max-w-full shadow-sm"
                  style={{ maxHeight: "400px" }}
                />
              </div>
            ) : (
              <div
                className={`p-3 rounded-xl text-sm leading-relaxed ${
                  msg.role === "user"
                    ? "bg-white text-slate-800 border border-slate-200 ml-12 shadow-sm border-l-4 border-l-[#7c3aed]"
                    : msg.type === "error"
                    ? "bg-red-50 text-red-700 border border-red-200 mr-12"
                    : "bg-white text-slate-700 border border-slate-200 mr-12 shadow-sm"
                }`}
              >
                <MarkdownText text={msg.content} />
                {msg.role === "assistant" && <ArtifactChips artifacts={msg.artifacts} />}
              </div>
            )}
          </div>
        ))}

        <div ref={chatEndRef} />
      </div>

      {/* Technical Details — collapsible panel (hidden by default) */}
      {(techDetails?.analysis || techDetails?.code || techDetails?.stdout || techDetails?.stderr) && (
        <div className="border-t border-[#e2e6ed] bg-white">
          <button
            onClick={onToggleTechDetails}
            className="w-full flex items-center justify-between px-4 py-2 text-xs text-slate-400 hover:text-[#7c3aed] hover:bg-[#ede9fe]/20 transition-colors"
          >
            <span className="flex items-center gap-1.5">
              <Code2 size={12} />
              技术详情
            </span>
            <svg
              className={`w-3 h-3 transition-transform ${showTechDetails ? "rotate-180" : ""}`}
              fill="none" viewBox="0 0 24 24" stroke="currentColor"
            >
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
            </svg>
          </button>

          {showTechDetails && (
            <div className="max-h-[300px] overflow-y-auto border-t border-[#eef0f4]">
              {/* Analysis text */}
              {techDetails?.analysis && (
                <div className="px-4 py-3 border-b border-[#eef0f4]">
                  <h4 className="text-[10px] uppercase tracking-wider font-semibold text-[#919bac] mb-2">分析过程</h4>
                  <pre className="text-[11px] text-slate-600 whitespace-pre-wrap leading-relaxed font-mono">{techDetails.analysis}</pre>
                </div>
              )}

              {/* Generated code */}
              {techDetails?.code && (
                <div className="px-4 py-3 border-b border-[#eef0f4]">
                  <div className="flex items-center justify-between mb-2">
                    <h4 className="text-[10px] uppercase tracking-wider font-semibold text-[#919bac]">生成代码</h4>
                    <div className="flex items-center gap-1">
                      <button
                        onClick={handleCopyCode}
                        className="p-1 text-slate-400 hover:text-slate-600 rounded transition-colors"
                        title="复制代码"
                      >
                        {copied ? <Check size={11} /> : <Copy size={11} />}
                      </button>
                      <button
                        onClick={handleRunEditedCode}
                        disabled={loading}
                        className="flex items-center gap-1 px-2 py-1 bg-[#7c3aed] hover:bg-[#6d28d9] disabled:opacity-50 text-white text-[10px] font-medium rounded-lg transition-colors"
                      >
                        <Play size={10} />
                        运行
                      </button>
                    </div>
                  </div>
                  <textarea
                    value={editedCode}
                    onChange={(e) => setEditedCode(e.target.value)}
                    className="code-editor w-full min-h-[80px] max-h-[200px] p-2.5 bg-slate-900 text-slate-100 border border-slate-700 rounded-lg resize-y text-[11px] leading-relaxed"
                    spellCheck={false}
                  />
                </div>
              )}

              {/* stdout/stderr */}
              {techDetails?.stdout && (
                <div className="px-4 py-3 border-b border-[#eef0f4]">
                  <h4 className="text-[10px] uppercase tracking-wider font-semibold text-[#919bac] mb-2">执行输出</h4>
                  <pre className="text-[11px] text-slate-600 whitespace-pre-wrap leading-relaxed font-mono bg-slate-50 rounded-lg p-2.5">{techDetails.stdout}</pre>
                </div>
              )}
              {techDetails?.stderr && (
                <div className="px-4 py-3">
                  <h4 className="text-[10px] uppercase tracking-wider font-semibold text-red-400 mb-2">错误输出</h4>
                  <pre className="text-[11px] text-red-600 whitespace-pre-wrap leading-relaxed font-mono bg-red-50 rounded-lg p-2.5">{techDetails.stderr}</pre>
                </div>
              )}
            </div>
          )}
        </div>
      )}
      {/* Chat Input Base - Gemini-style pill */}
      <div className="border-t border-[#e2e6ed] bg-white px-4 py-3 shadow-[0_-1px_3px_rgba(0,0,0,0.03)]">
        {contextFilenames.length > 0 ? (
          <div className="mb-2 flex flex-wrap items-center gap-1.5">
            <span className="text-[10px] font-semibold text-slate-400">本次任务文件</span>
            {contextFilenames.slice(0, 4).map((filename) => (
              <span key={filename} className="max-w-[160px] truncate rounded-full bg-[#ede9fe] px-2 py-0.5 text-[10px] text-[#7c3aed]" title={filename}>
                {filename}
              </span>
            ))}
            {contextFilenames.length > 4 && (
              <span className="text-[10px] text-slate-400">+{contextFilenames.length - 4}</span>
            )}
          </div>
        ) : (
          <div className="mb-2 text-[10px] text-amber-500">未选择任务文件：本次请求将不附带数据上下文</div>
        )}
        <form onSubmit={handleSubmit}>
          <div
            className={
              "flex items-center gap-1.5 px-5 py-2.5 rounded-full border border-slate-300/60 bg-zinc-50 shadow-sm transition-all duration-200" +
              (loading ? " opacity-70" : " focus-within:border-[#7c3aed]/40 focus-within:shadow-[0_0_0_3px_rgba(124,58,237,0.08)] focus-within:bg-white")
            }
          >
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="输入您的数据处理需求..."
              className="flex-1 min-w-0 bg-transparent text-sm text-slate-700 placeholder-slate-400 outline-none border-none"
              disabled={loading}
            />

            {loading ? (
              <button
                type="button"
                onClick={onCancel}
                className="shrink-0 flex items-center gap-1.5 px-4 py-1.5 bg-red-50 text-red-600 text-xs font-medium rounded-full hover:bg-red-100 transition-colors border border-red-200"
              >
                <StopCircle size={14} />
                取消
              </button>
            ) : (
              <>
                <select
                  value={outputType}
                  onChange={(e) => setOutputType(e.target.value as OmniOutputType)}
                  className="hidden sm:block shrink-0 rounded-full border border-slate-200 bg-slate-100 px-2.5 py-1 text-xs text-slate-500 outline-none hover:bg-slate-50 focus:border-[#7c3aed]/40"
                  title="输出目标"
                >
                  <option value="auto">自动输出</option>
                  <option value="report">报告</option>
                  <option value="chart">图表</option>
                  <option value="table">表格</option>
                  <option value="file">文件</option>
                </select>
                <div className="relative shrink-0">
                  <button
                    type="button"
                    onClick={() => setMenuOpen(!menuOpen)}
                    className={
                      "flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium transition-all border" +
                      (selectedMode === 'analysis'
                        ? " bg-blue-50 text-blue-700 border-blue-200"
                        : selectedMode === 'transform'
                        ? " bg-emerald-50 text-emerald-700 border-emerald-200"
                        : " bg-slate-100 text-slate-500 border-transparent")
                    }
                  >
                    {selectedMode === 'analysis' ? '📊' : selectedMode === 'transform' ? '🛠️' : '⚙️'}
                    <span className="hidden sm:inline ml-0.5">
                      {selectedMode === 'analysis' ? '智能数据分析' : selectedMode === 'transform' ? '智能数据编辑' : '任务模式'}
                    </span>
                    <svg className={"w-3.5 h-3.5 transition-transform" + (menuOpen ? " rotate-180" : "")} fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                    </svg>
                  </button>

                  {menuOpen && (
                    <div className="absolute bottom-full right-0 mb-1.5 w-72 bg-white rounded-2xl shadow-xl border border-slate-200 py-2 z-50 animate-fade-in-up">
                      <div className="px-4 py-1.5 text-[10px] text-slate-400 font-semibold uppercase tracking-wider">选择任务模式</div>

                      <button
                        type="button"
                        onClick={() => { setSelectedMode('analysis'); setMenuOpen(false); }}
                        className={"w-full flex items-start gap-3 px-4 py-2.5 text-left transition-colors" + (selectedMode === 'analysis' ? " bg-blue-50/60" : " hover:bg-slate-50")}
                      >
                        <span className="text-base mt-0.5">📊</span>
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="text-sm font-semibold text-slate-800">智能数据分析</span>
                            {selectedMode === 'analysis' && <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-blue-100 text-blue-700 font-medium">当前</span>}
                          </div>
                          <p className="text-[11px] text-slate-500 mt-0.5 leading-relaxed">探索性数据分析、假设检验、回归分析、生成统计图表（只读/洞察模式）</p>
                        </div>
                      </button>

                      <div className="mx-4 my-1 h-px bg-slate-100" />

                      <button
                        type="button"
                        onClick={() => { setSelectedMode('transform'); setMenuOpen(false); }}
                        className={"w-full flex items-start gap-3 px-4 py-2.5 text-left transition-colors" + (selectedMode === 'transform' ? " bg-emerald-50/60" : " hover:bg-slate-50")}
                      >
                        <span className="text-base mt-0.5">🛠️</span>
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="text-sm font-semibold text-slate-800">智能数据编辑</span>
                            {selectedMode === 'transform' && <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-emerald-100 text-emerald-700 font-medium">当前</span>}
                          </div>
                          <p className="text-[11px] text-slate-500 mt-0.5 leading-relaxed">清洗缺失值、异常值处理、新增特征列、行列过滤、修改表格内容（写回/修改模式）</p>
                        </div>
                      </button>
                    </div>
                  )}
                </div>

                <button
                  type="submit"
                  disabled={!query.trim()}
                  className={
                    "shrink-0 w-8 h-8 rounded-full flex items-center justify-center transition-all duration-200" +
                    (query.trim()
                      ? " bg-[#7c3aed] text-white shadow-sm hover:shadow-md hover:bg-[#6d28d9] active:scale-95"
                      : " bg-slate-200 text-slate-400 cursor-not-allowed")
                  }
                >
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                    <line x1="22" y1="2" x2="11" y2="13" />
                    <polygon points="22 2 15 22 11 13 2 9 22 2" />
                  </svg>
                </button>
              </>
            )}
          </div>
        </form>
      </div>

    </div>
  );
}
