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

export type AgentAction =
  | "plan"
  | "search_web"
  | "generate_code"
  | "review_code"
  | "execute_code"
  | "analyze"
  | "finish"
  | "unknown";

export interface ReActTraceStep {
  iteration: number;
  thought: string;
  action: string;
  action_input?: string;
  observation?: Record<string, unknown>;
}

export interface AgentRole {
  id: AgentAction;
  name: string;
  icon: string;
  color: string;
  bgColor: string;
  borderColor: string;
  description: string;
}

export interface TechDetails {
  analysis?: string;
  code?: string;
  stdout?: string;
  stderr?: string;
  reactThoughts?: string[];
  reactTrace?: ReActTraceStep[];
  executionTime?: number;
}

export interface ChatImageRef {
  src: string;
  title: string;
  filename?: string;
}

/** OmniWorkspace 消息（区别于 lib/api/types.ts 中的旧版 ChatMessage） */
export interface OmniChatMessage {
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
  edited?: boolean;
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
