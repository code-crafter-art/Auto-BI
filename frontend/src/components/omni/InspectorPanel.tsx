"use client";

import React, { useEffect, useMemo, useState } from "react";
import { ArrowUpDown, Download, ExternalLink, FileImage, FileText, Info, Loader2, Search, Table2 } from "lucide-react";
import { omniDownloadGeneratedFile, omniDownloadUploadedFile } from "@/lib/api/client";
import type { GenFile, PreviewData } from "./types";

interface InspectorPanelProps {
  selectedFile: { filename: string } | null;
  preview: PreviewData | null;
  localFile?: File | null;
  generatedFiles: GenFile[];
  onSelectGenerated?: (filename: string) => void;
}

async function triggerDownload(filename: string, isGenerated = true, localFile?: File | null) {
  if (localFile) {
    const url = URL.createObjectURL(localFile);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    return;
  }
  const blob = isGenerated
    ? await omniDownloadGeneratedFile(filename)
    : await omniDownloadUploadedFile(filename);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function AuthenticatedImagePreview({ filename }: { filename: string }) {
  const [state, setState] = useState<{ url: string | null; error: string | null; loading: boolean }>({
    url: null,
    error: null,
    loading: true,
  });

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    omniDownloadGeneratedFile(filename)
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setState({ url: objectUrl, error: null, loading: false });
      })
      .catch(() => {
        if (!active) return;
        setState({ url: null, error: "图片加载失败，请尝试下载查看", loading: false });
      });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [filename]);

  if (state.loading) {
    return (
      <div className="flex flex-1 items-center justify-center p-8 text-zinc-400">
        <Loader2 size={18} className="animate-spin" />
      </div>
    );
  }
  if (state.error || !state.url) {
    return <div className="p-4 text-[12px] text-rose-600">{state.error || "图片预览不可用"}</div>;
  }
  return (
    <div className="flex flex-1 items-center justify-center overflow-auto bg-[#f8f9fb] p-4">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={state.url}
        alt={filename}
        className="max-h-full max-w-full rounded-lg border border-zinc-200 bg-white object-contain shadow-sm"
      />
    </div>
  );
}

function AuthenticatedPdfPreview({
  filename,
  isGenerated,
  preview,
}: {
  filename: string;
  isGenerated: boolean;
  preview: PreviewData;
}) {
  const [viewMode, setViewMode] = useState<"native" | "text">("native");
  const [state, setState] = useState<{ url: string | null; error: string | null; loading: boolean }>({
    url: null,
    error: null,
    loading: true,
  });

  useEffect(() => {
    if (preview.localUrl) {
      return;
    }
    let active = true;
    let objectUrl: string | null = null;
    const loader = isGenerated ? omniDownloadGeneratedFile : omniDownloadUploadedFile;
    loader(filename)
      .then((rawBlob) => {
        if (!active) return;
        const pdfBlob = rawBlob.type === "application/pdf" ? rawBlob : new Blob([rawBlob], { type: "application/pdf" });
        objectUrl = URL.createObjectURL(pdfBlob);
        setState({ url: objectUrl, error: null, loading: false });
      })
      .catch(() => {
        if (!active) return;
        setState({ url: null, error: "PDF 加载失败，请尝试下载或切换至提取文本视图", loading: false });
      });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [filename, isGenerated, preview.localUrl]);

  const effectiveUrl = preview.localUrl || state.url;
  const effectiveLoading = preview.localUrl ? false : state.loading;
  const effectiveError = preview.localUrl ? null : state.error;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center justify-between gap-2 border-b border-zinc-100 bg-zinc-50/70 px-3 py-1.5">
        <div className="flex items-center rounded-md bg-zinc-200/60 p-0.5 text-[11px] font-medium">
          <button
            type="button"
            onClick={() => setViewMode("native")}
            className={`rounded px-2 py-0.5 transition-all ${
              viewMode === "native" ? "bg-white text-zinc-950 shadow-[0_1px_2px_rgba(0,0,0,0.06)]" : "text-zinc-500 hover:text-zinc-800"
            }`}
          >
            浏览器预览
          </button>
          <button
            type="button"
            onClick={() => setViewMode("text")}
            className={`rounded px-2 py-0.5 transition-all ${
              viewMode === "text" ? "bg-white text-zinc-950 shadow-[0_1px_2px_rgba(0,0,0,0.06)]" : "text-zinc-500 hover:text-zinc-800"
            }`}
          >
            提取文本
          </button>
        </div>
        {effectiveUrl && (
          <a
            href={effectiveUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] font-medium text-blue-600 transition-colors hover:bg-blue-50"
          >
            <ExternalLink size={11} /> 新标签打开
          </a>
        )}
      </div>

      {viewMode === "native" ? (
        effectiveLoading ? (
          <div className="flex flex-1 items-center justify-center p-8 text-zinc-400">
            <Loader2 size={18} className="animate-spin" />
          </div>
        ) : effectiveError || !effectiveUrl ? (
          <div className="p-4 text-[12px] text-rose-600">{effectiveError || "PDF 预览不可用"}</div>
        ) : (
          <iframe
            src={effectiveUrl}
            title={filename}
            className="min-h-0 w-full flex-1 border-0 bg-[#f4f5f7]"
          />
        )
      ) : (
        <div className="flex-1 overflow-y-auto p-4">
          {preview.text ? (
            <pre className="whitespace-pre-wrap font-sans text-[12.5px] leading-relaxed text-zinc-700">
              {preview.text}
            </pre>
          ) : (
            <p className="text-[12px] text-zinc-500">{preview.message || "未提取到文本（可能是扫描件）。"}</p>
          )}
        </div>
      )}
    </div>
  );
}

