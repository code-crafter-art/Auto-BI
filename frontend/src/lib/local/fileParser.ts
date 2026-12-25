"use client";

import type { LocalFileEntry, PreviewData } from "@/components/omni/types";

const PREVIEW_ROW_LIMIT = 200;
const SHEETJS_CDN_URL = "https://cdn.sheetjs.com/xlsx-0.20.3/package/dist/xlsx.full.min.js";

interface SheetJSStatic {
  read: (data: ArrayBuffer, opts?: { type?: string }) => {
    SheetNames: string[];
    Sheets: Record<string, unknown>;
  };
  utils: {
    sheet_to_json: (sheet: unknown, opts?: { defval?: unknown; raw?: boolean }) => Record<string, unknown>[];
    sheet_to_csv: (sheet: unknown) => string;
  };
}

let sheetJsPromise: Promise<SheetJSStatic> | null = null;

function loadSheetJS(): Promise<SheetJSStatic> {
  if (typeof window === "undefined") {
    return Promise.reject(new Error("仅支持在浏览器环境加载 Excel 解析器"));
  }
  const win = window as unknown as { XLSX?: SheetJSStatic };
  if (win.XLSX) return Promise.resolve(win.XLSX);
  if (sheetJsPromise) return sheetJsPromise;

  sheetJsPromise = new Promise<SheetJSStatic>((resolve, reject) => {
    const script = document.createElement("script");
    script.src = SHEETJS_CDN_URL;
    script.async = true;
    script.onload = () => {
      if (win.XLSX) resolve(win.XLSX);
      else reject(new Error("SheetJS 加载成功但未暴露 XLSX 对象"));
    };
    script.onerror = () => {
      sheetJsPromise = null;
      reject(new Error("无法从 CDN 加载 SheetJS，请检查网络或切换至「上传云端」模式"));
    };
    document.head.appendChild(script);
  });
  return sheetJsPromise;
}

export function sanitizeTableName(filename: string, existingNames: Set<string> = new Set()): string {
  const stem = filename.replace(/\.[^.]+$/, "");
  let clean = stem
    .toLowerCase()
    .replace(/[^a-z0-9_\u4e00-\u9fff]+/g, "_")
    .replace(/^_+|_+$/g, "");
  if (!clean || /^[0-9]/.test(clean)) clean = `t_${clean || "data"}`;
  let candidate = clean.slice(0, 48);
  let seq = 2;
  while (existingNames.has(candidate)) {
    candidate = `${clean.slice(0, 42)}_${seq++}`;
  }
  return candidate;
}

export function decodeBytesSmart(buffer: ArrayBuffer): { text: string; encoding: string } {
  const bytes = new Uint8Array(buffer);
  // Strip UTF-8 BOM if present
  try {
    const utf8 = new TextDecoder("utf-8", { fatal: true });
    let text = utf8.decode(bytes);
    if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
    return { text, encoding: "utf-8" };
  } catch {
    try {
      const gbk = new TextDecoder("gb18030", { fatal: true });
      return { text: gbk.decode(bytes), encoding: "gb18030" };
    } catch {
      const latin = new TextDecoder("latin1");
      return { text: latin.decode(bytes), encoding: "latin1" };
    }
  }
}

/** RFC-4180 compliant streaming CSV/TSV parser (handles quoted commas, doubled quotes, embedded newlines) */
export function parseDelimitedText(
  text: string,
  delimiter = ",",
  maxRows = Number.POSITIVE_INFINITY
): { columns: string[]; rows: Record<string, unknown>[]; totalRows: number; truncated: boolean } {
  const records: string[][] = [];
  let row: string[] = [];
  let field = "";
  let inQuotes = false;
  let totalDataRows = 0;
  let header: string[] | null = null;
  let truncated = false;

  const pushRow = () => {
    if (row.length === 1 && row[0].trim() === "" && !inQuotes) {
      row = [];
      return;
    }
    if (!header) {
      header = row.map((h, i) => h.trim() || `col_${i + 1}`);
    } else {
      totalDataRows += 1;
      if (records.length < maxRows) {
        records.push(row);
      } else {
        truncated = true;
      }
    }
    row = [];
  };

  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (inQuotes) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i++;
        } else {
          inQuotes = false;
        }
      } else {
        field += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === delimiter) {
      row.push(field);
      field = "";
    } else if (ch === "\n") {
      row.push(field);
      field = "";
      pushRow();
    } else if (ch === "\r") {
      if (text[i + 1] === "\n") i++;
      row.push(field);
      field = "";
      pushRow();
    } else {
      field += ch;
    }
  }
  if (field.length > 0 || row.length > 0) {
    row.push(field);
    pushRow();
  }

  const columns = header || [];
  const rows = records.map((vals) => {
    const obj: Record<string, unknown> = {};
    for (let c = 0; c < columns.length; c++) {
      const v = vals[c] ?? "";
      obj[columns[c]] = v === "" ? null : v;
    }
    return obj;
  });

  return { columns, rows, totalRows: totalDataRows, truncated };
}

