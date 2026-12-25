import axios from "axios";

import { getApiBaseUrl, getOmniUploadApiBaseUrlCandidates } from "@/lib/config";
import { normalizeAnalyzeResponse } from "./normalize";
import type { AnalyzeRequest, AnalyzeResponse, ChatSessionDetail, ChatSessionSummary, HealthResponse, LLMSettingsResponse, LLMSettingsUpdatePayload, LLMTestResponse, StreamEvent } from "./types";

export const apiClient = axios.create({
  baseURL: getApiBaseUrl(),
  timeout: 120000,
});

// 自动为所有请求附加 JWT 认证头（从 localStorage 读取）
function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("autobi_token");
}

apiClient.interceptors.request.use((config) => {
  const token = getAuthToken();
  if (token && config.headers) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// 统一处理后端错误：自定义异常处理用 message，标准错误用 detail
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.data) {
      error.message = error.response.data.message || error.response.data.detail || error.message;
    }
    // Token 过期/无效 → 清除本地存储并跳转到登录
    if (error.response?.status === 401 && typeof window !== "undefined") {
      const msg = (error.response.data?.detail || "").toLowerCase();
      if (msg.includes("token")) {
        localStorage.removeItem("autobi_token");
        localStorage.removeItem("autobi_user");
        // 触发自定义事件，AuthContext 监听后更新状态
        window.dispatchEvent(new CustomEvent("auth:expired"));
      }
    }
    return Promise.reject(error);
  }
);

export async function analyze(request: AnalyzeRequest) {
  const response = await apiClient.post<AnalyzeResponse>("/api/analyze", {
    query: request.query,
    context: request.context ?? "",
    history: request.history ?? [],
    chart_preferences: request.chart_preferences ?? "auto",
    session_id: request.session_id ?? null,
  });

  return normalizeAnalyzeResponse(response.data);
}

export async function getHealth() {
  const response = await apiClient.get<HealthResponse>("/health");
  return response.data;
}

/**
 * 流式分析：通过 SSE 接收进度事件和最终结果
 * onEvent: 每收到一个事件回调
 * 返回 controller，调用 controller.abort() 可取消
 */
export function streamAnalyze(
  request: AnalyzeRequest,
  onEvent: (event: StreamEvent) => void,
  onError?: (error: string) => void,
): AbortController {
  const controller = new AbortController();
  const baseUrl = getApiBaseUrl() || window.location.origin;

  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const token = getAuthToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  fetch(`${baseUrl}/api/analyze/stream`, {
    method: "POST",
    headers,
    body: JSON.stringify({
      query: request.query,
      context: request.context ?? "",
      history: request.history ?? [],
      chart_preferences: request.chart_preferences ?? "auto",
      session_id: request.session_id ?? null,
    }),
    signal: controller.signal,
  })
    .then(async (response) => {
      if (!response.ok) {
        const text = await response.text().catch(() => "");
        onError?.(`请求失败 (${response.status}): ${text}`);
        return;
      }

      const reader = response.body?.getReader();
      if (!reader) {
        onError?.("响应流不可用");
        return;
      }

      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (line.startsWith("data: ")) {
            try {
              const data = JSON.parse(line.slice(6)) as StreamEvent;
              onEvent(data);
            } catch {
              // 跳过无法解析的行
            }
          }
        }
      }
    })
    .catch((err) => {
      if (err.name !== "AbortError") {
        onError?.(err.message || "流式请求失败");
      }
    });

  return controller;
}

/** 获取 LLM 设置和可选提供商列表 */
export async function getLLMSettings() {
  const response = await apiClient.get<LLMSettingsResponse>("/api/settings/llm");
  return response.data;
}

/** 保存并切换 LLM 提供商 / API Key（仅管理员） */
export async function updateLLMSettings(payload: LLMSettingsUpdatePayload) {
  const response = await apiClient.post("/api/settings/llm", payload);
  return response.data;
}

/** 测试 LLM 连通性（仅管理员） */
export async function testLLMSettings(payload: LLMSettingsUpdatePayload) {
  const response = await apiClient.post<LLMTestResponse>("/api/settings/llm/test", payload);
  return response.data;
}

/** 兼容旧调用 */
export async function updateLLMProvider(provider: string, customConfig?: {
  api_key: string;
  base_url: string;
  model_name: string;
}) {
  return updateLLMSettings({
    provider,
    ...(customConfig || {}),
  });
}

// ──────────── Chat History API ────────────

export async function listChatSessions(limit = 20, offset = 0) {
  const response = await apiClient.get<{ sessions: ChatSessionSummary[] }>("/api/chat/sessions", {
    params: { limit, offset },
  });
  return response.data;
}

export async function getChatSession(sessionId: string) {
  const response = await apiClient.get<ChatSessionDetail>(`/api/chat/sessions/${encodeURIComponent(sessionId)}`);
  return response.data;
}

export async function deleteChatSession(sessionId: string) {
  const response = await apiClient.delete(`/api/chat/sessions/${encodeURIComponent(sessionId)}`);
  return response.data;
}

export async function clearChatSessions() {
  const response = await apiClient.delete("/api/chat/sessions");
  return response.data;
}

// ──────────── Profile API ────────────

