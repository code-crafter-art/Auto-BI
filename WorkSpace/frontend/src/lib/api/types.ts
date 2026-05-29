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
  timestamp?: string;
}

export interface LLMProviderInfo {
  name: string;
  base_url: string;
  default_model: string;
}

export interface LLMSettingsResponse {
  current: {
    provider: string;
    base_url: string;
    model: string;
    has_key: boolean;
  };
  providers: Record<string, LLMProviderInfo>;
}

/** SSE 流式事件 */
export interface StreamEvent {
  type: "status" | "result" | "error";
  message?: string;
  node?: string;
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

export interface LLMProviderInfo {
  name: string;
  base_url: string;
  default_model: string;
}

export interface LLMSettingsResponse {
  current: {
    provider: string;
    base_url: string;
    model: string;
    has_key: boolean;
  };
  providers: Record<string, LLMProviderInfo>;
}

export interface NormalizedAnalyzeResult {
  ok: boolean;
  message: string;
  insights: string;
  charts: ChartConfig[];
  intent?: string;
  sqlQuery?: string | null;
  sqlError?: string | null;
  timestamp?: string;
}

export interface LLMProviderInfo {
  name: string;
  base_url: string;
  default_model: string;
}

export interface LLMSettingsResponse {
  current: {
    provider: string;
    base_url: string;
    model: string;
    has_key: boolean;
  };
  providers: Record<string, LLMProviderInfo>;
}
