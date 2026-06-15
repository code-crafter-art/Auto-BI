export type StageStatus = "idle" | "active" | "done" | "error";
export type StageId = "understand" | "execute" | "report";

export type OmniMode = "analysis" | "transform";
export type OmniOutputType = "auto" | "report" | "chart" | "table" | "file";

export interface OmniTaskOptions {
  mode: OmniMode;
  outputType: OmniOutputType;
}

export interface OmniArtifactRef {
  filename: string;
  size?: number;
  kind?: "image" | "table" | "file" | "other";
}

export interface TechDetails {
  analysis?: string;
  code?: string;
  stdout?: string;
  stderr?: string;
}

export interface ChatImageRef {
  src: string;
  title: string;
  filename?: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  type: "text" | "image" | "error";
  content: string;
  imageData?: string;
  chartImages?: ChatImageRef[];
  taskId?: string;
  status?: StageStatus;
  artifacts?: OmniArtifactRef[];
  techDetails?: TechDetails;
  sessionId?: string | null;
}

export interface OmniFile {
  filename: string;
  size: number;
  ext: string;
}

export interface PreviewData {
  kind?: "table" | "pdf" | "image" | "download";
  columns: string[];
  rows: Record<string, unknown>[];
  shape?: number[] | null;
  dtypes?: Record<string, string>;
  message?: string;
  imageUrl?: string;
  downloadUrl?: string;
  text?: string;
  pageCount?: number;
  pagesRead?: number;
  metadata?: Record<string, unknown>;
  truncated?: boolean;
}

export interface GenFile {
  filename: string;
  size: number;
}
