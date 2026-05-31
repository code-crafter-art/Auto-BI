"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import Composer from "@/components/chat/Composer";
import MessageList from "@/components/chat/MessageList";
import { analyze, getHealth, getLLMSettings, streamAnalyze, updateLLMProvider } from "@/lib/api/client";
import { generateId } from "@/lib/config";
import {
  buildAssistantMessage,
  buildErrorMessage,
  normalizeApiError,
} from "@/lib/api/normalize";
import type { ChatMessage, HealthResponse, HistoryItem } from "@/lib/api/types";
import { saveConversation } from "@/components/chat/HistoryDialog";

const INITIAL_MESSAGE: ChatMessage = {
  id: "init-1",
  role: "assistant",
  text:
    "你好！我是您的智能数据业务代表。\n您可以问我例如：\n- 找出客单价最高的前 5 个客户所在城市？\n- 圣保罗州各大区客户的购买单量排序图表，只取前 5 名。\n- 分析各州的准时送达率分布？",
};

export default function ChatShell() {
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
  const abortRef = useRef<AbortController | null>(null);

  // 构建历史记录（用于多轮对话）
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

  const healthLabel = useMemo(() => {
    if (health) return `后端状态：${health.status} · v${health.version}`;
    if (healthError) return "后端状态：不可用";
    return "后端状态：检测中";
  }, [health, healthError]);

  // 自动保存对话到 localStorage
  useEffect(() => {
    const lastMsg = messages[messages.length - 1];
    if (lastMsg && lastMsg.role === "assistant" && !lastMsg.isError && messages.length > 2) {
      saveConversation(messages.map((m) => ({ role: m.role, text: m.text })));
    }
  }, [messages]);

  // 添加消息到列表
  const addMessage = useCallback((msg: ChatMessage) => {
    setMessages((prev) => [...prev, msg]);
  }, []);

  // 更新最后一条 assistant 消息（流式渐进）
  const updateLastAssistantMessage = useCallback((updates: Partial<ChatMessage>) => {
    setMessages((prev) => {
      const idx = prev.length - 1;
      if (idx < 0 || prev[idx].role !== "assistant") return prev;
      const updated = { ...prev[idx], ...updates };
      return [...prev.slice(0, idx), updated];
    });
  }, []);

  // 处理流式事件
  const handleStreamEvent = useCallback((result: any) => {
    if (result.type === "status") {
      setStreamingStatus(result.message || null);
    } else if (result.type === "result") {
      setStreamingStatus(null);
      const msg: ChatMessage = {
        id: generateId(),
        role: "assistant",
        text: result.insights || result.message || "",
        charts: result.charts || [],
        sqlQuery: result.data?.sql_query ?? null,
        sqlError: result.data?.sql_error ?? null,
        intent: result.data?.intent,
        insights: result.insights ?? null,
      };
      addMessage(msg);
      setLoading(false);
    } else if (result.type === "error") {
      setStreamingStatus(null);
      addMessage(buildErrorMessage(result.message || "流式分析失败"));
      setLoading(false);
    }
  }, [addMessage]);

  // 提交分析
  async function handleSubmit() {
    const userInput = query.trim();
    if (!userInput || loading) return;

    // 添加用户消息
    const userMsg: ChatMessage = { id: generateId(), role: "user", text: userInput };
    addMessage(userMsg);
    setQuery("");
    setLoading(true);

    const requestPayload = {
      query: userInput,
      context: "",
      history: conversationHistory,
      chart_preferences: chartPref,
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
