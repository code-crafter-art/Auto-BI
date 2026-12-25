"use client";

import type { LocalFileEntry } from "./types_shim";

// Lazy CDN import keeps Next.js initial bundle & server disk at 0 extra bytes.
const DUCKDB_ESM_URL = "https://cdn.jsdelivr.net/npm/@duckdb/duckdb-wasm@1.29.0/+esm";

interface DuckDbConnection {
  query: (sql: string) => Promise<{
    schema: { fields: { name: string }[] };
    toArray: () => Record<string, unknown>[];
  }>;
  close: () => Promise<void>;
}

interface DuckDbInstance {
  instantiate: (mainModule: string, pthreadWorker?: string | null) => Promise<void>;
  connect: () => Promise<DuckDbConnection>;
  registerFileText: (name: string, text: string) => Promise<void>;
  registerFileBuffer: (name: string, buffer: Uint8Array) => Promise<void>;
  terminate: () => Promise<void>;
}

interface DuckDbModule {
  getJsDelivrBundles: () => Record<string, unknown>;
  selectBundle: (bundles: Record<string, unknown>) => Promise<{
    mainModule: string;
    mainWorker: string;
    pthreadWorker?: string | null;
  }>;
  ConsoleLogger: new (level?: number) => unknown;
  AsyncDuckDB: new (logger: unknown, worker: Worker) => DuckDbInstance;
}

export interface RegisteredDuckDbTable {
  tableName: string;
  filename: string;
  rowCount: number;
  columns: string[];
}

export interface LocalSqlResult {
  columns: string[];
  rows: Record<string, unknown>[];
  rowCount: number;
  durationMs: number;
  truncated: boolean;
}

let dbPromise: Promise<{ db: DuckDbInstance; conn: DuckDbConnection }> | null = null;
const registeredSignatures = new Map<string, string>();

const MUTATING_RE =
  /^\s*(DROP|DELETE|UPDATE|INSERT|ALTER|CREATE|TRUNCATE|ATTACH|DETACH|COPY|PRAGMA|GRANT|REVOKE)\b/i;

export function checkLocalReadOnlySql(sql: string): { ok: boolean; reason?: string } {
  const cleaned = sql
    .replace(/--[^\n]*/g, "")
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .trim()
    .replace(/;+$/, "")
    .trim();
  if (!cleaned) return { ok: false, reason: "SQL 不能为空" };
  if (cleaned.includes(";")) return { ok: false, reason: "只读保护：仅允许单条查询语句" };
  const hit = cleaned.match(MUTATING_RE);
  if (hit) return { ok: false, reason: `只读保护：已阻止 ${hit[1].toUpperCase()} 语句（可关闭顶部「仅只读」开关后执行）` };
  return { ok: true };
}

function normalizeArrowValue(v: unknown): unknown {
  if (v == null) return null;
  if (typeof v === "bigint") {
    const n = Number(v);
    return Number.isSafeInteger(n) ? n : v.toString();
  }
  if (v instanceof Date) return v.toISOString();
  if (typeof v === "object") {
    if (Array.isArray(v)) return JSON.stringify(v);
    if (typeof (v as { toJSON?: () => unknown }).toJSON === "function") {
      return normalizeArrowValue((v as { toJSON: () => unknown }).toJSON());
    }
    return String(v);
  }
  return v;
}

async function importRemoteEsm<T>(url: string): Promise<T> {
  // Dynamic Function prevents Turbopack/webpack from bundling or failing on remote ESM URL
  const dynamicImport = new Function("u", "return import(u)") as (u: string) => Promise<T>;
  return dynamicImport(url);
}

