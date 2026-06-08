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

  if (files.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center h-full text-[#919bac] gap-2">
        <div className="w-10 h-10 rounded-xl bg-white shadow-sm flex items-center justify-center">
          <FileText size={18} className="text-slate-300" />
        </div>
        <p className="text-xs">暂无生成结果</p>
        <p className="text-[10px]">提交分析任务后，结果将显示在此处</p>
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
              className="flex items-center gap-2.5 px-3 py-2 rounded-lg hover:bg-white/80 transition-colors group cursor-pointer"
              onClick={() => onSelectFile(f)}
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
              <div className="flex gap-1 shrink-0 opacity-0 group-hover:opacity-100 transition-opacity">
                <button
                  onClick={(e) => { e.stopPropagation(); onSelectFile(f); }}
                  className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-400 hover:text-[#7c3aed] transition-colors"
                  title="预览"
                >
                  <Eye size={13} />
                </button>
                <button
                  type="button"
                  disabled={isDownloading}
                  onClick={(e) => { e.stopPropagation(); handleDownload(f.filename); }}
                  className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-400 hover:text-emerald-600 disabled:opacity-60 transition-colors"
                  title="下载"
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