export function rowsToCsvText(columns: string[], rows: Record<string, unknown>[]): string {
  const esc = (v: unknown) => {
    const s = v == null ? "" : String(v);
    return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return [
    columns.map(esc).join(","),
    ...rows.map((r) => columns.map((c) => esc(r[c])).join(",")),
  ].join("\n");
}

function inferDtypes(columns: string[], rows: Record<string, unknown>[]): Record<string, string> {
  const out: Record<string, string> = {};
  for (const col of columns) {
    const sample = rows.slice(0, 40).map((r) => r[col]).filter((v) => v != null && v !== "");
    if (!sample.length) {
      out[col] = "empty";
    } else if (sample.every((v) => !Number.isNaN(Number(v)))) {
      out[col] = "number";
    } else if (sample.every((v) => v === true || v === false || v === "true" || v === "false")) {
      out[col] = "boolean";
    } else {
      out[col] = "text";
    }
  }
  return out;
}

export async function parseLocalFile(
  file: File,
  existingTables: Set<string> = new Set()
): Promise<LocalFileEntry> {
  const ext = file.name.includes(".") ? file.name.slice(file.name.lastIndexOf(".")).toLowerCase() : "";
  const tableName = sanitizeTableName(file.name, existingTables);
  const id = `local-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;

  if (file.size === 0) {
    return {
      id,
      filename: file.name,
      tableName,
      size: 0,
      ext,
      file,
      preview: {
        kind: "table",
        source: "local",
        columns: [],
        rows: [],
        shape: [0, 0],
        message: "空文件（0 字节 · 纯本地）",
      },
    };
  }

  if (ext === ".pdf") {
    const localUrl = URL.createObjectURL(new Blob([file], { type: "application/pdf" }));
    return {
      id,
      filename: file.name,
      tableName,
      size: file.size,
      ext,
      file,
      localUrl,
      preview: {
        kind: "pdf",
        source: "local",
        columns: [],
        rows: [],
        localUrl,
        message: "纯本地模式 · 调用浏览器原生 PDF 查看器（零上传）",
      },
    };
  }

  if (ext === ".parquet") {
    return {
      id,
      filename: file.name,
      tableName,
      size: file.size,
      ext,
      file,
      preview: {
        kind: "download",
        source: "local",
        columns: [],
        rows: [],
        message: "Parquet 已在浏览器就绪（零上传），请切换至顶部「本地 SQL」使用 DuckDB-WASM 查询预览。",
      },
    };
  }

  if (ext === ".csv" || ext === ".tsv") {
    const buf = await file.arrayBuffer();
    const { text, encoding } = decodeBytesSmart(buf);
    const delim = ext === ".tsv" ? "\t" : ",";
    const parsed = parseDelimitedText(text, delim, PREVIEW_ROW_LIMIT);
    const encNote = encoding !== "utf-8" ? ` · 按 ${encoding} 自动解码` : "";
    const preview: PreviewData = {
      kind: "table",
      source: "local",
      columns: parsed.columns,
      rows: parsed.rows,
      shape: [parsed.totalRows, parsed.columns.length],
      dtypes: inferDtypes(parsed.columns, parsed.rows),
      truncated: parsed.truncated,
      message: `纯本地零上传 · 共 ${parsed.totalRows.toLocaleString()} 行（预览前 ${parsed.rows.length} 行${encNote}）`,
    };
    return {
      id,
      filename: file.name,
      tableName,
      size: file.size,
      ext,
      file,
      preview,
      // Store UTF-8 normalized CSV text so DuckDB-WASM & Pyodide handle GB18030 & TSV files seamlessly
      csvText:
        delim === ","
          ? text
          : (() => {
              const full = parseDelimitedText(text, delim);
              return rowsToCsvText(full.columns, full.rows);
            })(),
    };
  }

  if (ext === ".json" || ext === ".jsonl" || ext === ".ndjson") {
    const buf = await file.arrayBuffer();
    const { text, encoding } = decodeBytesSmart(buf);
    let arr: Record<string, unknown>[] = [];
    try {
      const trimmed = text.trim();
      if (ext === ".jsonl" || ext === ".ndjson") {
        arr = trimmed
          .split(/\r?\n/)
          .filter(Boolean)
          .map((line) => JSON.parse(line) as Record<string, unknown>);
      } else {
        const parsed = JSON.parse(trimmed) as unknown;
        if (Array.isArray(parsed)) {
          arr = parsed.map((item) => (item && typeof item === "object" ? (item as Record<string, unknown>) : { value: item }));
        } else if (parsed && typeof parsed === "object") {
          const obj = parsed as Record<string, unknown>;
          const firstArr = Object.values(obj).find((v) => Array.isArray(v));
          arr = Array.isArray(firstArr) ? (firstArr as Record<string, unknown>[]) : [obj];
        }
      }
    } catch (err) {
      return {
        id,
        filename: file.name,
        tableName,
        size: file.size,
        ext,
        file,
        preview: {
          kind: "download",
          source: "local",
          columns: [],
          rows: [],
          message: `JSON 格式异常（${err instanceof Error ? err.message : "解析失败"}）`,
        },
      };
    }

    const colSet = new Set<string>();
    for (const r of arr.slice(0, PREVIEW_ROW_LIMIT)) {
      if (r && typeof r === "object") {
        Object.keys(r).forEach((k) => colSet.add(k));
      }
    }
    const columns = Array.from(colSet);
    const previewRows = arr.slice(0, PREVIEW_ROW_LIMIT).map((r) => {
      const flat: Record<string, unknown> = {};
      for (const c of columns) {
        const val = r?.[c];
        flat[c] = val != null && typeof val === "object" ? JSON.stringify(val) : val;
      }
      return flat;
    });
    const encNote = encoding !== "utf-8" ? ` · 按 ${encoding} 解码` : "";
    const csvText = columns.length ? rowsToCsvText(columns, arr.map((r) => {
      const flat: Record<string, unknown> = {};
      for (const c of columns) {
        const val = r?.[c];
        flat[c] = val != null && typeof val === "object" ? JSON.stringify(val) : val;
      }
      return flat;
    })) : undefined;

    return {
      id,
      filename: file.name,
      tableName,
      size: file.size,
      ext,
      file,
      csvText,
      preview: {
        kind: "table",
        source: "local",
        columns,
        rows: previewRows,
        shape: [arr.length, columns.length],
        dtypes: inferDtypes(columns, previewRows),
        truncated: arr.length > PREVIEW_ROW_LIMIT,
        message: `纯本地零上传 · 共 ${arr.length.toLocaleString()} 条（预览前 ${previewRows.length} 条${encNote}）`,
      },
    };
  }

  if (ext === ".xlsx" || ext === ".xls") {
    try {
      const XLSX = await loadSheetJS();
      const buf = await file.arrayBuffer();
      const wb = XLSX.read(buf, { type: "array" });
      const sheetName = wb.SheetNames[0];
      const sheet = wb.Sheets[sheetName];
      const allRows = XLSX.utils.sheet_to_json(sheet, { defval: null, raw: true });
      const columns = allRows.length ? Object.keys(allRows[0]) : [];
      const previewRows = allRows.slice(0, PREVIEW_ROW_LIMIT);
      const csvText = XLSX.utils.sheet_to_csv(sheet);
      return {
        id,
        filename: file.name,
        tableName,
        size: file.size,
        ext,
        file,
        csvText,
        preview: {
          kind: "table",
          source: "local",
          columns,
          rows: previewRows,
          shape: [allRows.length, columns.length],
          dtypes: inferDtypes(columns, previewRows),
          truncated: allRows.length > PREVIEW_ROW_LIMIT,
          message: `纯本地零上传 · 工作表 ${sheetName}（共 ${allRows.length.toLocaleString()} 行，预览前 ${previewRows.length} 行）`,
        },
      };
    } catch (err) {
      return {
        id,
        filename: file.name,
        tableName,
        size: file.size,
        ext,
        file,
        preview: {
          kind: "download",
          source: "local",
          columns: [],
          rows: [],
          message: err instanceof Error ? err.message : "Excel 本地解析失败",
        },
      };
    }
  }

  return {
    id,
    filename: file.name,
    tableName,
    size: file.size,
    ext,
    file,
    preview: {
      kind: "download",
      source: "local",
      columns: [],
      rows: [],
      message: `暂不支持纯本地预览 ${ext || "该"} 格式，可切换「上传云端」处理。`,
    },
  };
}

export async function createBrowserDemoLocalFile(existingTables: Set<string> = new Set()): Promise<LocalFileEntry> {
  const states = ["SP", "RJ", "MG", "RS", "PR", "SC", "BA", "DF"];
  const cats = ["美妆健康", "家居家纺", "电子配件", "运动户外", "腕表礼品"];
  const lines = ["order_id,order_month,state,category,orders,gmv,on_time_rate"];
  for (let i = 1; i <= 240; i++) {
    const m = `2026-${String(((i - 1) % 12) + 1).padStart(2, "0")}`;
    const st = states[(i * 3) % states.length];
    const cat = cats[(i * 5) % cats.length];
    const orders = 20 + ((i * 17) % 140) + (st === "SP" ? 120 : st === "RJ" ? 45 : 0);
    const gmv = Math.round(orders * (115 + ((i * 29) % 210)));
    const onTime = Math.min(99.2, Math.max(82.5, Number((89 + ((i * 7) % 10) + (st === "SP" ? 2.4 : 0)).toFixed(1))));
    lines.push(`ORD-${String(i).padStart(4, "0")},${m},${st},${cat},${orders},${gmv},${onTime}`);
  }
  const csv = lines.join("\n");
  const file = new File([csv], "demo_local_sales.csv", { type: "text/csv" });
  return parseLocalFile(file, existingTables);
}