export async function getDuckDbEngine(onStatus?: (msg: string) => void) {
  if (dbPromise) return dbPromise;

  dbPromise = (async () => {
    onStatus?.("正在从 jsDelivr 懒加载 DuckDB-WASM...");
    const duckdb = await importRemoteEsm<DuckDbModule>(DUCKDB_ESM_URL);
    const bundles = duckdb.getJsDelivrBundles();
    const bundle = await duckdb.selectBundle(bundles);

    onStatus?.("正在启动浏览器 Web Worker...");
    const workerBlobUrl = URL.createObjectURL(
      new Blob([`importScripts("${bundle.mainWorker}");`], { type: "text/javascript" })
    );
    const worker = new Worker(workerBlobUrl);
    const logger = new duckdb.ConsoleLogger(3); // Warning level only
    const db = new duckdb.AsyncDuckDB(logger, worker);
    // Pass null for pthreadWorker to avoid requiring COOP/COEP headers
    await db.instantiate(bundle.mainModule, null);
    URL.revokeObjectURL(workerBlobUrl);

    const conn = await db.connect();
    onStatus?.("DuckDB-WASM 就绪（零上传）");
    return { db, conn };
  })().catch((err) => {
    dbPromise = null;
    throw err;
  });

  return dbPromise;
}

function escapeSqlIdent(name: string) {
  return `"${name.replace(/"/g, '""')}"`;
}

export async function syncLocalTablesToDuckDb(
  files: LocalFileEntry[],
  onStatus?: (msg: string) => void
): Promise<RegisteredDuckDbTable[]> {
  const { db, conn } = await getDuckDbEngine(onStatus);
  const queryable = files.filter(
    (f) => f.ext === ".parquet" || (typeof f.csvText === "string" && f.csvText.length > 0)
  );

  const tables: RegisteredDuckDbTable[] = [];
  for (const entry of queryable) {
    const sig = `${entry.filename}:${entry.size}:${entry.file.lastModified}`;
    const safeIdent = escapeSqlIdent(entry.tableName);

    if (registeredSignatures.get(entry.tableName) !== sig) {
      onStatus?.(`正在注册本地表 ${entry.tableName}...`);
      if (entry.ext === ".parquet") {
        const buf = new Uint8Array(await entry.file.arrayBuffer());
        const vfile = `${entry.tableName}.parquet`;
        await db.registerFileBuffer(vfile, buf);
        await conn.query(`CREATE OR REPLACE TABLE ${safeIdent} AS SELECT * FROM read_parquet('${vfile}')`);
      } else if (entry.csvText) {
        const vfile = `${entry.tableName}.csv`;
        await db.registerFileText(vfile, entry.csvText);
        await conn.query(
          `CREATE OR REPLACE TABLE ${safeIdent} AS SELECT * FROM read_csv_auto('${vfile}', header=true, ignore_errors=true)`
        );
      }
      registeredSignatures.set(entry.tableName, sig);
    }

    const cntRes = await conn.query(`SELECT COUNT(*) AS cnt FROM ${safeIdent}`);
    const rowCount = Number(normalizeArrowValue(cntRes.toArray()[0]?.cnt) ?? 0);
    const schemaRes = await conn.query(`SELECT * FROM ${safeIdent} LIMIT 0`);
    const columns = schemaRes.schema.fields.map((f) => f.name);
    tables.push({ tableName: entry.tableName, filename: entry.filename, rowCount, columns });
  }

  return tables;
}

export async function runLocalDuckDbQuery(
  sql: string,
  options: { readOnly?: boolean; maxDisplayRows?: number } = {}
): Promise<LocalSqlResult> {
  const readOnly = options.readOnly ?? true;
  const maxDisplayRows = options.maxDisplayRows ?? 500;

  if (readOnly) {
    const check = checkLocalReadOnlySql(sql);
    if (!check.ok) throw new Error(check.reason || "SQL 未通过只读校验");
  }

  const { conn } = await getDuckDbEngine();
  const t0 = performance.now();
  const result = await conn.query(sql);
  const durationMs = Math.round((performance.now() - t0) * 10) / 10;

  const columns = result.schema.fields.map((f) => f.name);
  const rawRows = result.toArray();
  const truncated = rawRows.length > maxDisplayRows;
  const sliced = truncated ? rawRows.slice(0, maxDisplayRows) : rawRows;
  const rows = sliced.map((r) => {
    const obj: Record<string, unknown> = {};
    for (const col of columns) {
      obj[col] = normalizeArrowValue(r[col]);
    }
    return obj;
  });

  return { columns, rows, rowCount: rawRows.length, durationMs, truncated };
}