function InspectorContent({
  filename,
  preview,
  localFile,
}: {
  filename: string;
  preview: PreviewData;
  localFile?: File | null;
}) {
  const [search, setSearch] = useState("");
  const [sortCol, setSortCol] = useState<{ col: string; dir: "asc" | "desc" } | null>(null);
  const [downloading, setDownloading] = useState(false);

  const isLocal = preview.source === "local";
  const isGenerated = preview.source ? preview.source === "generated" : Boolean(preview.imageUrl);

  const rows = useMemo(() => {
    const raw = preview.rows || [];
    const cols = preview.columns || [];
    const q = search.trim().toLowerCase();
    const filtered = q
      ? raw.filter((r) => cols.some((c) => r[c] != null && String(r[c]).toLowerCase().includes(q)))
      : raw;
    if (!sortCol) return filtered;
    return [...filtered].sort((a, b) => {
      const av = a[sortCol.col];
      const bv = b[sortCol.col];
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      const an = Number(av);
      const bn = Number(bv);
      const cmp =
        !Number.isNaN(an) && !Number.isNaN(bn)
          ? an - bn
          : String(av).localeCompare(String(bv));
      return sortCol.dir === "asc" ? cmp : -cmp;
    });
  }, [preview, search, sortCol]);

  const toggleSort = (col: string) => {
    setSortCol((prev) =>
      !prev || prev.col !== col
        ? { col, dir: "asc" }
        : prev.dir === "asc"
        ? { col, dir: "desc" }
        : null
    );
  };

  const handleDownload = async () => {
    setDownloading(true);
    try {
      await triggerDownload(filename, isGenerated, isLocal ? localFile : null);
    } catch {
      alert("下载失败，文件可能已过期或被删除");
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="flex h-full flex-col bg-white">
      <div className="flex items-center justify-between gap-2 border-b border-zinc-200/80 px-4 py-3">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <p className="truncate text-[12.5px] font-semibold text-zinc-950" title={filename}>
              {filename}
            </p>
            <span
              className={`shrink-0 rounded px-1.5 py-0.5 font-mono text-[9.5px] font-medium ${
                isLocal
                  ? "bg-emerald-50 text-emerald-700"
                  : isGenerated
                  ? "bg-blue-50 text-blue-700"
                  : "bg-zinc-100 text-zinc-500"
              }`}
            >
              {isLocal ? "本地" : isGenerated ? "产物" : "上传"}
            </span>
          </div>
          <p className="mt-0.5 font-mono text-[10.5px] tabular-nums text-zinc-400">
            {preview.shape ? `${preview.shape[0]} 行 × ${preview.shape[1]} 列` : preview.kind === "image" ? "图片产物" : preview.message || "预览"}
          </p>
        </div>
        <button
          type="button"
          disabled={downloading}
          onClick={() => void handleDownload()}
          className="inline-flex shrink-0 items-center gap-1 rounded-md border border-zinc-200 px-2.5 py-1 text-[11px] font-medium text-zinc-600 transition-colors hover:bg-zinc-50 hover:text-zinc-950 disabled:opacity-50"
        >
          {downloading ? <Loader2 size={12} className="animate-spin" /> : <Download size={12} />} 下载
        </button>
      </div>

      {preview.message && preview.columns.length > 0 && (
        <div className="flex items-center gap-1.5 border-b border-zinc-100 bg-zinc-50/70 px-3.5 py-1.5 text-[11px] text-zinc-500">
          <Info size={11.5} className="shrink-0 text-zinc-400" />
          <span className="truncate">{preview.message}</span>
        </div>
      )}

      {preview.kind === "image" ? (
        <AuthenticatedImagePreview filename={filename} />
      ) : preview.kind === "pdf" ? (
        <AuthenticatedPdfPreview filename={filename} isGenerated={isGenerated} preview={preview} />
      ) : preview.columns.length > 0 ? (
        <>
          <div className="border-b border-zinc-100 px-3 py-2">
            <div className="flex items-center gap-2 rounded-lg border border-zinc-200 bg-zinc-50 px-2.5 py-1.5 focus-within:border-blue-500/40 focus-within:bg-white">
              <Search size={12.5} className="text-zinc-400" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="筛选当前预览行..."
                className="w-full bg-transparent text-[12px] text-zinc-800 placeholder:text-zinc-400 outline-none"
              />
            </div>
          </div>
          <div className="flex-1 overflow-auto">
            <table className="w-full border-collapse text-left text-[11.5px] tabular-nums">
              <thead className="sticky top-0 bg-zinc-50">
                <tr>
                  {preview.columns.map((col) => (
                    <th
                      key={col}
                      onClick={() => toggleSort(col)}
                      className="cursor-pointer whitespace-nowrap border-b border-zinc-200 px-3 py-2 font-medium text-zinc-500 hover:text-zinc-900"
                    >
                      <span className="inline-flex items-center gap-1">
                        {col}
                        <ArrowUpDown
                          size={10}
                          className={sortCol?.col === col ? "text-blue-600" : "text-zinc-300"}
                        />
                      </span>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100 font-mono text-zinc-700">
                {rows.length === 0 ? (
                  <tr>
                    <td colSpan={preview.columns.length} className="px-3 py-8 text-center font-sans text-[12px] text-zinc-400">
                      未匹配到符合条件的行
                    </td>
                  </tr>
                ) : (
                  rows.map((r, idx) => (
                    <tr key={idx} className="hover:bg-blue-50/30">
                      {preview.columns.map((col) => (
                        <td key={col} className="whitespace-nowrap px-3 py-1.5">
                          {r[col] == null || r[col] === "" ? (
                            <span className="text-zinc-300">null</span>
                          ) : (
                            String(r[col])
                          )}
                        </td>
                      ))}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <div className="p-4 text-[12px] leading-relaxed text-zinc-500">
          {preview.message || "暂不支持在线预览"}
        </div>
      )}
    </div>
  );
}

export default function InspectorPanel({
  selectedFile,
  preview,
  localFile,
  generatedFiles,
  onSelectGenerated,
}: InspectorPanelProps) {
  if (!selectedFile || !preview) {
    return (
      <div className="flex h-full flex-col items-center justify-center bg-white p-6 text-center">
        <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-xl border border-zinc-200 bg-zinc-50 text-zinc-400">
          <Table2 size={18} />
        </div>
        <p className="text-[13px] font-medium text-zinc-800">选择文件以预览数据</p>
        <p className="mt-1 max-w-[220px] text-[12px] leading-relaxed text-zinc-400">
          点击左侧上传的文件或下方生成产物，可在这里筛选、排序与下载。
        </p>
        {generatedFiles.length > 0 && (
          <div className="mt-5 w-full space-y-1 border-t border-zinc-100 pt-4 text-left">
            <p className="mb-2 text-[10.5px] font-medium uppercase tracking-wider text-zinc-400">
              最近生成
            </p>
            {generatedFiles.slice(0, 5).map((g) => (
              <button
                key={g.filename}
                type="button"
                onClick={() => onSelectGenerated?.(g.filename)}
                className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-[12px] text-zinc-600 transition-colors hover:bg-zinc-100 hover:text-zinc-950"
              >
                {/\.(png|jpe?g|webp|svg)$/i.test(g.filename) ? (
                  <FileImage size={13} className="text-blue-500" />
                ) : (
                  <FileText size={13} className="text-zinc-400" />
                )}
                <span className="truncate">{g.filename}</span>
              </button>
            ))}
          </div>
        )}
      </div>
    );
  }

  return <InspectorContent key={selectedFile.filename} filename={selectedFile.filename} preview={preview} localFile={localFile} />;
}
