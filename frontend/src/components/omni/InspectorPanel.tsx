"use client";

import Image from "next/image";
import React, { useState, useRef, useEffect, useMemo } from "react";
import { Eye, Download, Table, FileText, FileImage, MoreVertical, Search, ArrowUpDown, Loader2, BarChart3 } from "lucide-react";
import { omniDownloadGeneratedFile, omniDownloadUploadedFile } from "@/lib/api/client";
import type { GenFile, PreviewData } from "./types";

interface InspectorPanelProps {
  selectedFile: { filename: string } | null;
  preview: PreviewData | null;
  generatedFiles: GenFile[];
  onSelectGenerated?: (filename: string) => void;
}

type TableRow = Record<string, unknown> & { __index__: number };

function isImageFile(filename: string): boolean {
  return /\.(png|jpe?g|gif|svg|webp|bmp)$/i.test(filename);
}

function getFileIcon(filename: string) {
  if (isImageFile(filename)) return <FileImage size={13} className="text-purple-400" />;
  if (/\.(csv|xlsx?|json)$/i.test(filename)) return <Table size={13} className="text-emerald-400" />;
  if (/\.pdf$/i.test(filename)) return <FileText size={13} className="text-red-400" />;
  if (/\.md$/i.test(filename)) return <FileText size={13} className="text-blue-400" />;
  return <FileText size={13} className="text-[#919bac]" />;
}

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes}B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)}MB`;
}

async function downloadBlob(filename: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

async function downloadGenerated(filename: string) {
  await downloadBlob(filename, await omniDownloadGeneratedFile(filename));
}

async function downloadUploaded(filename: string) {
  await downloadBlob(filename, await omniDownloadUploadedFile(filename));
}

function ImageMenu({ filename, onDownload }: { filename: string; onDownload: () => void }) {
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
          <button
            type="button"
            onClick={() => { setOpen(false); onDownload(); }}
            className="w-full flex items-center gap-2 px-3 py-1.5 text-xs text-slate-700 hover:bg-slate-50 transition-colors"
            title={filename}
          >
            <Download size={12} />
            下载原图
          </button>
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
  const [sortConfig, setSortConfig] = useState<{ column: string; direction: "asc" | "desc" } | null>(null);
  const [imageObjectUrl, setImageObjectUrl] = useState<string | null>(null);
  const [imageLoading, setImageLoading] = useState(false);
  const [pdfObjectUrl, setPdfObjectUrl] = useState<string | null>(null);
  const [pdfLoading, setPdfLoading] = useState(false);
  const [downloading, setDownloading] = useState(false);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    if (!selectedFile?.filename || !preview?.imageUrl) return;

    const resetTimer = window.setTimeout(() => {
      setImageObjectUrl(null);
      setImageLoading(true);
    }, 0);
    omniDownloadGeneratedFile(selectedFile.filename)
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setImageObjectUrl(objectUrl);
      })
      .catch(() => {
        if (active) setImageObjectUrl(preview.imageUrl || null);
      })
      .finally(() => {
        if (active) setImageLoading(false);
      });

    return () => {
      active = false;
      window.clearTimeout(resetTimer);
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [selectedFile?.filename, preview?.imageUrl]);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    if (!selectedFile?.filename || preview?.kind !== "pdf") return;

    const resetTimer = window.setTimeout(() => {
      setPdfObjectUrl(null);
      setPdfLoading(true);
    }, 0);
    omniDownloadUploadedFile(selectedFile.filename)
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(new Blob([blob], { type: "application/pdf" }));
        setPdfObjectUrl(objectUrl);
      })
      .catch(() => {
        if (active) setPdfObjectUrl(null);
      })
      .finally(() => {
        if (active) setPdfLoading(false);
      });

    return () => {
      active = false;
      window.clearTimeout(resetTimer);
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [selectedFile?.filename, preview?.kind]);

  const handleDownload = async (filename: string, source: "generated" | "uploaded" = "generated") => {
    setDownloading(true);
    try {
      if (source === "uploaded") {
        await downloadUploaded(filename);
      } else {
        await downloadGenerated(filename);
      }
    } catch (error) {
      console.error("Download failed:", error);
      alert("下载失败，请稍后重试");
    } finally {
      setDownloading(false);
    }
  };

  // Filter rows by search query across all columns
  const totalRows = preview?.shape?.[0] ?? preview?.rows?.length ?? 0;
  const filteredRows = useMemo(() => {
    if (!preview?.rows || !preview?.columns) return [] as TableRow[];
    const withIndex: TableRow[] = preview.rows.map((row, i) => ({ __index__: i + 1, ...row }));
    if (!searchQuery.trim()) return withIndex;
    const q = searchQuery.toLowerCase().trim();
    return withIndex.filter((row) =>
      preview.columns.some((col) => {
        const val = row[col];
        return val != null && String(val).toLowerCase().includes(q);
      })
    );
  }, [preview, searchQuery]);

  const sortedRows = useMemo(() => {
    if (!sortConfig) return filteredRows;
    const sorted = [...filteredRows];
    sorted.sort((a, b) => {
      const av = a[sortConfig.column];
      const bv = b[sortConfig.column];
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      const an = Number(av);
      const bn = Number(bv);
      const result = !Number.isNaN(an) && !Number.isNaN(bn)
        ? an - bn
        : String(av).localeCompare(String(bv), "zh-Hans-CN", { numeric: true });
      return sortConfig.direction === "asc" ? result : -result;
    });
    return sorted;
  }, [filteredRows, sortConfig]);

  const missingCells = useMemo(() => {
    if (!preview?.rows || !preview?.columns) return 0;
    return preview.rows.reduce((count, row) => (
      count + preview.columns.reduce((inner, col) => (row[col] == null || row[col] === "" ? inner + 1 : inner), 0)
    ), 0);
  }, [preview]);

  const toggleSort = (column: string) => {
    setSortConfig((prev) => {
      if (!prev || prev.column !== column) return { column, direction: "asc" };
      if (prev.direction === "asc") return { column, direction: "desc" };
      return null;
    });
  };

  if (!selectedFile || !preview) {
    return (
      <div className="flex flex-col h-full bg-[#f1f3f6] border-l border-[#e2e6ed]">
        <div className="px-4 py-3 bg-[#eef3fa] border-b border-[#e2e6ed]">
          <h3 className="text-sm font-semibold text-[#1e2330] flex items-center gap-2">
            <Eye size={16} className="text-[#7c3aed]" />
            检查器
          </h3>
        </div>
        <div className="flex-1 flex flex-col items-center justify-center p-4 text-center">
          <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-white text-[#7c3aed] shadow-sm border border-[#e2e6ed]">
            <Eye size={22} />
          </div>
          <p className="text-sm font-semibold text-[#1e2330]">预览数据结构</p>
          <p className="mt-1 max-w-[220px] text-[11px] leading-relaxed text-[#5b6478]">
            点击左侧数据文件，查看字段、样本行、缺失值和生成结果。
          </p>
          {generatedFiles.length > 0 && (
            <div className="mt-4 w-full max-w-xs rounded-2xl bg-white border border-[#e2e6ed] p-2 text-left shadow-sm">
              <p className="px-2 pb-1 text-[10px] font-semibold text-[#1e2330]">最近生成结果</p>
              {generatedFiles.slice(0, 4).map((file) => (
                <button
                  key={file.filename}
                  type="button"
                  onClick={() => onSelectGenerated?.(file.filename)}
                  className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-[11px] text-slate-600 hover:bg-[#ede9fe]/60 hover:text-[#7c3aed] transition-colors"
                >
                  {getFileIcon(file.filename)}
                  <span className="flex-1 truncate">{file.filename}</span>
                  <span className="text-[9px] text-[#919bac]">{formatSize(file.size)}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full bg-[#f1f3f6] border-l border-[#e2e6ed]">
      {/* Header */}
      <div className="px-4 py-3 bg-[#eef3fa] border-b border-[#e2e6ed]">
        <h3 className="text-sm font-semibold text-[#1e2330] flex items-center gap-2 truncate">
          {getFileIcon(selectedFile.filename)}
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
          <div className="relative group min-h-[160px] flex items-center justify-center">
            {imageLoading && (
              <div className="absolute inset-0 flex items-center justify-center text-[#919bac]">
                <Loader2 size={18} className="animate-spin" />
              </div>
            )}
            {imageObjectUrl && (
              <Image
                src={imageObjectUrl}
                alt={selectedFile.filename}
                width={960}
                height={540}
                unoptimized
                className="h-auto max-w-full rounded-lg border border-slate-200 shadow-sm"
                style={{ objectFit: "contain" }}
              />
            )}
            <div className="absolute top-2 right-2 opacity-0 group-hover:opacity-100 transition-opacity">
              <ImageMenu filename={selectedFile.filename} onDownload={() => handleDownload(selectedFile.filename)} />
            </div>
          </div>
        )}

        {/* PDF browser preview */}
        {preview.kind === "pdf" && (
          <div className="flex h-full flex-col gap-2">
            <div className="flex items-center justify-between gap-2 rounded-lg border border-[#e2e6ed] bg-white px-3 py-2 text-[11px] text-[#5b6478] shadow-sm">
              <span className="truncate">{preview.message || "PDF 预览"}</span>
              <button
                type="button"
                onClick={() => handleDownload(selectedFile.filename, "uploaded")}
                disabled={downloading}
                className="inline-flex shrink-0 items-center gap-1 rounded-md bg-[#7c3aed] px-2 py-1 text-[10px] font-semibold text-white hover:bg-[#6d28d9] disabled:opacity-60 transition-colors"
              >
                {downloading ? <Loader2 size={12} className="animate-spin" /> : <Download size={12} />}
                下载
              </button>
            </div>

            <div className="flex-1 overflow-hidden rounded-lg border border-[#e2e6ed] bg-white shadow-sm min-h-[360px]">
              {pdfLoading && (
                <div className="flex h-full items-center justify-center text-[#919bac]">
                  <Loader2 size={18} className="animate-spin" />
                </div>
              )}
              {!pdfLoading && pdfObjectUrl && (
                <iframe
                  src={pdfObjectUrl}
                  title={selectedFile.filename}
                  className="h-full min-h-[360px] w-full border-0"
                />
              )}
              {!pdfLoading && !pdfObjectUrl && (
                <div className="flex h-full flex-col items-center justify-center p-4 text-center text-[#919bac]">
                  <FileText size={32} className="mb-2 text-slate-200" />
                  <p className="text-xs">浏览器无法内嵌预览该 PDF</p>
                  <button
                    type="button"
                    onClick={() => handleDownload(selectedFile.filename, "uploaded")}
                    disabled={downloading}
                    className="mt-3 inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-60 transition-colors"
                  >
                    {downloading ? <Loader2 size={14} className="animate-spin" /> : <Download size={14} />}
                    下载 PDF
                  </button>
                </div>
              )}
            </div>
          </div>
        )}

        {/* Download-only files */}
        {preview.kind !== "pdf" && preview.downloadUrl && (
          <div className="flex flex-col items-center justify-center h-full text-[#919bac]">
            <FileText size={40} className="mb-3 text-slate-200" />
            <p className="text-xs mb-3">{preview.message || "无法预览此文件类型"}</p>
            <button
              type="button"
              onClick={() => handleDownload(selectedFile.filename)}
              disabled={downloading}
              className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white text-xs font-medium rounded-lg hover:bg-blue-700 disabled:opacity-60 transition-colors"
            >
              {downloading ? <Loader2 size={14} className="animate-spin" /> : <Download size={14} />}
              下载文件
            </button>
          </div>
        )}

        {/* Data table with search and sorting */}
        {preview.kind !== "pdf" && !preview.imageUrl && !preview.downloadUrl && preview.columns.length > 0 && (
          <div className="flex flex-col h-full">
            <div className="mb-2 grid grid-cols-3 gap-1.5 shrink-0">
              <div className="rounded-lg bg-white border border-[#e2e6ed] px-2 py-1.5">
                <p className="text-[9px] text-[#919bac]">行数</p>
                <p className="text-xs font-semibold text-slate-700">{totalRows}</p>
              </div>
              <div className="rounded-lg bg-white border border-[#e2e6ed] px-2 py-1.5">
                <p className="text-[9px] text-[#919bac]">列数</p>
                <p className="text-xs font-semibold text-slate-700">{preview.columns.length}</p>
              </div>
              <div className="rounded-lg bg-white border border-[#e2e6ed] px-2 py-1.5">
                <p className="text-[9px] text-[#919bac]">空值</p>
                <p className="text-xs font-semibold text-slate-700">{missingCells}</p>
              </div>
            </div>

            {preview.dtypes && (
              <div className="mb-2 flex flex-wrap gap-1 shrink-0">
                {Object.entries(preview.dtypes).slice(0, 5).map(([column, dtype]) => (
                  <span key={column} className="inline-flex max-w-[150px] items-center gap-1 rounded-full bg-white px-2 py-0.5 text-[10px] text-[#919bac] border border-[#e2e6ed]" title={`${column}: ${dtype}`}>
                    <BarChart3 size={10} />
                    <span className="truncate">{column}</span>
                    <span className="text-slate-400">{dtype}</span>
                  </span>
                ))}
                {Object.keys(preview.dtypes).length > 5 && <span className="text-[10px] text-[#919bac]">+{Object.keys(preview.dtypes).length - 5}</span>}
              </div>
            )}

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
                {sortedRows.length}/{totalRows} 行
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
                    {preview.columns.map((col) => {
                      const sortMark = sortConfig?.column === col ? (sortConfig.direction === "asc" ? "↑" : "↓") : "";
                      return (
                        <th
                          key={col}
                          onClick={() => toggleSort(col)}
                          className="px-2 py-1.5 text-left text-[10px] font-semibold text-slate-500 border-b border-slate-200 whitespace-nowrap cursor-pointer hover:bg-[#ede9fe] transition-colors"
                          title={`${col}${preview.dtypes?.[col] ? ` (${preview.dtypes[col]})` : ""} — 点击排序`}
                        >
                          <span className="inline-flex items-center gap-1">
                            {col}
                            <ArrowUpDown size={9} className="text-slate-300" />
                            {sortMark && <span className="text-[#7c3aed]">{sortMark}</span>}
                          </span>
                        </th>
                      );
                    })}
                  </tr>
                </thead>
                <tbody>
                  {sortedRows.length === 0 ? (
                    <tr>
                      <td
                        colSpan={preview.columns.length + 1}
                        className="px-2 py-8 text-center text-[11px] text-[#919bac]"
                      >
                        无匹配数据
                      </td>
                    </tr>
                  ) : (
                    sortedRows.map((r, ri) => {
                      return (
                      <tr key={`${r.__index__}-${ri}`} className={`hover:bg-[#ede9fe]/40 transition-colors ${ri % 2 === 0 ? "bg-white" : "bg-slate-50/50"}`}>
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
        {preview.kind !== "pdf" && !preview.imageUrl && !preview.downloadUrl && preview.columns.length === 0 && preview.message && (
          <div className="flex flex-col items-center justify-center h-full text-[#919bac] text-center p-4">
            <FileText size={32} className="mb-2 text-slate-200" />
            <p className="text-xs">{preview.message}</p>
          </div>
        )}
      </div>
    </div>
  );
}