export async function getProfile() {
  const response = await apiClient.get("/api/auth/me");
  return response.data;
}

export async function updateProfile(body: { nickname?: string; username?: string; email?: string | null; phone?: string | null; bio?: string | null }) {
  const response = await apiClient.put("/api/auth/me/profile", body);
  return response.data;
}

export async function changePassword(currentPassword: string, newPassword: string) {
  const response = await apiClient.put("/api/auth/me/password", {
    current_password: currentPassword,
    new_password: newPassword,
  });
  return response.data;
}

export async function uploadAvatar(file: File) {
  const formData = new FormData();
  formData.append("file", file);
  const response = await apiClient.post("/api/auth/me/avatar", formData);
  return response.data;
}

// ──────────── OmniData Agent API ────────────

const OMNI_UPLOAD_TIMEOUT_MS = 300_000;
const OMNI_UPLOAD_PROBE_TIMEOUT_MS = 1_500;
let cachedOmniUploadBaseUrl: string | null = null;

function buildApiUrl(baseUrl: string, path: string) {
  return baseUrl ? `${baseUrl}${path}` : path;
}

async function canReachOmniUploadBaseUrl(baseUrl: string) {
  if (!baseUrl) return true;
  try {
    await axios.get(buildApiUrl(baseUrl, "/health"), { timeout: OMNI_UPLOAD_PROBE_TIMEOUT_MS });
    return true;
  } catch {
    return false;
  }
}

function shouldFallbackUpload(error: unknown) {
  return axios.isAxiosError(error) && !error.response;
}

function createUploadFormData(file: File) {
  const formData = new FormData();
  formData.append("file", file);
  return formData;
}

export async function omniUploadFile(file: File, providedToken?: string, onProgress?: (percent: number) => void) {
  const headers: Record<string, string> = {};
  const token = providedToken || getAuthToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  const configuredCandidates = getOmniUploadApiBaseUrlCandidates();
  const candidates = cachedOmniUploadBaseUrl !== null
    ? [cachedOmniUploadBaseUrl, ...configuredCandidates.filter((baseUrl) => baseUrl !== cachedOmniUploadBaseUrl)]
    : configuredCandidates;
  let lastError: unknown;

  for (const baseUrl of candidates) {
    if (baseUrl && baseUrl !== cachedOmniUploadBaseUrl) {
      const reachable = await canReachOmniUploadBaseUrl(baseUrl);
      if (!reachable) continue;
    }

    try {
      const response = await axios.post(buildApiUrl(baseUrl, "/api/omni/upload"), createUploadFormData(file), {
        headers,
        timeout: OMNI_UPLOAD_TIMEOUT_MS,
        onUploadProgress: (event) => {
          if (!onProgress || !event.total) return;
          onProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)));
        },
      });
      cachedOmniUploadBaseUrl = baseUrl;
      onProgress?.(100);
      return response.data;
    } catch (error: unknown) {
      lastError = error;
      if (!baseUrl || !shouldFallbackUpload(error)) {
        throw error;
      }
    }
  }

  throw lastError || new Error("上传失败");
}

export async function omniListFiles() {
  const response = await apiClient.get("/api/omni/files");
  return response.data;
}

export async function omniDeleteFile(filename: string) {
  const response = await apiClient.delete(`/api/omni/files/${encodeURIComponent(filename)}`);
  return response.data;
}

export async function omniPreviewFile(filename: string) {
  const response = await apiClient.get(`/api/omni/preview/${encodeURIComponent(filename)}`);
  return response.data;
}

export async function omniExecuteCode(code: string, timeout = 60) {
  const response = await apiClient.post("/api/omni/execute", { code, timeout });
  return response.data;
}

export async function omniListGenerated() {
  const response = await apiClient.get("/api/omni/generated");
  return response.data;
}

export async function omniDownloadGeneratedFile(filename: string): Promise<Blob> {
  const response = await apiClient.get(`/api/omni/generated/${encodeURIComponent(filename)}`, {
    responseType: "blob",
  });
  return response.data;
}

export async function omniDownloadUploadedFile(filename: string): Promise<Blob> {
  const response = await apiClient.get(`/api/omni/download/${encodeURIComponent(filename)}`, {
    responseType: "blob",
  });
  return response.data;
}

export async function omniCleanupData() {
  const response = await apiClient.post("/api/omni/cleanup");
  return response.data;
}

export function omniGeneratedFileUrl(filename: string) {
  const base = getApiBaseUrl() || "";
  return `${base}/api/omni/generated/${encodeURIComponent(filename)}`;
}

// ──────────── Auto-BI v3 APIs (Semantic / Golden SQL / Observability) ────────────

export async function saveGoldenSQL(payload: { question: string; sql: string; dataset?: string; notes?: string }) {
  const response = await apiClient.post("/api/feedback/golden-sql", payload);
  return response.data;
}

export async function getSemanticOverview() {
  const response = await apiClient.get("/api/semantic/overview");
  return response.data;
}

export async function getMetricsSummary() {
  const response = await apiClient.get("/api/metrics/summary");
  return response.data;
}

export async function getMetricsTraces(limit = 30) {
  const response = await apiClient.get("/api/metrics/traces", { params: { limit } });
  return response.data;
}
