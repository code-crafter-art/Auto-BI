"use client";

import React, { useState, useCallback, useRef, useEffect } from "react";
import { Upload, FileText, Trash2, Database, FileSpreadsheet, FolderOpen, LogOut, UserCircle, LogIn } from "lucide-react";
import { useAuth } from "@/lib/contexts/AuthContext";
import { omniUploadFile, omniDeleteFile, omniPreviewFile } from "@/lib/api/client";
import LoginModal from "@/components/auth/LoginModal";
import ProfileModal from "@/components/auth/ProfileModal";
import type { OmniFile, PreviewData } from "./types";

interface WorkspacePanelProps {
  files: OmniFile[];
  onFilesChange: () => void;
  onSelectFile: (file: OmniFile, preview: PreviewData) => void;
}

export default function WorkspacePanel({ files, onFilesChange, onSelectFile }: WorkspacePanelProps) {
  const { user, token, logout } = useAuth();
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [loginOpen, setLoginOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  // Close menu on outside click
  useEffect(() => {
    const handleClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };
    if (menuOpen) document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, [menuOpen]);

  const handleUpload = useCallback(async (file: File) => {
    setUploading(true);
    try {
      const lsToken = typeof window !== "undefined" ? localStorage.getItem("autobi_token") : null;
      console.log('[Upload] token from context:', token ? token.slice(0,10)+'...' : 'null', '| from localStorage:', lsToken ? lsToken.slice(0,10)+'...' : 'null');
      await omniUploadFile(file, token || undefined);
      onFilesChange();
    } catch (err: any) {
      const serverMsg = err.response?.data?.detail || err.response?.data?.message;
      const lsToken = typeof window !== "undefined" ? localStorage.getItem("autobi_token") : null;
      const debugInfo = `Token(ctx): ${token ? token.slice(0,8)+'...' : '无'} | Token(LS): ${lsToken ? lsToken.slice(0,8)+'...' : '无'}`;
      console.error('Upload error:', err.response?.status, serverMsg, debugInfo);
      alert(serverMsg || `${err.message}\n\n${debugInfo}` || "上传失败");
    } finally {
      setUploading(false);
    }
  }, [onFilesChange, token]);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const items = e.dataTransfer.files;
    // Upload all dropped files
    Array.from(items).forEach((file) => handleUpload(file));
  }, [handleUpload]);

  const handleDelete = useCallback(async (filename: string) => {
    if (!confirm(`确定要删除 "${filename}" 吗？`)) return;
    try {
      await omniDeleteFile(filename);
      if (selectedFile === filename) setSelectedFile(null);
      onFilesChange();
    } catch (err: any) {
      alert(err.response?.data?.detail || "删除失败");
    }
  }, [onFilesChange, selectedFile]);

  const handlePreview = useCallback(async (f: OmniFile) => {
    setSelectedFile(f.filename);
    try {
      const data = await omniPreviewFile(f.filename);
      onSelectFile(f, data);
    } catch (err: any) {
      alert(err.response?.data?.detail || "预览失败");
    }
  }, [onSelectFile]);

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
  };

  const extColors: Record<string, string> = {
    ".csv": "from-emerald-400/20 to-emerald-500/10 border-emerald-200/40",
    ".xlsx": "from-green-400/20 to-green-500/10 border-green-200/40",
    ".xls": "from-green-400/20 to-green-500/10 border-green-200/40",
    ".sqlite": "from-blue-400/20 to-blue-500/10 border-blue-200/40",
    ".db": "from-blue-400/20 to-blue-500/10 border-blue-200/40",
  };

  const uploadedFiles = files.filter((f) => {
    const ext = f.ext.toLowerCase();
    return [".csv", ".xlsx", ".xls", ".sqlite", ".db"].includes(ext);
  });

  return (
    <div className="flex flex-col h-full bg-[#f1f3f6] border-r border-[#e2e6ed]">
      {/* Header */}
      <div className="px-4 py-3.5 bg-[#eef3fa] border-b border-[#e2e6ed]">
        <div className="flex items-center gap-2.5">
          <span className="w-7 h-7 rounded-lg bg-[#7c3aed] text-white flex items-center justify-center shadow-sm">
            <Database size={14} className="text-white" />
          </span>
          <div>
            <h3 className="text-sm font-semibold text-slate-800">工作区</h3>
            <p className="text-[9px] text-slate-400 tracking-wide">上传数据 · 管理文件</p>
          </div>
        </div>
      </div>

      {/* Upload zone */}
      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        className={`mx-3 mt-3 p-4 border-2 border-dashed rounded-xl text-center transition-all cursor-pointer group
          ${dragOver
            ? "border-[#7c3aed] bg-[#ede9fe]/50 shadow-inner"
            : "border-[#dde1e8] hover:border-[#7c3aed]/30 hover:bg-[#ede9fe]/30"}`}
        onClick={() => document.getElementById("omni-file-input")?.click()}
      >
        <input
          id="omni-file-input"
          type="file"
          accept=".csv,.xlsx,.xls,.sqlite,.db"
          className="hidden"
          onChange={(e) => {
            const files = e.target.files;
            if (files) Array.from(files).forEach((f) => handleUpload(f));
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
          {uploading ? "上传中..." : "拖拽或点击上传文件"}
        </p>
        <p className="text-[10px] text-[#919bac] mt-0.5">CSV · XLSX · SQLite</p>
      </div>

      {/* File list */}
      <div className="flex-1 overflow-y-auto px-3 py-3 space-y-1">
        {uploadedFiles.length === 0 && (
          <div className="flex flex-col items-center text-slate-400 text-center mt-8 gap-2">
            <FolderOpen size={28} className="text-slate-200" />
            <p className="text-xs">暂无数据文件</p>
            <p className="text-[10px]">上传文件以开始分析</p>
          </div>
        )}
        {uploadedFiles.map((f) => {
          const ext = f.ext.toLowerCase();
          const colorClass = extColors[ext] || "from-slate-400/20 to-slate-500/10 border-slate-200/40";
          const isSelected = selectedFile === f.filename;
          return (
          <div
            key={f.filename}
            className={`group flex items-center gap-2 px-3 py-2.5 rounded-xl transition-all cursor-pointer border ${
              isSelected
                ? "bg-white border-[#7c3aed]/20 shadow-sm"
                : `bg-gradient-to-r ${colorClass} border-transparent hover:border-slate-200/60 hover:shadow-sm`
            }`}
            onClick={() => handlePreview(f)}
          >
            <div className={`w-8 h-8 rounded-lg flex items-center justify-center ${
              isSelected ? "bg-[#ede9fe] text-[#7c3aed]" : "bg-white/80 text-slate-500 shadow-sm"
            }`}>
              {extIcons[f.ext] || <FileText size={15} />}
            </div>
            <div className="flex-1 min-w-0">
              <p className={`text-xs font-medium truncate ${isSelected ? "text-[#1e2330] font-semibold" : "text-slate-700"}`}>
                {f.filename}
              </p>
              <p className="text-[10px] text-[#919bac]">{formatSize(f.size)}</p>
            </div>
            <button
              onClick={(e) => { e.stopPropagation(); handleDelete(f.filename); }}
              className="opacity-0 group-hover:opacity-100 p-1.5 hover:bg-red-50 rounded-lg transition-all"
              title="删除"
            >
              <Trash2 size={12} className="text-red-400 hover:text-red-600" />
            </button>
          </div>
          );
        })}
      </div>

      {/* Bottom: Avatar with menu */}
      <div className="border-t border-[#e2e6ed] px-4 py-3 flex items-center justify-between relative" ref={menuRef}>
        <button
          onClick={() => setMenuOpen(!menuOpen)}
          className="w-9 h-9 rounded-full overflow-hidden ring-2 ring-white shadow-sm hover:shadow-md hover:ring-[#7c3aed]/30 transition-all hover:scale-105"
          title={user ? "个人中心" : "登录"}
        >
          {user?.avatar_url ? (
            <img src={user.avatar_url} alt="" className="w-full h-full object-cover" />
          ) : (
            <div className="w-full h-full bg-gradient-to-br from-[#7c3aed] to-[#a855f7] flex items-center justify-center text-white text-sm font-bold">
              {user?.username?.[0]?.toUpperCase() || "?"}
            </div>
          )}
        </button>
        <p className="text-[10px] text-[#919bac]">
          {uploadedFiles.length > 0 ? `${uploadedFiles.length} 个文件` : ""}
        </p>

        {/* Dropdown menu */}
        {menuOpen && (
          <div className="absolute bottom-full left-2 mb-1 w-44 bg-white rounded-xl shadow-lg border border-slate-200 py-1.5 z-50 animate-fade-in-up">
            {user ? (
              <>
                <div className="px-3.5 py-2 border-b border-slate-100">
                  <p className="text-xs font-semibold text-slate-700 truncate">{user.nickname || user.username}</p>
                  <p className="text-[10px] text-[#919bac]">@{user.username}</p>
                </div>
                <button
                  onClick={() => { setProfileOpen(true); setMenuOpen(false); }}
                  className="w-full flex items-center gap-2.5 px-3.5 py-2 text-xs text-slate-600 hover:bg-[#ede9fe]/50 hover:text-[#7c3aed] transition-colors"
                >
                  <UserCircle size={15} />
                  个人中心
                </button>
                <button
                  onClick={async () => { try { await fetch('/api/omni/cleanup', { method: 'POST' }); } catch {} logout(); setMenuOpen(false); }}
                  className="w-full flex items-center gap-2.5 px-3.5 py-2 text-xs text-red-500 hover:bg-red-50 transition-colors"
                >
                  <LogOut size={15} />
                  退出登录
                </button>
              </>
            ) : (
              <button
                onClick={() => { setLoginOpen(true); setMenuOpen(false); }}
                className="w-full flex items-center gap-2.5 px-3.5 py-2.5 text-xs text-slate-600 hover:bg-[#ede9fe]/50 hover:text-[#7c3aed] transition-colors"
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
