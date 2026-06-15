"use client";

import React, { useState, useCallback, useRef, useEffect, useId } from "react";
import { AlertCircle, RefreshCw, Upload, FileText, Trash2, Database, FileSpreadsheet, FolderOpen, LogOut, UserCircle, LogIn, ListChecks, Shuffle, CheckCircle2 } from "lucide-react";
import { useAuth } from "@/lib/contexts/AuthContext";
import { omniUploadFile, omniDeleteFile, omniPreviewFile } from "@/lib/api/client";
import LoginModal from "@/components/auth/LoginModal";
import ProfileModal from "@/components/auth/ProfileModal";
import type { OmniFile, PreviewData } from "./types";

interface WorkspacePanelProps {
  files: OmniFile[];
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
}

type ApiError = {
  response?: { status?: number; data?: { detail?: string; message?: string } };
  message?: string;
};

type UploadStatus = "queued" | "uploading" | "success" | "error";

type UploadItem = {
  id: string;
  name: string;
  size: number;
  progress: number;
  status: UploadStatus;
  error?: string;
};

function getFileExt(filename: string) {
  const dotIndex = filename.lastIndexOf(".");
  return dotIndex >= 0 ? filename.slice(dotIndex).toLowerCase() : "";
}

export default function WorkspacePanel({
  files,
  selectedFilenames,
  loadError,
  onRetryLoad,
  onFilesChange,
  onSelectFile,
  onToggleTaskFile,
  onUploadedFilesSelected,
  onClearTaskFiles,
  onSelectAllTaskFiles,
  onInvertTaskFiles,
}: WorkspacePanelProps) {
  const { user, token, logout } = useAuth();
  const [uploading, setUploading] = useState(false);
  const [uploadItems, setUploadItems] = useState<UploadItem[]>([]);
  const [dragOver, setDragOver] = useState(false);
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [loginOpen, setLoginOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const fileInputId = useId();

  // Close menu on outside click or Escape
  useEffect(() => {
    const handleClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenuOpen(false);
    };
    if (menuOpen) {
      document.addEventListener("mousedown", handleClick);
      document.addEventListener("keydown", handleKeyDown);
    }
    return () => {
      document.removeEventListener("mousedown", handleClick);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [menuOpen]);

  const updateUploadItem = useCallback((id: string, patch: Partial<UploadItem>) => {
    setUploadItems((prev) => prev.map((item) => (item.id === id ? { ...item, ...patch } : item)));
  }, []);

  const getUploadErrorMessage = useCallback((err: unknown) => {
    const error = err as ApiError;
    const serverMsg = error.response?.data?.detail || error.response?.data?.message;
    if (error.response?.status === 413) return serverMsg || "文件过大，请压缩或拆分后再上传";
    return serverMsg || error.message || "上传失败";
  }, []);

  const handleUploadBatch = useCallback(async (incomingFiles: File[]) => {
    const uploadFiles = incomingFiles.filter(Boolean);
    if (uploadFiles.length === 0) return;
    if (uploading) {
      alert("当前已有文件正在上传，请等待完成后再继续上传。");
      return;
    }

    const batchId = `${Date.now()}`;
    const nextItems: UploadItem[] = uploadFiles.map((file, index) => ({
      id: `${batchId}-${index}`,
      name: file.name,
      size: file.size,
      progress: 0,
      status: "queued",
    }));

    setUploading(true);
    setUploadItems(nextItems);

    const uploadedFiles: OmniFile[] = [];
    const uploadErrors: string[] = [];
    for (let index = 0; index < uploadFiles.length; index += 1) {
      const file = uploadFiles[index];
      const item = nextItems[index];
      updateUploadItem(item.id, { status: "uploading", progress: 0, error: undefined });
      try {
        const result = await omniUploadFile(file, token || undefined, (percent) => {
          updateUploadItem(item.id, { progress: percent });
        });
        if (result?.filename) {
          uploadedFiles.push({
            filename: result.filename,
            size: Number(result.size || file.size),
            ext: getFileExt(result.filename),
          });
        }
        updateUploadItem(item.id, { status: "success", progress: 100 });
      } catch (err: unknown) {
        const message = getUploadErrorMessage(err);
        uploadErrors.push(`${file.name}: ${message}`);
        console.error("Upload error:", message, err);
        updateUploadItem(item.id, { status: "error", error: message });
      }
    }

    if (uploadedFiles.length > 0) onUploadedFilesSelected(uploadedFiles);
    onFilesChange();
    setUploading(false);
    setUploadItems([]);
    if (uploadErrors.length > 0) alert(uploadErrors.join("\n"));
  }, [getUploadErrorMessage, onFilesChange, onUploadedFilesSelected, token, updateUploadItem, uploading]);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    void handleUploadBatch(Array.from(e.dataTransfer.files));
  }, [handleUploadBatch]);

  const openFilePicker = useCallback(() => {
    if (uploading) return;
    fileInputRef.current?.click();
  }, [uploading]);

  const handleUploadZoneKeyDown = useCallback((e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    e.preventDefault();
    openFilePicker();
  }, [openFilePicker]);

  const handleDelete = useCallback(async (filename: string) => {
    if (!confirm(`确定要删除 "${filename}" 吗？`)) return;
    try {
      await omniDeleteFile(filename);
      if (selectedFile === filename) setSelectedFile(null);
      if (selectedFilenames.includes(filename)) onToggleTaskFile(filename);
      onFilesChange();
    } catch (err: unknown) {
      const error = err as ApiError;
      alert(error.response?.data?.detail || "删除失败");
    }
  }, [onFilesChange, onToggleTaskFile, selectedFile, selectedFilenames]);

  const handlePreview = useCallback(async (f: OmniFile) => {
    setSelectedFile(f.filename);
    try {
      const data = await omniPreviewFile(f.filename);
      onSelectFile(f, data);
    } catch (err: unknown) {
      const error = err as ApiError;
      alert(error.response?.data?.detail || "预览失败");
    }
  }, [onSelectFile]);

  const handleFileRowKeyDown = useCallback((e: React.KeyboardEvent<HTMLDivElement>, file: OmniFile) => {
    if (e.currentTarget !== e.target) return;
    if (e.key !== "Enter" && e.key !== " ") return;
    e.preventDefault();
    void handlePreview(file);
  }, [handlePreview]);

  const formatSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes}B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)}MB`;
  };

  const extIcons: Record<string, React.ReactNode> = {
    ".csv": <FileSpreadsheet size={16} className="text-emerald-500" />,
    ".xlsx": <FileSpreadsheet size={16} className="text-green-600" />,
    ".xls": <FileSpreadsheet size={16} className="text-green-600" />,
    ".sqlite": <Database size={16} className="text-blue-500" />,
    ".db": <Database size={16} className="text-blue-500" />,
    ".json": <FileText size={16} className="text-amber-500" />,
    ".pdf": <FileText size={16} className="text-red-500" />,
  };

  const uploadedFiles = files.filter((f) => {
    const ext = f.ext.toLowerCase();
    return [".csv", ".xlsx", ".xls", ".sqlite", ".db", ".json", ".pdf"].includes(ext);
  });
  const activeUpload = uploadItems.find((item) => item.status === "uploading") || uploadItems.find((item) => item.status === "queued");

  return (
    <div className="flex flex-col h-full bg-[#f1f3f6] border-r border-[#e2e6ed]">
      {/* Header */}
      <div className="px-4 py-3.5 bg-[#eef3fa] border-b border-[#e2e6ed]">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="w-7 h-7 rounded-lg bg-[#7c3aed] text-white flex items-center justify-center shadow-sm">
              <Database size={14} className="text-white" />
            </span>
            <div className="min-w-0">
              <h3 className="text-sm font-semibold text-slate-800">数据工作区</h3>
              <p className="text-[10px] text-[#5b6478] truncate">上传、预览并选择本次分析文件</p>
            </div>
          </div>
          <span className="shrink-0 rounded-full bg-white px-2 py-0.5 text-[10px] font-medium text-[#5b6478] border border-[#e2e6ed]">
            {uploadedFiles.length} 个文件
          </span>
        </div>
      </div>

      {loadError && (
        <div className="mx-3 mt-3 rounded-xl border border-red-200 bg-red-50 px-3 py-2.5 text-red-800" role="status" aria-live="polite">
          <div className="flex items-start gap-2">
            <AlertCircle size={15} className="mt-0.5 shrink-0 text-red-600" />
            <div className="min-w-0 flex-1">
              <p className="text-[11px] font-semibold">工作区加载失败</p>
              <p className="mt-0.5 text-[10px] leading-relaxed text-red-700">{loadError}</p>
            </div>
            {onRetryLoad && (
              <button
                type="button"
                onClick={onRetryLoad}
                className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-white px-2 py-1 text-[10px] font-semibold text-red-700 shadow-sm ring-1 ring-red-200 transition-colors hover:bg-red-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500/30"
              >
                <RefreshCw size={11} />
                重试
              </button>
            )}
          </div>
        </div>
      )}

      {/* Upload zone */}
      <div
        role="button"
        tabIndex={uploading ? -1 : 0}
        aria-label={uploading ? "文件正在上传" : "上传数据文件"}
        aria-disabled={uploading}
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        onKeyDown={handleUploadZoneKeyDown}
        className={`mx-3 mt-3 p-4 border-2 border-dashed rounded-xl text-center transition-all group focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7c3aed] focus-visible:ring-offset-2 focus-visible:ring-offset-[#f1f3f6]
          ${uploading
            ? "cursor-wait border-[#dde1e8] bg-white/55"
            : dragOver
            ? "cursor-pointer border-[#7c3aed] bg-[#ede9fe]/50 shadow-inner"
            : "cursor-pointer border-[#dde1e8] hover:border-[#7c3aed]/30 hover:bg-[#ede9fe]/30"}`}
        onClick={openFilePicker}
      >
        <input
          ref={fileInputRef}
          id={fileInputId}
          type="file"
          accept=".csv,.xlsx,.xls,.sqlite,.db,.json,.pdf"
          className="hidden"
          onChange={(e) => {
            const selected = e.currentTarget.files;
            if (selected) void handleUploadBatch(Array.from(selected));
            e.currentTarget.value = "";
          }}
          multiple
        />
        <div className={`w-10 h-10 rounded-xl flex items-center justify-center mx-auto mb-2 transition-all ${
          dragOver
            ? "bg-[#ede9fe] text-[#7c3aed] scale-110"
            : "bg-white text-slate-400 group-hover:bg-[#ede9fe] group-hover:text-[#7c3aed]"
        }`}>
          {uploading ? (
            <svg className="animate-spin w-5 h-5" viewBox="0 0 24 24" fill="none">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
            </svg>
          ) : (
            <Upload size={20} />
          )}
        </div>
        <p className="text-xs text-slate-500 font-medium">
          {uploading && activeUpload ? `上传中 ${activeUpload.progress}%` : "拖拽或点击上传文件"}
        </p>
        <p className="text-[10px] text-[#919bac] mt-0.5 truncate">
          {uploading && activeUpload ? activeUpload.name : "CSV · XLSX · SQLite · JSON · PDF"}
        </p>
        {uploading && activeUpload && (
          <div className="mt-2 h-1.5 rounded-full bg-white/80 overflow-hidden">
            <div className="h-full rounded-full bg-[#7c3aed] transition-all" style={{ width: `${activeUpload.progress}%` }} />
          </div>
        )}
      </div>

      {/* Task context summary */}
      {uploadedFiles.length > 0 && (
        <div className="mx-3 mt-2 rounded-xl bg-white border border-[#e2e6ed] shadow-sm overflow-hidden">
          <div className="px-3 py-2.5 flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="text-[11px] font-semibold text-[#1e2330]">本次分析范围</p>
              <p className="text-[10px] text-[#5b6478] truncate">勾选文件后，中间 Agent 会按这些数据分析</p>
            </div>
            <span className="shrink-0 rounded-full bg-[#ede9fe] px-2 py-0.5 text-[10px] font-semibold text-[#6d28d9]">
              {selectedFilenames.length}/{uploadedFiles.length}
            </span>
          </div>
          <div className="grid grid-cols-3 border-t border-[#eef0f4] text-[10px]">
            <button
              type="button"
              onClick={onSelectAllTaskFiles}
              className="inline-flex items-center justify-center gap-1 py-1.5 text-[#7c3aed] hover:bg-[#ede9fe] transition-colors"
              title="选择全部文件作为本次任务上下文"
            >
              <ListChecks size={11} />
              全选
            </button>
            <button
              type="button"
              onClick={onInvertTaskFiles}
              className="inline-flex items-center justify-center gap-1 border-x border-[#eef0f4] py-1.5 text-[#5b6478] hover:bg-slate-50 transition-colors"
              title="反选任务上下文文件"
            >
              <Shuffle size={10} />
              反选
            </button>
            <button
              type="button"
              onClick={onClearTaskFiles}
              disabled={selectedFilenames.length === 0}
              className="py-1.5 text-red-600 hover:bg-red-50 transition-colors disabled:cursor-not-allowed disabled:text-[#919bac] disabled:hover:bg-transparent"
            >
              清空
            </button>
          </div>
        </div>
      )}

      {/* File list */}
      <div className="flex-1 overflow-y-auto px-3 py-3">
        <div className="mb-2 flex items-center justify-between px-1">
          <div>
            <p className="text-[11px] font-semibold text-[#1e2330]">数据文件</p>
            <p className="text-[10px] text-[#5b6478]">点击预览，勾选后参与分析</p>
          </div>
          {selectedFilenames.length > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full bg-white px-2 py-0.5 text-[10px] font-medium text-[#6d28d9] border border-[#e2e6ed]">
              <CheckCircle2 size={10} />
              已选 {selectedFilenames.length}
            </span>
          )}
        </div>

        {uploadedFiles.length === 0 && (
          <div className="flex flex-col items-center text-center mt-8 gap-2 rounded-2xl border border-dashed border-[#dde1e8] bg-white/55 px-4 py-8">
            <FolderOpen size={28} className="text-[#919bac]" />
            <p className="text-xs font-semibold text-[#1e2330]">暂无数据文件</p>
            <p className="text-[10px] leading-relaxed text-[#5b6478]">上传 CSV、Excel、SQLite 或 JSON 后，文件会显示在这里。</p>
          </div>
        )}

        <div className="space-y-1.5">
          {uploadedFiles.map((f) => {
            const ext = f.ext.toLowerCase();
            const isSelected = selectedFile === f.filename;
            const isTaskSelected = selectedFilenames.includes(f.filename);
            return (
            <div
              key={f.filename}
              role="button"
              tabIndex={0}
              aria-label={`预览 ${f.filename}`}
              className={`group flex items-center gap-2 rounded-xl border px-2.5 py-2.5 transition-all cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7c3aed] focus-visible:ring-offset-2 focus-visible:ring-offset-[#f1f3f6] ${
                isSelected
                  ? "bg-white border-[#7c3aed]/40 shadow-sm ring-1 ring-[#7c3aed]/10"
                  : isTaskSelected
                  ? "bg-[#f7f4ff] border-[#d8cafe] hover:border-[#bba7f7]"
                  : "bg-white/70 border-transparent hover:bg-white hover:border-[#d8dde7] hover:shadow-sm"
              }`}
              onClick={() => handlePreview(f)}
              onKeyDown={(e) => handleFileRowKeyDown(e, f)}
            >
              <input
                type="checkbox"
                checked={isTaskSelected}
                onClick={(e) => e.stopPropagation()}
                onChange={() => onToggleTaskFile(f.filename)}
                className="h-4 w-4 rounded border-slate-300 text-[#7c3aed] focus:ring-[#7c3aed]"
                title={isTaskSelected ? "从本次任务上下文移除" : "加入本次任务上下文"}
                aria-label={`${isTaskSelected ? "从本次任务移除" : "加入本次任务"} ${f.filename}`}
              />
              <div className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${
                isSelected || isTaskSelected ? "bg-[#ede9fe] text-[#7c3aed]" : "bg-[#f8fafc] text-[#5b6478]"
              }`}>
                {extIcons[f.ext] || <FileText size={15} />}
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-1.5 min-w-0">
                  <p className={`text-xs truncate ${isSelected ? "font-semibold text-[#1e2330]" : "font-medium text-slate-700"}`}>
                    {f.filename}
                  </p>
                  {isTaskSelected && (
                    <span className="shrink-0 rounded-full bg-[#ede9fe] px-1.5 py-0.5 text-[9px] font-medium text-[#6d28d9]">
                      分析中
                    </span>
                  )}
                </div>
                <p className="text-[10px] text-[#5b6478]">{ext || "file"} · {formatSize(f.size)}</p>
              </div>
              <button
                type="button"
                onClick={(e) => { e.stopPropagation(); handleDelete(f.filename); }}
                className="shrink-0 rounded-lg p-1.5 text-red-600 transition-colors hover:bg-red-50 hover:text-red-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500/30 focus-visible:ring-offset-1"
                title="删除文件"
                aria-label={`删除 ${f.filename}`}
              >
                <Trash2 size={12} />
              </button>
            </div>
            );
          })}
        </div>
      </div>

      {/* Bottom: Avatar with menu */}
      <div className="border-t border-[#e2e6ed] px-4 py-3 flex items-center justify-between relative" ref={menuRef}>
        <button
          type="button"
          onClick={() => setMenuOpen(!menuOpen)}
          className="w-9 h-9 rounded-full overflow-hidden ring-2 ring-white shadow-sm transition-all hover:shadow-md hover:ring-[#7c3aed]/30 hover:scale-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7c3aed] focus-visible:ring-offset-2 focus-visible:ring-offset-[#f1f3f6]"
          title={user ? "个人中心" : "登录"}
          aria-label={user ? "打开个人菜单" : "打开登录菜单"}
          aria-haspopup="menu"
          aria-expanded={menuOpen}
        >
          {user?.avatar_url ? (
            <span
              aria-hidden="true"
              className="block h-full w-full bg-cover bg-center"
              style={{ backgroundImage: `url("${user.avatar_url}")` }}
            />
          ) : (
            <div className="w-full h-full bg-[#7c3aed] flex items-center justify-center text-white text-sm font-bold">
              {user?.username?.[0]?.toUpperCase() || "?"}
            </div>
          )}
        </button>
        <p className="text-[10px] text-[#919bac]">
          {uploadedFiles.length > 0 ? `${uploadedFiles.length} 个文件` : ""}
        </p>

        {/* Dropdown menu */}
        {menuOpen && (
          <div role="menu" className="absolute bottom-full left-2 mb-1 w-44 bg-white rounded-xl shadow-lg border border-slate-200 py-1.5 z-50 animate-fade-in-up">
            {user ? (
              <>
                <div className="px-3.5 py-2 border-b border-slate-100">
                  <p className="text-xs font-semibold text-slate-700 truncate">{user.nickname || user.username}</p>
                  <p className="text-[10px] text-[#919bac]">@{user.username}</p>
                </div>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => { setProfileOpen(true); setMenuOpen(false); }}
                  className="w-full flex items-center gap-2.5 px-3.5 py-2 text-xs text-slate-600 hover:bg-[#ede9fe]/50 hover:text-[#7c3aed] transition-colors focus-visible:outline-none focus-visible:bg-[#ede9fe]/50 focus-visible:text-[#7c3aed]"
                >
                  <UserCircle size={15} />
                  个人中心
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={async () => { try { await fetch('/api/omni/cleanup', { method: 'POST', headers: token ? { Authorization: `Bearer ${token}` } : {} }); } catch {} logout(); setMenuOpen(false); }}
                  className="w-full flex items-center gap-2.5 px-3.5 py-2 text-xs text-red-600 hover:bg-red-50 transition-colors focus-visible:outline-none focus-visible:bg-red-50"
                >
                  <LogOut size={15} />
                  退出登录
                </button>
              </>
            ) : (
              <button
                type="button"
                role="menuitem"
                onClick={() => { setLoginOpen(true); setMenuOpen(false); }}
                className="w-full flex items-center gap-2.5 px-3.5 py-2.5 text-xs text-slate-600 hover:bg-[#ede9fe]/50 hover:text-[#7c3aed] transition-colors focus-visible:outline-none focus-visible:bg-[#ede9fe]/50 focus-visible:text-[#7c3aed]"
              >
                <LogIn size={15} />
                登录 / 注册
              </button>
            )}
          </div>
        )}
      </div>

      <LoginModal isOpen={loginOpen} onClose={() => setLoginOpen(false)} />
      <ProfileModal isOpen={profileOpen} onClose={() => setProfileOpen(false)} />
    </div>
  );
}
