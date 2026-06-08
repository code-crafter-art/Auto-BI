import { generateId } from "@/lib/config";
import type { AnalyzeResponse, ChatMessage, NormalizedAnalyzeResult } from "./types";

export function normalizeAnalyzeResponse(payload: AnalyzeResponse): NormalizedAnalyzeResult {
  return {
    ok: payload.success,
    message: payload.message || "分析请求已处理",
    insights: payload.insights || payload.message || "暂无分析摘要",
    charts: Array.isArray(payload.charts) ? payload.charts : [],
    intent: payload.data?.intent,
    sqlQuery: payload.data?.sql_query ?? null,
    sqlError: payload.data?.sql_error ?? null,
    sessionId: payload.session_id ?? null,
    timestamp: payload.timestamp,
  };
}

export function normalizeApiError(error: unknown): string {
  if (typeof error === "object" && error !== null) {
    const maybeResponse = error as {
      response?: {
        data?: {
          message?: string;
          detail?: string;
        };
      };
      message?: string;
    };

    const backendMessage = maybeResponse.response?.data?.message;
    if (backendMessage) {
      return backendMessage;
    }

    const backendDetail = maybeResponse.response?.data?.detail;
    if (backendDetail) {
      return backendDetail;
    }

    if (maybeResponse.message) {
      if (maybeResponse.message === "Network Error") {
        return "无法连接后端服务，请确认 API 服务已启动。";
      }
      return maybeResponse.message;
    }
  }

  return "请求失败，请稍后重试。";
}

export function buildAssistantMessage(result: NormalizedAnalyzeResult): ChatMessage {
  return {
    id: generateId(),
    role: "assistant",
    text: result.insights || result.message,
    charts: result.charts,
    sqlQuery: result.sqlQuery,
    sqlError: result.sqlError,
    intent: result.intent,
    insights: result.insights || null,
    timestamp: result.timestamp,
  };
}

export function buildErrorMessage(message: string): ChatMessage {
  return {
    id: generateId(),
    role: "assistant",
    text: message,
    isError: true,
  };
}
