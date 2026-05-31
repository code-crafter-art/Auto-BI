export type StageStatus = "idle" | "active" | "done" | "error";
export type StageId = "understand" | "execute" | "report";

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  type: "text" | "image" | "error";
  content: string;
  imageData?: string;
}

export interface OmniFile {
  filename: string;
  size: number;
  ext: string;
}

export interface PreviewData {
  columns: string[];
  rows: Record<string, any>[];
  shape?: number[];
  dtypes?: Record<string, string>;
  message?: string;
  imageUrl?: string;
  downloadUrl?: string;
}

export interface GenFile {
  filename: string;
  size: number;
}
