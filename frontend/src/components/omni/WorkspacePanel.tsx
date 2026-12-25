"use client";

import React, { useCallback, useEffect, useId, useRef, useState } from "react";
import Link from "next/link";
import {
  Activity,
  Check,
  ChevronDown,
  ChevronRight,
  Database,
  FileSpreadsheet,
  FileText,
  History,
  LogOut,
  PanelLeftClose,
  Plus,
  ShieldCheck,
  Table2,
  Trash2,
  Upload,
  UserCircle,
  Wrench,
} from "lucide-react";
import { useAuth } from "@/lib/contexts/AuthContext";
import { getSemanticOverview, omniCleanupData, omniDeleteFile, omniPreviewFile, omniUploadFile } from "@/lib/api/client";
import { getApiBaseUrl } from "@/lib/config";
import LoginModal from "@/components/auth/LoginModal";
import ProfileModal from "@/components/auth/ProfileModal";
import type { LocalFileEntry, OmniFile, PreviewData } from "./types";

interface SemanticTable {
  name: string;
  row_count: number | null;
  description: string;
}

interface WorkspacePanelProps {
  files: OmniFile[];
  localFiles?: LocalFileEntry[];
  zeroUploadMode?: boolean;
  onToggleZeroUpload?: (val: boolean) => void;
  onAddLocalFiles?: (files: File[]) => Promise<void>;
  onSelectLocalFile?: (entry: LocalFileEntry) => void;
  onRemoveLocalFile?: (id: string) => void;
  onOpenLocalSql?: () => void;
  selectedFilenames: string[];
  loadError?: string | null;
  onRetryLoad?: () => void;
  onFilesChange: () => void;
  onSelectFile: (file: OmniFile, preview: PreviewData) => void;
  onToggleTaskFile: (filename: string) => void;
  onUploadedFilesSelected: (files: OmniFile[]) => void;
  onClearTaskFiles: () => void;
  onSelectAllTaskFiles: () => void;
  onInvertTaskFiles: () => void;
  onNewSession?: () => void;
  onOpenHistory?: () => void;
  onQuickPrompt?: (prompt: string) => void;
  onCollapse?: () => void;
}

