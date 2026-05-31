"use client";

import React, { useState, useRef, useEffect, useMemo } from "react";
import { Eye, Download, Table, FileText, FileImage, ExternalLink, MoreVertical, Search } from "lucide-react";

interface PreviewData {
  columns: string[];
  rows: Record<string, any>[];
  shape?: number[];
  dtypes?: Record<string, string>;
  message?: string;
  imageUrl?: string;
  downloadUrl?: string;
}

interface InspectorPanelProps {
  selectedFile: { filename: string } | null;
  preview: PreviewData | null;
  generatedFiles: { filename: string; size: number }[];
  onSelectGenerated?: (filename: string) => void;
}

function isImageFile(filename: string): boolean {
  return /\.(png|jpe?g|gif|svg|webp|bmp)$/i.test(filename);
}

function getFileIcon(filename: string) {
  if (isImageFile(filename)) return <FileImage size={13} className="text-purple-400" />;
  if (/\.csv$/i.test(filename)) return <Table size={13} className="text-emerald-400" />;
  if (/\.md$/i.test(filename)) return <FileText size={13} className="text-blue-400" />;
  return <FileText size={13} className="text-[#919bac]" />;
}

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes}B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)}MB`;
}

function ImageMenu({ imageUrl, filename }: { imageUrl: string; filename: string }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen(!open)}
        className="p-1 rounded hover:bg-slate-200/80 text-slate-500 hover:text-slate-700 transition-colors"
        title="更多操作"
      >
        <MoreVertical size={14} />
      </button>
      {open && (
        <div className="absolute right-0 top-full mt-1 w-36 bg-white rounded-lg shadow-lg border border-slate-200 py-1 z-50">
          <a
            href={imageUrl}
            target="_blank"
            rel="noopener noreferrer"
            download
            onClick={() => setOpen(false)}
            className="flex items-center gap-2 px-3 py-1.5 text-xs text-slate-700 hover:bg-slate-50 transition-colors"
          >
            <Download size={12} />
            下载原图
          </a>
        </div>
      )}
    </div>
  );
}

export default function InspectorPanel({
  selectedFile,
  preview,
  generatedFiles,
  onSelectGenerated,
}: InspectorPanelProps) {
  const [searchQuery, setSearchQuery] = useState("");

  // Filter rows by search query across all columns
  const totalRows = preview?.shape?.[0] ?? preview?.rows?.length ?? 0;
  const filteredRows = useMemo(() => {
    if (!preview?.rows || !preview?.columns) return [] as Record<string, any>[];
    if (!searchQuery.trim()) {
      return preview.rows.map((row, i) => ({ __index__: i + 1, ...row }));
    }
    const q = searchQuery.toLowerCase().trim();
    return preview.rows
      .map((row, i) => ({ __index__: i + 1, ...row }))
      .filter((row) =>
        preview.columns.some((col) => {
          const val = (row as Record<string, any>)[col];
          return val != null && String(val).toLowerCase().includes(q);
        })
      );
  }, [preview, searchQuery]);

  if (!selectedFile || !preview) {
    return (
      <div className="flex flex-col h-full bg-[#f1f3f6] border-l border-[#e2e6ed]">
        <div className="px-4 py-3 border-b border-slate-100 bg-[#eef3fa] border-b border-[#e2e6ed]">
          <h3 className="text-sm font-semibold text-[#1e2330] flex items-center gap-2">
            <Eye size={16} className="text-[#7c3aed]" />
            检查器
          </h3>
        </div>
        <div className="flex-1 flex flex-col items-center justify-center text-[#919bac] p-4 text-center">
          <Eye size={32} className="mb-2 text-slate-200" />
          <p className="text-xs">点击左侧文件进行预览</p>
        </div>

      </div>
    );
  }

  return (
    <div className="flex flex-col h-full bg-[#f1f3f6] border-l border-[#e2e6ed]">
      {/* Header */}
      <div className="px-4 py-3 border-b border-slate-100 bg-[#eef3fa] border-b border-[#e2e6ed]">
        <h3 className="text-sm font-semibold text-[#1e2330] flex items-center gap-2 truncate">
          <FileText size={16} className="text-[#7c3aed] shrink-0" />
          <span className="truncate">{selectedFile.filename}</span>
        </h3>
        {preview.shape && preview.shape[0] > 0 && (
          <p className="text-[10px] text-[#919bac] mt-0.5 ml-6">
            {preview.shape[0]} 行 × {preview.shape[1]} 列
          </p>
        )}
      </div>

      {/* Content */}
      <div className="flex-1 overflow-auto p-3">
        {/* Image preview */}
        {preview.imageUrl && (
          <div className="relative group">
            <img
              src={preview.imageUrl}
              alt={selectedFile.filename}
              className="max-w-full rounded-lg border border-slate-200 shadow-sm"
            />
            <div className="absolute top-2 right-2 opacity-0 group-hover:opacity-100 transition-opacity">
              <ImageMenu imageUrl={preview.imageUrl} filename={selectedFile.filename} />
            </div>
          </div>
        )}

        {/* Download-only files */}
        {preview.downloadUrl && (
          <div className="flex flex-col items-center justify-center h-full text-[#919bac]">
            <FileText size={40} className="mb-3 text-slate-200" />
            <p className="text-xs mb-3">{preview.message || "无法预览此文件类型"}</p>
            <a
              href={preview.downloadUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white text-xs font-medium rounded-lg hover:bg-blue-700 transition-colors"
              download
            >
              <Download size={14} />
              下载文件
            </a>
          </div>
        )}

        {/* Data table with search */}
        {!preview.imageUrl && !preview.downloadUrl && preview.columns.length > 0 && (
          <div className="flex flex-col h-full">
            {/* Search bar + row count */}
            <div className="flex items-center gap-2 mb-2 shrink-0">
              <div className="relative flex-1">
                <Search size={12} className="absolute left-2 top-1/2 -translate-y-1/2 text-[#919bac]" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="搜索数据..."
                  className="w-full pl-7 pr-2 py-1.5 text-[11px] rounded-lg border border-slate-200 bg-white/80 focus:outline-none focus:ring-2 focus:ring-blue-400/40 focus:border-blue-300 transition-all"
                />
              </div>
              <span className="text-[10px] text-[#919bac] whitespace-nowrap shrink-0">
                {filteredRows.length}/{totalRows} 行
              </span>
            </div>

            {/* Scrollable table */}
            <div className="flex-1 overflow-auto border border-[#e2e6ed] rounded-lg shadow-sm">
              <table className="w-full text-xs border-collapse">
                <thead>
                  <tr className="bg-[#eef3fa] sticky top-0 z-10">
                    <th className="px-2 py-1.5 text-left text-[10px] font-semibold text-slate-500 border-b border-slate-200 whitespace-nowrap sticky left-0 bg-[#eef3fa] z-20">
                      #
                    </th>
                    {preview.columns.map((col) => (
                      <th
                        key={col}
                        className="px-2 py-1.5 text-left text-[10px] font-semibold text-slate-500 border-b border-slate-200 whitespace-nowrap"
                        title={`${col}${preview.dtypes?.[col] ? ` (${preview.dtypes[col]})` : ""}`}
                      >
                        {col}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {filteredRows.length === 0 ? (
                    <tr>
                      <td
                        colSpan={preview.columns.length + 1}
                        className="px-2 py-8 text-center text-[11px] text-[#919bac]"
                      >
                        无匹配数据
                      </td>
                    </tr>
                  ) : (
                    filteredRows.map((row, ri) => {
                      const r = row as Record<string, any>;
                      return (
                      <tr key={ri} className={`hover:bg-[#ede9fe]/40 transition-colors ${ri % 2 === 0 ? "bg-white" : "bg-slate-50/50"}`}>
                        <td className="px-2 py-1 text-[#919bac] border-b border-slate-100 text-[10px] sticky left-0 bg-white z-10">
                          {r.__index__}
                        </td>
                        {preview.columns.map((col) => {
                          const val = r[col];
                          const display =
                            val === null || val === undefined
                              ? "NULL"
                              : typeof val === "object"
                              ? JSON.stringify(val)
                              : String(val);
                          return (
                            <td
                              key={col}
                              className={`px-2 py-1 border-b border-slate-100 whitespace-nowrap max-w-[250px] truncate ${
                                val === null || val === undefined
                                  ? "text-red-300 italic text-[10px]"
                                  : "text-slate-700"
                              }`}
                              title={display}
                            >
                              {display}
                            </td>
                          );
                        })}
                      </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>

            {preview.message && (
              <p className="text-[10px] text-[#919bac] mt-1.5 text-center shrink-0">{preview.message}</p>
            )}
          </div>
        )}

        {/* Empty state */}
        {!preview.imageUrl && !preview.downloadUrl && preview.columns.length === 0 && preview.message && (
          <div className="flex flex-col items-center justify-center h-full text-[#919bac] text-center p-4">
            <FileText size={32} className="mb-2 text-slate-200" />
            <p className="text-xs">{preview.message}</p>
          </div>
        )}
      </div>

    </div>
  );
}
