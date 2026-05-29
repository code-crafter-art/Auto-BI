import axios from "axios";

import { getApiBaseUrl } from "@/lib/config";
import { normalizeAnalyzeResponse } from "./normalize";
import type { AnalyzeRequest, AnalyzeResponse, HealthResponse, LLMSettingsResponse, StreamEvent } from "./types";

const apiClient = axios.create({
  baseURL: getApiBaseUrl(),
  timeout: 120000,
});

export async function analyze(request: AnalyzeRequest) {
  const response = await apiClient.post<AnalyzeResponse>("/api/analyze", {
    query: request.query,
    context: request.context ?? "",
    history: request.history ?? [],
    chart_preferences: request.chart_preferences ?? "auto",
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

  fetch(`${baseUrl}/api/analyze/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      query: request.query,
      context: request.context ?? "",
      history: request.history ?? [],
      chart_preferences: request.chart_preferences ?? "auto",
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

/** 切换 LLM 提供商 */
export async function updateLLMProvider(provider: string, customConfig?: {
  api_key: string;
  base_url: string;
  model_name: string;
}) {
  const response = await apiClient.post("/api/settings/llm", {
    provider,
    ...(customConfig || {}),
  });
  return response.data;
}
