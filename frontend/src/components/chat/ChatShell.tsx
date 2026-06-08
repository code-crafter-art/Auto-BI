"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import Composer from "@/components/chat/Composer";
import MessageList from "@/components/chat/MessageList";
import { analyze, getChatSession, getHealth, getLLMSettings, streamAnalyze, updateLLMProvider } from "@/lib/api/client";
import { generateId } from "@/lib/config";
import {
  buildAssistantMessage,
  buildErrorMessage,
  normalizeApiError,
} from "@/lib/api/normalize";
import type { AnalyzeRequest, ChatHistoryMessage, ChatMessage, HealthResponse, HistoryItem, StreamEvent } from "@/lib/api/types";

const INITIAL_MESSAGE: ChatMessage = {
  id: "init-1",
  role: "assistant",
  text:
    "你好！我是您的智能数据业务代表。\n您可以问我例如：\n- 找出客单价最高的前 5 个客户所在城市？\n- 圣保罗州各大区客户的购买单量排序图表，只取前 5 名。\n- 分析各州的准时送达率分布？",
};

interface ChatShellProps {
  sessionIdToLoad?: string | null;
  resetSignal?: number;
  onSessionChange?: (sessionId: string | null) => void;
}

function dataString(data: Record<string, unknown> | undefined, key: string): string | null {
  const value = data?.[key];
  return typeof value === "string" ? value : null;
}

function mapHistoryMessage(message: ChatHistoryMessage): ChatMessage {
  return {
    id: message.id,
    role: message.role,
    text: message.content || message.insights || "",
    charts: message.charts || [],
    sqlQuery: message.sql_query ?? null,
    sqlError: message.sql_error ?? null,
    intent: message.intent ?? undefined,
    insights: message.insights ?? null,
    isError: message.is_error,
    timestamp: message.created_at ?? undefined,
  };
}

