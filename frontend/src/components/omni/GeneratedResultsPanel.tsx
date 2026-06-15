"use client";

import React, { useState } from "react";
import { Download, Eye, FileImage, Table, FileText, Loader2 } from "lucide-react";
import { omniDownloadGeneratedFile } from "@/lib/api/client";
import type { GenFile } from "./types";

interface GeneratedResultsPanelProps {
  files: GenFile[];
  onSelectFile: (file: GenFile) => void;
}

function isImageFile(filename: string): boolean {
  return /\.(png|jpe?g|gif|svg|webp|bmp)$/i.test(filename);
}

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes}B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)}MB`;
}

async function downloadFile(filename: string) {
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

export default function GeneratedResultsPanel({ files, onSelectFile }: GeneratedResultsPanelProps) {
  const [downloading, setDownloading] = useState<string | null>(null);

  const handleDownload = async (filename: string) => {
    setDownloading(filename);
    try {
      await downloadFile(filename);
    } catch (error) {
      console.error("Download failed:", error);
      alert("下载失败，请稍后重试");
    } finally {
      setDownloading(null);
    }
  };

  const handleFileRowKeyDown = (e: React.KeyboardEvent<HTMLDivElement>, file: GenFile) => {
    if (e.currentTarget !== e.target) return;
    if (e.key !== "Enter" && e.key !== " ") return;
    e.preventDefault();
    onSelectFile(file);
  };

  if (files.length === 0) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-2 px-4 text-center">
        <div className="w-11 h-11 rounded-2xl bg-white shadow-sm border border-[#e2e6ed] flex items-center justify-center">
          <FileText size={18} className="text-[#7c3aed]" />
        </div>
        <p className="text-xs font-semibold text-[#1e2330]">生成结果会保存在这里</p>
        <p className="max-w-[220px] text-[10px] leading-relaxed text-[#5b6478]">
          分析完成后，图表、表格和报告文件会出现在这里，可预览或下载。
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center justify-between border-b border-[#e2e6ed] px-3 py-2 bg-[#eef3fa]">
        <span className="text-xs font-semibold text-slate-700">生成结果</span>
        <span className="rounded-full bg-white px-2 py-0.5 text-[10px] text-[#919bac]">{files.length} 个文件</span>
      </div>
      <div className="flex-1 overflow-y-auto p-2 space-y-0.5">
        {files.map((f) => {
          const isImg = isImageFile(f.filename);
          const isDownloading = downloading === f.filename;
          return (
            <div
              key={f.filename}
              role="button"
              tabIndex={0}
              aria-label={`预览生成结果 ${f.filename}`}
              className="group flex cursor-pointer items-center gap-2.5 rounded-lg px-3 py-2 transition-colors hover:bg-white/80 focus-visible:bg-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7c3aed] focus-visible:ring-offset-2 focus-visible:ring-offset-[#f1f3f6]"
              onClick={() => onSelectFile(f)}
              onKeyDown={(e) => handleFileRowKeyDown(e, f)}
            >
              <div className="w-8 h-8 rounded-lg bg-white shadow-sm flex items-center justify-center shrink-0">
                {isImg ? (
                  <FileImage size={15} className="text-purple-400" />
                ) : /\.(csv|xlsx?|json)$/i.test(f.filename) ? (
                  <Table size={15} className="text-emerald-500" />
                ) : (
                  <FileText size={15} className="text-blue-400" />
                )}
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-xs text-slate-600 truncate">{f.filename}</p>
                <p className="text-[10px] text-[#919bac]">{formatSize(f.size)}</p>
              </div>
              <div className="flex shrink-0 gap-1 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100">
                <button
                  type="button"
                  onClick={(e) => { e.stopPropagation(); onSelectFile(f); }}
                  className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-[#7c3aed] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7c3aed] focus-visible:ring-offset-1"
                  title="预览"
                  aria-label={`预览 ${f.filename}`}
                >
                  <Eye size={13} />
                </button>
                <button
                  type="button"
                  disabled={isDownloading}
                  onClick={(e) => { e.stopPropagation(); handleDownload(f.filename); }}
                  className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-emerald-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 focus-visible:ring-offset-1 disabled:opacity-60"
                  title="下载"
                  aria-label={`下载 ${f.filename}`}
                  aria-busy={isDownloading}
                >
                  {isDownloading ? <Loader2 size={13} className="animate-spin" /> : <Download size={13} />}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
