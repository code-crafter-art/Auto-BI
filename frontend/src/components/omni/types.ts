export type StageStatus = "idle" | "active" | "done" | "error";
export type StageId = "understand" | "execute" | "report";

export type OmniMode = "analysis" | "transform";
export type WorkspaceRouteMode = "auto" | "warehouse" | "file" | "deep";
export type WorkspaceViewTab = "chat" | "sql";
export type OmniOutputType = "auto" | "report" | "chart" | "table" | "file";

export interface OmniTaskOptions {
  mode: OmniMode;
  workspaceMode: WorkspaceRouteMode;
  outputType: OmniOutputType;
  allowWebSearch: boolean;
}

export interface OmniArtifactRef {
  filename: string;
  size?: number;
  kind?: "image" | "table" | "file" | "other";
}

export type AgentAction =
  | "plan"
  | "search_metrics"
  | "profile"
  | "profile_dataset"
  | "search_web"
  | "web_search_info"
  | "generate_sql"
  | "review_sql"
  | "execute_sql"
  | "query_uploaded_duckdb"
  | "generate_code"
  | "review_code"
  | "execute_code"
  | "run_python_analysis"
  | "read_pdf_document"
  | "analyze"
  | "finish"
  | "error"
  | "unknown";

export interface ReActTraceStep {
  iteration: number;
  step?: string;
  role?: string;
  thought: string;
  action: string;
  status?: string;
  duration_ms?: number;
  tokens?: number;
  action_input?: string;
  observation?: Record<string, unknown>;
}

export interface AgentRole {
  id: AgentAction;
  name: string;
  color: string;
  bgColor: string;
  borderColor: string;
  description: string;
}

export interface InterruptPayload {
  kind?: string;
  question: string;
  options: string[];
  original_query?: string;
}

export interface RagHit {
  name: string;
  score: number;
  source: string;
}

export interface TechDetails {
  analysis?: string;
  code?: string;
  stdout?: string;
  stderr?: string;
  sqlQuery?: string | null;
  engineUsed?: string | null;
  sandboxMode?: string | null;
  guardrailBlocked?: boolean;
  ragHits?: RagHit[];
  totalTokens?: number;
  reactThoughts?: string[];
  reactTrace?: ReActTraceStep[];
  executionTime?: number;
}

export interface ChatImageRef {
  src: string;
  title: string;
  filename?: string;
}

export interface SubQueryResult {
  question: string;
  sql_query?: string;
  columns?: string[];
  rows?: Record<string, unknown>[];
  row_count?: number;
  duration_ms?: number;
  ok?: boolean;
  error?: string | null;
}

export interface OmniChatMessage {
  id: string;
  role: "user" | "assistant";
  type: "text" | "image" | "error";
  content: string;
  imageData?: string;
  chartImages?: ChatImageRef[];
  charts?: import("@/lib/api/types").ChartConfig[];
  sqlQuery?: string | null;
  sqlColumns?: string[];
  sqlRows?: Record<string, unknown>[];
  sqlRowCount?: number;
  subResults?: SubQueryResult[];
  engineUsed?: string | null;
  sandboxMode?: string | null;
  guardrailBlocked?: boolean;
  ragHits?: RagHit[];
  followUpQuestions?: string[];
  interrupt?: InterruptPayload | null;
  threadId?: string | null;
  originalQuery?: string;
  goldenSaved?: boolean;
  taskId?: string;
  status?: StageStatus;
  artifacts?: OmniArtifactRef[];
  techDetails?: TechDetails;
  sessionId?: string | null;
  edited?: boolean;
}

export interface OmniFile {
  filename: string;
  size: number;
  ext: string;
}

export interface PreviewData {
  kind?: "table" | "pdf" | "image" | "download";
  source?: "upload" | "generated" | "local";
  columns: string[];
  rows: Record<string, unknown>[];
  shape?: number[] | null;
  dtypes?: Record<string, string>;
  message?: string;
  imageUrl?: string;
  localUrl?: string;
  downloadUrl?: string;
  text?: string;
  pageCount?: number;
  pagesRead?: number;
  metadata?: Record<string, unknown>;
  truncated?: boolean;
}

export interface LocalFileEntry {
  id: string;
  filename: string;
  tableName: string;
  size: number;
  ext: string;
  file: File;
  preview: PreviewData;
  localUrl?: string;
  csvText?: string;
}

export interface GenFile {
  filename: string;
  size: number;
}