function fmtRows(n: number | null) {
  if (n == null) return "";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`;
  return String(n);
}

function fmtSize(bytes: number) {
  if (bytes < 1024) return `${bytes}B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)}KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)}MB`;
}

export default function WorkspacePanel({
  files,
  localFiles = [],
  zeroUploadMode = true,
  onToggleZeroUpload,
  onAddLocalFiles,
  onSelectLocalFile,
  onRemoveLocalFile,
  onOpenLocalSql,
  selectedFilenames,
  onFilesChange,
  onSelectFile,
  onToggleTaskFile,
  onUploadedFilesSelected,
  onClearTaskFiles,
  onNewSession,
  onOpenHistory,
  onQuickPrompt,
  onCollapse,
}: WorkspacePanelProps) {
  const { user, token, logout } = useAuth();
  const [uploading, setUploading] = useState(false);
  const [uploadPct, setUploadPct] = useState(0);
  const [dragOver, setDragOver] = useState(false);
  const [activeFile, setActiveFile] = useState<string | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [loginOpen, setLoginOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [warehouseOpen, setWarehouseOpen] = useState(true);
  const [toolsOpen, setToolsOpen] = useState(false);
  const [tables, setTables] = useState<SemanticTable[]>([]);
  const [engineName, setEngineName] = useState("duckdb");
  const menuRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const inputId = useId();

  useEffect(() => {
    getSemanticOverview()
      .then((res) => {
        setTables(res.tables || []);
        setEngineName(res.engine || "duckdb");
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!menuOpen) return;
    const onDoc = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [menuOpen]);

  const handleUploadBatch = useCallback(
    async (incoming: File[]) => {
      const list = incoming.filter(Boolean);
      if (!list.length || uploading) return;
      if (zeroUploadMode && onAddLocalFiles) {
        setUploading(true);
        try {
          await onAddLocalFiles(list);
        } catch (err) {
          alert(err instanceof Error ? err.message : "本地解析失败");
        } finally {
          setUploading(false);
        }
        return;
      }
      setUploading(true);
      const uploaded: OmniFile[] = [];
      try {
        for (const file of list) {
          setUploadPct(0);
          const res = await omniUploadFile(file, token || undefined, (p) => setUploadPct(p));
          if (res?.filename) {
            const ext = file.name.includes(".") ? file.name.slice(file.name.lastIndexOf(".")).toLowerCase() : "";
            uploaded.push({ filename: res.filename, size: Number(res.size || file.size), ext });
          }
        }
        if (uploaded.length) onUploadedFilesSelected(uploaded);
        onFilesChange();
      } catch (err) {
        alert(err instanceof Error ? err.message : "上传失败");
      } finally {
        setUploading(false);
        setUploadPct(0);
      }
    },
    [onAddLocalFiles, onFilesChange, onUploadedFilesSelected, token, uploading, zeroUploadMode]
  );

  const handlePreview = async (f: OmniFile) => {
    setActiveFile(f.filename);
    try {
      const data = await omniPreviewFile(f.filename);
      onSelectFile(f, data);
    } catch {
      alert("预览失败");
    }
  };

  const handleDelete = async (filename: string) => {
    if (!confirm(`确认删除 "${filename}"？`)) return;
    try {
      await omniDeleteFile(filename);
      if (activeFile === filename) setActiveFile(null);
      if (selectedFilenames.includes(filename)) onToggleTaskFile(filename);
      onFilesChange();
    } catch (err) {
      alert(err instanceof Error ? err.message : "删除失败");
    }
  };

  return (
    <aside className="flex h-full flex-col bg-[#f2f4f7] text-zinc-800">
      {/* Brand header */}
      <div className="flex h-[56px] shrink-0 items-center justify-between px-4">
        <Link href="/" className="flex items-center gap-2">
          <span className="flex h-6 w-6 items-center justify-center rounded-md bg-gradient-to-br from-zinc-950 via-zinc-900 to-blue-950 text-white shadow-[0_2px_8px_-2px_rgba(37,99,235,0.45)] ring-1 ring-white/15">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
              <path d="M4 18V10" strokeLinecap="round" />
              <path d="M10 18V5" strokeLinecap="round" />
              <path d="M16 18v-5" strokeLinecap="round" />
              <path d="M22 18V8" strokeLinecap="round" />
            </svg>
          </span>
          <span className="text-[13.5px] font-semibold tracking-tight text-zinc-950">Auto-BI</span>
          <span className="rounded border border-blue-200/80 bg-blue-50/80 px-1 py-0 font-mono text-[9.5px] font-medium text-blue-700">v3</span>
        </Link>
        {onCollapse && (
          <button
            type="button"
            onClick={onCollapse}
            className="rounded-md p-1 text-zinc-400 transition-colors hover:bg-white/70 hover:text-zinc-800"
            title="收起侧边栏"
          >
            <PanelLeftClose size={15} />
          </button>
        )}
      </div>

      {/* Primary Action */}
      <div className="px-3 pb-3.5">
        <button
          type="button"
          onClick={onNewSession}
          className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-zinc-950 px-3 py-2 text-[12.5px] font-medium text-white shadow-[0_4px_12px_-4px_rgba(15,23,42,0.45),0_1px_0_rgba(255,255,255,0.14)_inset] transition-all hover:bg-zinc-800"
        >
          <Plus size={14} /> 新建分析
        </button>
      </div>

      {/* Scrollable Data Sources */}
      <div className="flex-1 space-y-5 overflow-y-auto px-2.5 pb-4">
        {/* Warehouse Section */}
        <div>
          <button
            type="button"
            onClick={() => setWarehouseOpen((v) => !v)}
            className="flex w-full items-center justify-between px-1.5 py-1 text-[10.5px] font-medium uppercase tracking-wider text-zinc-400 hover:text-zinc-700"
          >
            <span className="inline-flex items-center gap-1.5">
              {warehouseOpen ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
              数仓 · {engineName.toUpperCase()}
            </span>
            <span className="flex items-center gap-1 font-mono normal-case text-emerald-600">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              {tables.length}
            </span>
          </button>
          {warehouseOpen && (
            <div className="mt-1 space-y-0.5">
              {tables.map((t) => (
                <button
                  key={t.name}
                  type="button"
                  onClick={() => onQuickPrompt?.(`分析 ${t.name} 表的数据概览与关键指标`)}
                  className="group flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left transition-colors hover:bg-white/80 hover:shadow-[0_1px_2px_rgba(15,23,42,0.04)]"
                  title={t.description}
                >
                  <Table2 size={12.5} className="shrink-0 text-zinc-400 group-hover:text-blue-600" />
                  <span className="min-w-0 flex-1 truncate font-mono text-[11px] text-zinc-600 group-hover:text-zinc-950">
                    {t.name}
                  </span>
                  {t.row_count != null && (
                    <span className="shrink-0 font-mono text-[10px] tabular-nums text-zinc-400">
                      {fmtRows(t.row_count)}
                    </span>
                  )}
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Files Section: Zero-Upload Local vs Cloud */}
        <div>
          <div className="mb-1.5 flex items-center justify-between px-1.5">
            <span className="text-[10.5px] font-medium uppercase tracking-wider text-zinc-400">
              数据文件
            </span>
            {onToggleZeroUpload && (
              <div className="flex items-center rounded-md bg-zinc-200/70 p-0.5 text-[10px] font-medium">
                <button
                  type="button"
                  onClick={() => onToggleZeroUpload(true)}
                  className={`rounded px-1.5 py-0.5 transition-all ${
                    zeroUploadMode ? "bg-white text-emerald-700 shadow-sm" : "text-zinc-500 hover:text-zinc-800"
                  }`}
                  title="文件仅在浏览器内存解析，零上传不占服务器"
                >
                  零上传
                </button>
                <button
                  type="button"
                  onClick={() => onToggleZeroUpload(false)}
                  className={`rounded px-1.5 py-0.5 transition-all ${
                    !zeroUploadMode ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-500 hover:text-zinc-800"
                  }`}
                  title="上传至服务端供 AI Agent 分析"
                >
                  云端
                </button>
              </div>
            )}
          </div>

          {/* Quiet Drag Drop Trigger */}
          <div
            role="button"
            tabIndex={0}
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              void handleUploadBatch(Array.from(e.dataTransfer.files));
            }}
            onClick={() => !uploading && inputRef.current?.click()}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                inputRef.current?.click();
              }
            }}
            className={`mb-2 flex items-center justify-center gap-2 rounded-lg border border-dashed px-2.5 py-2.5 text-[11.5px] transition-colors ${
              dragOver
                ? "border-blue-500 bg-blue-50/60 text-blue-700"
                : zeroUploadMode
                ? "border-emerald-200 bg-emerald-50/40 text-emerald-800 hover:border-emerald-400"
                : "border-zinc-200 bg-white text-zinc-500 hover:border-zinc-300 hover:text-zinc-800"
            }`}
          >
            <input
              ref={inputRef}
              id={inputId}
              type="file"
              accept=".csv,.tsv,.xlsx,.xls,.parquet,.sqlite,.db,.json,.jsonl,.pdf"
              multiple
              className="hidden"
              onChange={(e) => {
                if (e.currentTarget.files) void handleUploadBatch(Array.from(e.currentTarget.files));
                e.currentTarget.value = "";
              }}
            />
            {zeroUploadMode ? <ShieldCheck size={13} className="shrink-0" /> : <Upload size={13} className="shrink-0" />}
            <span className="truncate">
              {uploading
                ? zeroUploadMode
                  ? "本地解析中..."
                  : `上传中 ${uploadPct}%`
                : zeroUploadMode
                ? "添加本地文件（零上传）"
                : "上传至云端服务器"}
            </span>
          </div>

          {/* Local Zero-Upload Files */}
          {localFiles.length > 0 && (
            <div className="mb-2 space-y-0.5">
              <div className="flex items-center justify-between px-1.5 py-0.5">
                <span className="text-[10px] font-medium text-emerald-700">浏览器本地 ({localFiles.length})</span>
                {onOpenLocalSql && (
                  <button
                    type="button"
                    onClick={onOpenLocalSql}
                    className="text-[10px] font-medium text-blue-600 hover:underline"
                  >
                    SQL 查询
                  </button>
                )}
              </div>
              {localFiles.map((lf) => {
                const isAct = activeFile === lf.filename;
                return (
                  <div
                    key={lf.id}
                    className={`group flex items-center gap-1.5 rounded-lg px-2 py-1.5 transition-colors ${
                      isAct ? "bg-white shadow-sm ring-1 ring-emerald-200" : "hover:bg-white/80"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => {
                        setActiveFile(lf.filename);
                        onSelectLocalFile?.(lf);
                      }}
                      className="flex min-w-0 flex-1 items-center gap-1.5 text-left"
                    >
                      {lf.ext === ".pdf" ? (
                        <FileText size={12.5} className="shrink-0 text-emerald-600" />
                      ) : (
                        <FileSpreadsheet size={12.5} className="shrink-0 text-emerald-600" />
                      )}
                      <span className="truncate text-[11.5px] text-zinc-800">{lf.filename}</span>
                    </button>
                    <span className="shrink-0 rounded bg-emerald-50 px-1 py-0 font-mono text-[9px] font-medium text-emerald-700 group-hover:hidden">
                      本地
                    </span>
                    <button
                      type="button"
                      onClick={() => onRemoveLocalFile?.(lf.id)}
                      className="hidden shrink-0 rounded p-0.5 text-zinc-400 hover:text-rose-600 group-hover:inline-flex"
                      title="移除本地文件"
                    >
                      <Trash2 size={11.5} />
                    </button>
                  </div>
                );
              })}
            </div>
          )}

          {/* Cloud Uploaded Files */}
          {selectedFilenames.length > 0 && (
            <div className="mb-1 flex items-center justify-between px-1.5">
              <span className="text-[10px] text-zinc-400">已挂载云端 ({selectedFilenames.length})</span>
              <button
                type="button"
                onClick={onClearTaskFiles}
                className="text-[10px] text-zinc-400 hover:text-zinc-800"
              >
                清除
              </button>
            </div>
          )}

          <div className="space-y-0.5">
            {files.map((f) => {
              const checked = selectedFilenames.includes(f.filename);
              const isAct = activeFile === f.filename;
              return (
                <div
                  key={f.filename}
                  className={`group flex items-center gap-1.5 rounded-md px-2 py-1.5 transition-colors ${
                    isAct ? "bg-zinc-200/70" : checked ? "bg-white ring-1 ring-zinc-200" : "hover:bg-zinc-200/40"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => onToggleTaskFile(f.filename)}
                    className={`flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded border transition-colors ${
                      checked
                        ? "border-zinc-950 bg-zinc-950 text-white"
                        : "border-zinc-300 bg-white hover:border-zinc-500"
                    }`}
                    title={checked ? "取消挂载" : "挂载到当前分析"}
                  >
                    {checked && <Check size={9} strokeWidth={3} />}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handlePreview(f)}
                    className="flex min-w-0 flex-1 items-center gap-1.5 text-left"
                  >
                    {f.ext === ".pdf" ? (
                      <FileText size={12.5} className="shrink-0 text-zinc-400" />
                    ) : f.ext === ".sqlite" || f.ext === ".db" ? (
                      <Database size={12.5} className="shrink-0 text-zinc-400" />
                    ) : (
                      <FileSpreadsheet size={12.5} className="shrink-0 text-zinc-400" />
                    )}
                    <span className="truncate text-[11.5px] text-zinc-700">{f.filename}</span>
                  </button>
                  <span className="shrink-0 font-mono text-[9.5px] tabular-nums text-zinc-400 group-hover:hidden">
                    {fmtSize(f.size)}
                  </span>
                  <button
                    type="button"
                    onClick={() => void handleDelete(f.filename)}
                    className="hidden shrink-0 rounded p-0.5 text-zinc-400 hover:text-rose-600 group-hover:inline-flex"
                    title="删除"
                  >
                    <Trash2 size={11.5} />
                  </button>
                </div>
              );
            })}
            {files.length === 0 && localFiles.length === 0 && (
              <p className="px-2 py-2 text-[11px] leading-relaxed text-zinc-400">
                默认「零上传」，文件仅在浏览器内解析与查询，不消耗服务器资源。
              </p>
            )}
          </div>
        </div>
      </div>

      {/* Quiet Bottom Nav */}
      <div className="space-y-0.5 border-t border-zinc-200/70 px-2.5 py-2">
        {onOpenHistory && (
          <button
            type="button"
            onClick={onOpenHistory}
            className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-[12px] text-zinc-600 transition-colors hover:bg-white/80 hover:text-zinc-950"
          >
            <History size={13.5} className="text-zinc-400" /> 历史会话
          </button>
        )}
        <Link
          href="/observability"
          className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-[12px] text-zinc-600 transition-colors hover:bg-white/80 hover:text-zinc-950"
        >
          <Activity size={13.5} className="text-zinc-400" /> 可观测控制台
        </Link>
        {onOpenLocalSql && (
          <div>
            <button
              type="button"
              onClick={() => setToolsOpen((v) => !v)}
              className="flex w-full items-center justify-between rounded-lg px-2 py-1.5 text-[12px] text-zinc-500 transition-colors hover:bg-white/80 hover:text-zinc-950"
            >
              <span className="inline-flex items-center gap-2">
                <Wrench size={13} className="text-zinc-400" /> 高级工具
              </span>
              {toolsOpen ? <ChevronDown size={12} className="text-zinc-400" /> : <ChevronRight size={12} className="text-zinc-400" />}
            </button>
            {toolsOpen && (
              <div className="mt-0.5 space-y-0.5 pl-4">
                <button
                  type="button"
                  onClick={onOpenLocalSql}
                  className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-[11.5px] text-zinc-600 transition-colors hover:bg-white/80 hover:text-zinc-950"
                >
                  <Database size={12.5} className="text-emerald-600" /> 本地 SQL 预览
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {/* User Footer */}
      <div className="relative border-t border-zinc-200/70 px-3 py-2.5" ref={menuRef}>
        <button
          type="button"
          onClick={() => setMenuOpen((v) => !v)}
          className="flex w-full items-center gap-2.5 rounded-lg px-1.5 py-1.5 text-left transition-colors hover:bg-white/80"
        >
          <span className="flex h-6.5 w-6.5 shrink-0 items-center justify-center overflow-hidden rounded-full bg-gradient-to-br from-zinc-900 to-blue-950 text-[11px] font-medium text-white shadow-sm">
            {user?.avatar_url ? (
              <span
                aria-hidden="true"
                className="block h-full w-full bg-cover bg-center"
                style={{ backgroundImage: `url(${JSON.stringify(`${getApiBaseUrl()}${user.avatar_url}`)})` }}
              />
            ) : (
              user?.username?.[0]?.toUpperCase() || "?"
            )}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-[12px] font-medium text-zinc-900">
              {user ? user.nickname || user.username : "未登录"}
            </p>
            <p className="truncate text-[10.5px] text-zinc-400">
              {user ? (user.role === "admin" ? "管理员" : "成员") : "点击登录"}
            </p>
          </div>
        </button>

        {menuOpen && (
          <div className="absolute bottom-full left-3 right-3 z-50 mb-1.5 rounded-xl border border-zinc-200 bg-white p-1 shadow-lg">
            {user ? (
              <>
                <button
                  type="button"
                  onClick={() => {
                    setProfileOpen(true);
                    setMenuOpen(false);
                  }}
                  className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-[12px] text-zinc-700 hover:bg-zinc-100"
                >
                  <UserCircle size={14} /> 个人资料
                </button>
                {user.role === "admin" && (
                  <Link
                    href="/admin"
                    className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-[12px] text-zinc-700 hover:bg-zinc-100"
                    onClick={() => setMenuOpen(false)}
                  >
                    <Database size={14} /> 管理后台 · 模型配置
                  </Link>
                )}
                <button
                  type="button"
                  onClick={async () => {
                    try {
                      await omniCleanupData();
                    } catch {
                      // ignore
                    }
                    logout();
                    setMenuOpen(false);
                  }}
                  className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-[12px] text-rose-600 hover:bg-rose-50"
                >
                  <LogOut size={14} /> 退出登录
                </button>
              </>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setLoginOpen(true);
                  setMenuOpen(false);
                }}
                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-[12px] text-zinc-700 hover:bg-zinc-100"
              >
                登录 / 注册
              </button>
            )}
          </div>
        )}
      </div>

      <LoginModal isOpen={loginOpen} onClose={() => setLoginOpen(false)} />
      <ProfileModal isOpen={profileOpen} onClose={() => setProfileOpen(false)} />
    </aside>
  );
}
