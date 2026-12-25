"use client";

import React, { useState } from "react";
import { Download, FileImage, FileText, Loader2, Table2 } from "lucide-react";
import { omniDownloadGeneratedFile } from "@/lib/api/client";
import type { GenFile } from "./types";

interface GeneratedResultsPanelProps {
  files: GenFile[];
  onSelectFile: (file: GenFile) => void;
}

function fmtSize(bytes: number) {
  if (bytes < 1024) return `${bytes}B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)}MB`;
}

export default function GeneratedResultsPanel({ files, onSelectFile }: GeneratedResultsPanelProps) {
  const [busy, setBusy] = useState<string | null>(null);

  const download = async (filename: string) => {
    setBusy(filename);
    try {
      const blob = await omniDownloadGeneratedFile(filename);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch {
      alert("下载失败，产物可能已过期或被清理");
    } finally {
      setBusy(null);
    }
  };

  if (files.length === 0) {
    return (
      <div className="flex h-full flex-col items-center justify-center bg-[#fafafa] px-4 text-center">
        <p className="text-[12px] font-medium text-zinc-600">暂无生成产物</p>
        <p className="mt-0.5 text-[11px] text-zinc-400">分析产生的图表和 CSV 会归档在这里</p>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col bg-[#fafafa]">
      <div className="flex items-center justify-between border-b border-zinc-200/80 px-4 py-2">
        <span className="text-[10.5px] font-medium uppercase tracking-wider text-zinc-400">
          生成产物
        </span>
        <span className="font-mono text-[10.5px] text-zinc-400">{files.length}</span>
      </div>
      <div className="flex-1 space-y-0.5 overflow-y-auto p-2">
        {files.map((f) => {
          const isImg = /\.(png|jpe?g|gif|svg|webp)$/i.test(f.filename);
          const isTbl = /\.(csv|xlsx?|parquet|json)$/i.test(f.filename);
          return (
            <div
              key={f.filename}
              onClick={() => onSelectFile(f)}
              className="group flex cursor-pointer items-center gap-2 rounded-md px-2.5 py-2 transition-colors hover:bg-white hover:ring-1 hover:ring-zinc-200"
            >
              {isImg ? (
                <FileImage size={13.5} className="shrink-0 text-zinc-500" />
              ) : isTbl ? (
                <Table2 size={13.5} className="shrink-0 text-zinc-500" />
              ) : (
                <FileText size={13.5} className="shrink-0 text-zinc-400" />
              )}
              <div className="min-w-0 flex-1">
                <p className="truncate text-[12px] font-medium text-zinc-800">{f.filename}</p>
                <p className="font-mono text-[10px] tabular-nums text-zinc-400">{fmtSize(f.size)}</p>
              </div>
              <button
                type="button"
                disabled={busy === f.filename}
                onClick={(e) => {
                  e.stopPropagation();
                  void download(f.filename);
                }}
                className="rounded p-1 text-zinc-400 opacity-0 transition-opacity hover:bg-zinc-100 hover:text-zinc-900 group-hover:opacity-100"
                title="下载"
              >
                {busy === f.filename ? <Loader2 size={12.5} className="animate-spin" /> : <Download size={12.5} />}
              </button>
            </div>
          );
        })}
      </div>
    </div>
  );
}
