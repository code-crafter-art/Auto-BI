export type ChartType = "bar" | "line" | "pie" | "scatter" | "area" | string;

export interface ChartDataPoint {
  value: number | string;
  name?: string;
}

export interface ChartSeries {
  type?: ChartType;
  name?: string;
  data?: Array<number | string | ChartDataPoint>;
  areaStyle?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface AxisConfig {
  type?: string;
  data?: Array<string | number>;
  name?: string;
  [key: string]: unknown;
}

export interface ChartConfig {
  type: ChartType;
  title: string;
  xAxis?: AxisConfig;
  yAxis?: AxisConfig;
  series: ChartSeries[];
  tooltip?: Record<string, unknown>;
  legend?: Record<string, unknown>;
}

export interface HistoryItem {
  role: "user" | "assistant";
  query: string;
  sql_query?: string | null;
  insights?: string | null;
}

export interface AnalyzeRequest {
  query: string;
  context?: string;
  history?: HistoryItem[];
  chart_preferences?: string;
  session_id?: string | null;
}

export interface AnalyzeResponse {
  success: boolean;
  message: string;
  data?: {
    intent?: string;
    sql_query?: string | null;
    sql_error?: string | null;
  };
  charts?: ChartConfig[];
  insights?: string;
  session_id?: string | null;
  timestamp?: string;
}

export interface LLMProviderInfo {
  name: string;
  base_url: string;
  default_model: string;
  models?: string[];
}

export interface LLMSettingsResponse {
  current: {
    provider: string;
    base_url: string;
    model: string;
    temperature?: number;
    has_key: boolean;
    key_preview?: string;
    embedding_base_url?: string;
    embedding_model?: string;
    has_embedding_key?: boolean;
    embedding_key_preview?: string;
  };
  providers: Record<string, LLMProviderInfo>;
}

export interface LLMSettingsUpdatePayload {
  provider: string;
  api_key?: string;
  base_url?: string;
  model_name?: string;
  temperature?: number;
  embedding_api_key?: string;
  embedding_base_url?: string;
  embedding_model?: string;
  persist_to_env?: boolean;
}

export interface LLMTestResponse {
  ok: boolean;
  status_code?: number;
  latency_ms: number;
  message: string;
}

/** SSE 流式事件 */
export interface StreamEvent {
  type: "status" | "result" | "error";
  message?: string;
  node?: string;
  session_id?: string | null;
  // result fields
  success?: boolean;
  charts?: ChartConfig[];
  insights?: string;
  data?: Record<string, unknown>;
}

export interface HealthResponse {
  status: string;
  timestamp: string;
  version: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  isError?: boolean;
  charts?: ChartConfig[];
  sqlQuery?: string | null;
  sqlError?: string | null;
  intent?: string;
  insights?: string | null;
  timestamp?: string;
}

export interface ChatSessionSummary {
  id: string;
  title: string;
  preview: string;
  message_count: number;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface ChatHistoryMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  sql_query?: string | null;
  sql_error?: string | null;
  intent?: string | null;
  insights?: string | null;
  charts?: ChartConfig[];
  is_error?: boolean;
  created_at?: string | null;
}

export interface ChatSessionDetail {
  session: ChatSessionSummary;
  messages: ChatHistoryMessage[];
}

export interface NormalizedAnalyzeResult {
  ok: boolean;
  message: string;
  insights: string;
  charts: ChartConfig[];
  intent?: string;
  sqlQuery?: string | null;
  sqlError?: string | null;
  sessionId?: string | null;
  timestamp?: string;
}