export default function ChatShell({ sessionIdToLoad, resetSignal = 0, onSessionChange }: ChatShellProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([INITIAL_MESSAGE]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [streamingStatus, setStreamingStatus] = useState<string | null>(null);
  const [useStreaming, setUseStreaming] = useState(true);
  const [chartPref, setChartPref] = useState("auto");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [llmProvider, setLlmProvider] = useState("siliconflow");
  const [llmProviders, setLlmProviders] = useState<Record<string, {name: string; base_url: string; default_model: string}>>({});
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const resetSeenRef = useRef(resetSignal);

  // 构建历史记录（用于兼容旧请求；后端有 session_id 时会优先从数据库加载）
  const conversationHistory = useMemo((): HistoryItem[] => {
    return messages
      .filter((m) => m.id !== "init-1")
      .slice(-6) // 取最近 6 条（3 轮对话）
      .map((m) => ({
        role: m.role,
        query: m.role === "user" ? m.text : "",
        sql_query: m.sqlQuery ?? null,
        insights: m.insights ?? (m.role === "assistant" && !m.isError ? m.text : null),
      }));
  }, [messages]);

  useEffect(() => {
    let cancelled = false;

    async function loadHealth() {
      try {
        const response = await getHealth();
        if (!cancelled) {
          setHealth(response);
          setHealthError(null);
        }
      } catch (error) {
        if (!cancelled) {
          setHealth(null);
          setHealthError(normalizeApiError(error));
        }
      }
    }

    void loadHealth();
    return () => { cancelled = true; };
  }, []);

  // 加载 LLM 提供商设置
  useEffect(() => {
    let cancelled = false;
    getLLMSettings().then((data) => {
      if (!cancelled) {
        setLlmProvider(data.current.provider);
        setLlmProviders(data.providers);
      }
    }).catch(() => {});
    return () => { cancelled = true; };
  }, []);

  const resetConversation = useCallback(() => {
    abortRef.current?.abort();
    setMessages([INITIAL_MESSAGE]);
    setCurrentSessionId(null);
    setQuery("");
    setLoading(false);
    setStreamingStatus(null);
    onSessionChange?.(null);
  }, [onSessionChange]);

  useEffect(() => {
    if (resetSeenRef.current !== resetSignal) {
      resetSeenRef.current = resetSignal;
      resetConversation();
    }
  }, [resetConversation, resetSignal]);

  useEffect(() => {
    if (!sessionIdToLoad) return;
    let cancelled = false;

    async function loadSession() {
      setLoading(true);
      setStreamingStatus("正在加载历史对话...");
      try {
        const detail = await getChatSession(sessionIdToLoad!);
        if (cancelled) return;
        const loadedMessages = detail.messages.map(mapHistoryMessage);
        setMessages([INITIAL_MESSAGE, ...loadedMessages]);
        setCurrentSessionId(detail.session.id);
        onSessionChange?.(detail.session.id);
        setStreamingStatus(null);
      } catch (error) {
        if (!cancelled) {
          setStreamingStatus(null);
          setMessages([INITIAL_MESSAGE, buildErrorMessage(`加载历史对话失败: ${normalizeApiError(error)}`)]);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void loadSession();
    return () => { cancelled = true; };
  }, [onSessionChange, sessionIdToLoad]);

  const healthLabel = useMemo(() => {
    if (health) return `后端状态：${health.status} · v${health.version}`;
    if (healthError) return "后端状态：不可用";
    return "后端状态：检测中";
  }, [health, healthError]);

  // 添加消息到列表
  const addMessage = useCallback((msg: ChatMessage) => {
    setMessages((prev) => [...prev, msg]);
  }, []);

  // 处理流式事件
  const handleStreamEvent = useCallback((result: StreamEvent) => {
    if (result.type === "status") {
      setStreamingStatus(result.message || null);
    } else if (result.type === "result") {
      setStreamingStatus(null);
      if (result.session_id) {
        setCurrentSessionId(result.session_id);
        onSessionChange?.(result.session_id);
      }
      const msg: ChatMessage = {
        id: generateId(),
        role: "assistant",
        text: result.insights || result.message || "",
        charts: result.charts || [],
        sqlQuery: dataString(result.data, "sql_query"),
        sqlError: dataString(result.data, "sql_error"),
        intent: dataString(result.data, "intent") ?? undefined,
        insights: result.insights ?? null,
      };
      addMessage(msg);
      setLoading(false);
    } else if (result.type === "error") {
      setStreamingStatus(null);
      if (result.session_id) {
        setCurrentSessionId(result.session_id);
        onSessionChange?.(result.session_id);
      }
      addMessage(buildErrorMessage(result.message || "流式分析失败"));
      setLoading(false);
    }
  }, [addMessage, onSessionChange]);

  // 提交分析
  async function handleSubmit() {
    const userInput = query.trim();
    if (!userInput || loading) return;

    // 添加用户消息
    const userMsg: ChatMessage = { id: generateId(), role: "user", text: userInput };
    addMessage(userMsg);
    setQuery("");
    setLoading(true);

    const requestPayload: AnalyzeRequest = {
      query: userInput,
      context: "",
      history: conversationHistory,
      chart_preferences: chartPref,
      session_id: currentSessionId,
    };

    if (useStreaming) {
      // 流式模式
      setStreamingStatus("🔍 正在分析查询意图...");
      abortRef.current = streamAnalyze(
        requestPayload,
        handleStreamEvent,
        (error) => {
          setStreamingStatus(null);
          addMessage(buildErrorMessage(error));
          setLoading(false);
        },
      );
    } else {
      // 传统模式
      try {
        const result = await analyze(requestPayload);
        if (result.sessionId) {
          setCurrentSessionId(result.sessionId);
          onSessionChange?.(result.sessionId);
        }
        addMessage(
          result.ok
            ? buildAssistantMessage(result)
            : buildErrorMessage(result.message),
        );
      } catch (error) {
        addMessage(buildErrorMessage(normalizeApiError(error)));
      } finally {
        setLoading(false);
      }
    }
  }

  // 切换 LLM 提供商
  async function handleProviderChange(provider: string) {
    try {
      await updateLLMProvider(provider);
      setLlmProvider(provider);
      const providerName = llmProviders[provider]?.name || provider;
      addMessage({
        id: generateId(),
        role: "assistant",
        text: `✅ 已切换至 **${providerName}**，后续分析将使用新模型。`,
      });
    } catch (error) {
      addMessage(buildErrorMessage(`切换失败: ${normalizeApiError(error)}`));
    }
  }

  // 取消请求
  function handleCancel() {
    abortRef.current?.abort();
    setLoading(false);
    setStreamingStatus(null);
  }

  return (
    <section className="flex flex-col h-[calc(100vh-8rem)] max-w-5xl mx-auto w-full bg-white/80 backdrop-blur-xl shadow-xl shadow-slate-200/50 rounded-xl overflow-hidden border border-slate-200/60">
      {/* Header bar */}
      <div className="border-b border-slate-200/60 bg-white/70 backdrop-blur-md px-4 py-3 sm:px-6 flex items-center justify-between gap-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-800 flex items-center gap-2">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="text-blue-600"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/></svg>
            分析工作台
          </h2>
          <p className="text-xs text-slate-400 ml-6">自然语言提问 · 自动生成 SQL · 图表与业务洞察</p>
        </div>

        <div className="flex items-center gap-2">
          {/* API 提供商 */}
          <select
            value={llmProvider}
            onChange={(e) => handleProviderChange(e.target.value)}
            className="text-xs rounded-lg border border-slate-200 bg-slate-50/80 px-2.5 py-1.5 text-slate-600 focus:outline-none focus:ring-2 focus:ring-blue-400/50 max-w-[140px] transition-all hover:border-slate-300"
            title="API 提供商"
          >
            {Object.entries(llmProviders).map(([key, p]) => (
              <option key={key} value={key}>{p.name}</option>
            ))}
          </select>

          {/* 图表偏好 */}
          <select
            value={chartPref}
            onChange={(e) => setChartPref(e.target.value)}
            className="text-xs rounded-lg border border-slate-200 bg-slate-50/80 px-2.5 py-1.5 text-slate-600 focus:outline-none focus:ring-2 focus:ring-blue-400/50 transition-all hover:border-slate-300"
            title="图表偏好"
          >
            <option value="auto">自动图表</option>
            <option value="bar">柱状图优先</option>
            <option value="line">折线图优先</option>
            <option value="pie">饼图优先</option>
          </select>

          {/* 流式开关 */}
          <button
            onClick={() => setUseStreaming(!useStreaming)}
            className={`text-xs px-2.5 py-1.5 rounded-lg border transition-all ${
              useStreaming
                ? "bg-blue-50 border-blue-200 text-blue-600 shadow-sm"
                : "bg-slate-50 border-slate-200 text-slate-400 hover:text-slate-500"
            }`}
            title="流式输出"
          >
            SSE
          </button>

          {/* 后端状态 */}
          <div
            className={`shrink-0 rounded-full px-3 py-1 text-xs font-medium ${
              health ? "bg-emerald-50 text-emerald-700 border border-emerald-200/50" : healthError ? "bg-red-50 text-red-700 border border-red-200/50" : "bg-slate-100 text-slate-600 border border-slate-200/50"
            }`}
            title={healthError ?? undefined}
          >
            {healthLabel}
          </div>
        </div>
      </div>

      {/* 消息列表 */}
      <MessageList
        messages={messages}
        loading={loading}
        streamingStatus={streamingStatus}
      />

      {/* 输入区 */}
      <Composer
        query={query}
        loading={loading}
        onChange={setQuery}
        onSubmit={handleSubmit}
        onCancel={handleCancel}
      />
    </section>
  );
}
