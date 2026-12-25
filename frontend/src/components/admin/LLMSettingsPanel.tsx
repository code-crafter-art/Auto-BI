"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  RefreshCw,
  Save,
  SlidersHorizontal,
  Sparkles,
  Wifi,
} from "lucide-react";
import { getLLMSettings, testLLMSettings, updateLLMSettings } from "@/lib/api/client";
import type { LLMProviderInfo, LLMSettingsResponse, LLMTestResponse } from "@/lib/api/types";

export default function LLMSettingsPanel() {
  const [settingsData, setSettingsData] = useState<LLMSettingsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);

  const [provider, setProvider] = useState("siliconflow");
  const [baseUrl, setBaseUrl] = useState("https://api.siliconflow.cn/v1");
  const [modelName, setModelName] = useState("Pro/MiniMaxAI/MiniMax-M2.5");
  const [apiKey, setApiKey] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [temperature, setTemperature] = useState(0.1);
  const [persistToEnv, setPersistToEnv] = useState(true);

  const [advOpen, setAdvOpen] = useState(false);
  const [embBaseUrl, setEmbBaseUrl] = useState("");
  const [embModel, setEmbModel] = useState("BAAI/bge-m3");
  const [embApiKey, setEmbApiKey] = useState("");

  const [notice, setNotice] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [testResult, setTestResult] = useState<LLMTestResponse | null>(null);

  const fetchSettings = useCallback(async () => {
    setLoading(true);
    try {
      const data = await getLLMSettings();
      setSettingsData(data);
      setProvider(data.current.provider || "custom");
      setBaseUrl(data.current.base_url || "");
      setModelName(data.current.model || "");
      setTemperature(typeof data.current.temperature === "number" ? data.current.temperature : 0.1);
      setEmbBaseUrl(data.current.embedding_base_url || "");
      setEmbModel(data.current.embedding_model || "BAAI/bge-m3");
    } catch (err) {
      setNotice({ type: "error", text: err instanceof Error ? err.message : "读取 LLM 配置失败" });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void fetchSettings();
    }, 0);
    return () => window.clearTimeout(t);
  }, [fetchSettings]);

  const providers: Record<string, LLMProviderInfo> = settingsData?.providers || {};
  const activeProviderInfo = providers[provider];

  const selectProvider = (key: string) => {
    setProvider(key);
    setTestResult(null);
    setNotice(null);
    if (key !== "custom" && providers[key]) {
      setBaseUrl(providers[key].base_url);
      setModelName(providers[key].default_model);
    }
  };

  const buildPayload = () => ({
    provider,
    api_key: apiKey.trim() || undefined,
    base_url: baseUrl.trim(),
    model_name: modelName.trim(),
    temperature,
    embedding_api_key: embApiKey.trim() || undefined,
    embedding_base_url: embBaseUrl.trim() || undefined,
    embedding_model: embModel.trim() || undefined,
    persist_to_env: persistToEnv,
  });

  const handleTest = async () => {
    setTesting(true);
    setTestResult(null);
    setNotice(null);
    try {
      const res = await testLLMSettings(buildPayload());
      setTestResult(res);
    } catch (err) {
      setTestResult({
        ok: false,
        latency_ms: 0,
        message: err instanceof Error ? err.message : "测试请求失败",
      });
    } finally {
      setTesting(false);
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!baseUrl.trim() || !modelName.trim()) {
      setNotice({ type: "error", text: "Base URL 和模型名称不能为空" });
      return;
    }
    if (!settingsData?.current.has_key && !apiKey.trim()) {
      setNotice({ type: "error", text: "当前尚未保存密钥，请先填写 API Key" });
      return;
    }
    setSaving(true);
    setNotice(null);
    try {
      const res = await updateLLMSettings(buildPayload());
      setApiKey("");
      setEmbApiKey("");
      setNotice({ type: "success", text: res.message || "LLM 配置已保存并生效" });
      await fetchSettings();
    } catch (err) {
      setNotice({ type: "error", text: err instanceof Error ? err.message : "保存失败" });
    } finally {
      setSaving(false);
    }
  };

  const inputCls =
    "w-full rounded-xl border border-zinc-200 bg-white px-3.5 py-2 text-[13px] text-zinc-900 placeholder:text-zinc-400 transition-colors focus:border-blue-500/50 focus:outline-none focus:ring-2 focus:ring-blue-500/10";

  if (loading && !settingsData) {
    return (
      <div className="flex items-center justify-center rounded-2xl border border-zinc-200/85 bg-white py-20 text-zinc-400">
        <Loader2 size={18} className="mr-2 animate-spin" />
        <span className="text-[13px]">正在读取 LLM 配置...</span>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Live Status Banner */}
      <section className="overflow-hidden rounded-2xl border border-zinc-200/85 bg-white shadow-[0_2px_10px_-4px_rgba(15,23,42,0.06)]">
        <div className="grid grid-cols-1 divide-y divide-zinc-200/70 sm:grid-cols-2 sm:divide-x sm:divide-y-0 lg:grid-cols-4">
          <div className="p-4">
            <p className="text-[11px] font-medium text-zinc-500">当前状态</p>
            <div className="mt-1.5 flex items-center gap-2">
              <span
                className={`h-2 w-2 rounded-full ${
                  settingsData?.current.has_key ? "bg-emerald-500" : "bg-amber-400"
                }`}
              />
              <span className="text-[14px] font-semibold text-zinc-950">
                {settingsData?.current.has_key ? "已配置 Key" : "未配置 (Mock)"}
              </span>
            </div>
            <p className="mt-0.5 font-mono text-[10.5px] text-zinc-400">
              {settingsData?.current.key_preview || "请在下方填写密钥"}
            </p>
          </div>
          <div className="p-4">
            <p className="text-[11px] font-medium text-zinc-500">生效模型</p>
            <p className="mt-1.5 truncate font-mono text-[13px] font-semibold text-zinc-950" title={settingsData?.current.model}>
              {settingsData?.current.model || "—"}
            </p>
            <p className="mt-0.5 truncate font-mono text-[10.5px] text-zinc-400">
              provider: {settingsData?.current.provider || "custom"}
            </p>
          </div>
          <div className="p-4">
            <p className="text-[11px] font-medium text-zinc-500">接口地址</p>
            <p className="mt-1.5 truncate font-mono text-[12px] font-medium text-zinc-800" title={settingsData?.current.base_url}>
              {settingsData?.current.base_url || "—"}
            </p>
            <p className="mt-0.5 font-mono text-[10.5px] text-zinc-400">
              temp: {settingsData?.current.temperature ?? 0.1}
            </p>
          </div>
          <div className="flex items-center justify-between gap-2 p-4">
            <div className="min-w-0">
              <p className="text-[11px] font-medium text-zinc-500">独立 Embedding</p>
              <p className="mt-1.5 truncate font-mono text-[12.5px] font-semibold text-zinc-950">
                {settingsData?.current.has_embedding_key ? settingsData.current.embedding_model : "跟随主配置/BM25"}
              </p>
              <p className="mt-0.5 font-mono text-[10.5px] text-zinc-400">
                {settingsData?.current.embedding_key_preview || "未单独覆盖"}
              </p>
            </div>
            <button
              type="button"
              onClick={() => void fetchSettings()}
              className="rounded-lg border border-zinc-200 p-2 text-zinc-500 transition-colors hover:bg-zinc-50 hover:text-zinc-900"
              title="刷新配置"
            >
              <RefreshCw size={13.5} className={loading ? "animate-spin" : ""} />
            </button>
          </div>
        </div>
      </section>

      {/* Main Config Form */}
      <form
        onSubmit={handleSave}
        className="overflow-hidden rounded-2xl border border-zinc-200/85 bg-white shadow-[0_2px_10px_-4px_rgba(15,23,42,0.06)]"
      >
        <div className="flex items-center justify-between border-b border-zinc-200/75 bg-[#fafbfc] px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-zinc-950 via-zinc-900 to-blue-950 text-white shadow-sm">
              <Sparkles size={14} />
            </div>
            <div>
              <h2 className="text-[14px] font-semibold text-zinc-950">LLM 提供商与 API 密钥</h2>
              <p className="text-[11.5px] text-zinc-400">支持 OpenAI 兼容协议，密钥仅保存在服务端且脱敏回显</p>
            </div>
          </div>
        </div>

        <div className="space-y-5 p-6">
          {/* Provider Quick-Select Grid */}
          <div className="space-y-2">
            <label className="text-[11.5px] font-medium text-zinc-600">选择提供商预设</label>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {Object.entries(providers).map(([key, info]) => {
                const active = provider === key;
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => selectProvider(key)}
                    className={`rounded-xl border px-3 py-2.5 text-left transition-all ${
                      active
                        ? "border-blue-500/60 bg-blue-50/50 shadow-[0_1px_3px_rgba(37,99,235,0.12)] ring-1 ring-blue-500/20"
                        : "border-zinc-200 bg-white hover:border-zinc-300 hover:bg-zinc-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className={`truncate text-[12px] font-semibold ${active ? "text-blue-900" : "text-zinc-900"}`}>
                        {info.name.split(" ")[0]}
                      </span>
                      {active && <Check size={12} className="shrink-0 text-blue-600" />}
                    </div>
                    <p className="mt-0.5 truncate font-mono text-[10px] text-zinc-400">{info.default_model}</p>
                  </button>
                );
              })}
              <button
                type="button"
                onClick={() => selectProvider("custom")}
                className={`rounded-xl border px-3 py-2.5 text-left transition-all ${
                  provider === "custom"
                    ? "border-blue-500/60 bg-blue-50/50 shadow-[0_1px_3px_rgba(37,99,235,0.12)] ring-1 ring-blue-500/20"
                    : "border-zinc-200 bg-white hover:border-zinc-300 hover:bg-zinc-50"
                }`}
              >
                <div className="flex items-center justify-between gap-1">
                  <span className={`text-[12px] font-semibold ${provider === "custom" ? "text-blue-900" : "text-zinc-900"}`}>
                    自定义兼容
                  </span>
                  {provider === "custom" && <Check size={12} className="text-blue-600" />}
                </div>
                <p className="mt-0.5 font-mono text-[10px] text-zinc-400">OpenAI / Ollama / vLLM</p>
              </button>
            </div>
          </div>

          {/* API Key */}
          <div className="space-y-1.5">
            <label htmlFor="llm-api-key" className="flex items-center gap-1.5 text-[11.5px] font-medium text-zinc-600">
              <KeyRound size={12.5} className="text-zinc-400" />
              API Key
              {settingsData?.current.has_key && (
                <span className="ml-1 rounded bg-emerald-50 px-1.5 py-0.5 font-mono text-[10px] text-emerald-700">
                  已存 {settingsData.current.key_preview}
                </span>
              )}
            </label>
            <div className="relative">
              <input
                id="llm-api-key"
                type={showKey ? "text" : "password"}
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={
                  settingsData?.current.has_key
                    ? "留空则保留当前已保存密钥，如需更换请粘贴新 Key"
                    : "粘贴你的 sk-... API Key"
                }
                autoComplete="off"
                className={`${inputCls} pr-10 font-mono`}
              />
              <button
                type="button"
                onClick={() => setShowKey((v) => !v)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
                title={showKey ? "隐藏" : "显示"}
              >
                {showKey ? <EyeOff size={14} /> : <Eye size={14} />}
              </button>
            </div>
          </div>

          {/* Base URL + Model Name */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label htmlFor="llm-base-url" className="text-[11.5px] font-medium text-zinc-600">
                Base URL
              </label>
              <input
                id="llm-base-url"
                type="text"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                placeholder="https://api.deepseek.com/v1"
                className={`${inputCls} font-mono`}
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="llm-model-name" className="text-[11.5px] font-medium text-zinc-600">
                模型名称
              </label>
              <input
                id="llm-model-name"
                type="text"
                value={modelName}
                onChange={(e) => setModelName(e.target.value)}
                placeholder="deepseek-chat"
                className={`${inputCls} font-mono`}
              />
              {activeProviderInfo?.models && activeProviderInfo.models.length > 0 && (
                <div className="flex flex-wrap gap-1 pt-0.5">
                  {activeProviderInfo.models.map((m) => (
                    <button
                      key={m}
                      type="button"
                      onClick={() => setModelName(m)}
                      className={`rounded-md border px-1.5 py-0.5 font-mono text-[10px] transition-colors ${
                        modelName === m
                          ? "border-blue-300 bg-blue-50 text-blue-700"
                          : "border-zinc-200 bg-zinc-50 text-zinc-500 hover:text-zinc-900"
                      }`}
                    >
                      {m}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Temperature Slider */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-[11.5px]">
              <label htmlFor="llm-temp" className="flex items-center gap-1.5 font-medium text-zinc-600">
                <SlidersHorizontal size={12.5} className="text-zinc-400" /> 采样温度 (Temperature)
              </label>
              <span className="font-mono text-[11.5px] font-medium tabular-nums text-zinc-900">
                {temperature.toFixed(1)}
              </span>
            </div>
            <input
              id="llm-temp"
              type="range"
              min="0"
              max="1.5"
              step="0.1"
              value={temperature}
              onChange={(e) => setTemperature(parseFloat(e.target.value))}
              className="h-1.5 w-full cursor-pointer appearance-none rounded-lg bg-zinc-200 accent-blue-600"
            />
            <p className="text-[10.5px] text-zinc-400">SQL 生成建议保持 0.0–0.2 以提升稳定性。</p>
          </div>

          {/* Collapsible Advanced Embedding Section */}
          <div className="rounded-xl border border-zinc-200/80 bg-[#fafafa]">
            <button
              type="button"
              onClick={() => setAdvOpen((v) => !v)}
              className="flex w-full items-center justify-between px-4 py-3 text-[12px] font-medium text-zinc-700"
            >
              <span>高级：独立 Embedding 向量检索配置（可选）</span>
              {advOpen ? <ChevronDown size={14} className="text-zinc-400" /> : <ChevronRight size={14} className="text-zinc-400" />}
            </button>
            {advOpen && (
              <div className="grid grid-cols-1 gap-3 border-t border-zinc-200/70 p-4 sm:grid-cols-3">
                <div className="space-y-1">
                  <label className="text-[11px] font-medium text-zinc-500">Embedding Key</label>
                  <input
                    type="password"
                    value={embApiKey}
                    onChange={(e) => setEmbApiKey(e.target.value)}
                    placeholder={settingsData?.current.has_embedding_key ? "留空保留现有" : "可选"}
                    className={`${inputCls} font-mono text-[12px]`}
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-[11px] font-medium text-zinc-500">Embedding Base URL</label>
                  <input
                    type="text"
                    value={embBaseUrl}
                    onChange={(e) => setEmbBaseUrl(e.target.value)}
                    placeholder="https://api.siliconflow.cn/v1"
                    className={`${inputCls} font-mono text-[12px]`}
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-[11px] font-medium text-zinc-500">Embedding 模型</label>
                  <input
                    type="text"
                    value={embModel}
                    onChange={(e) => setEmbModel(e.target.value)}
                    placeholder="BAAI/bge-m3"
                    className={`${inputCls} font-mono text-[12px]`}
                  />
                </div>
              </div>
            )}
          </div>

          {/* Persist Checkbox */}
          <label className="flex cursor-pointer items-center gap-2 text-[12.5px] text-zinc-700">
            <input
              type="checkbox"
              checked={persistToEnv}
              onChange={(e) => setPersistToEnv(e.target.checked)}
              className="h-4 w-4 rounded border-zinc-300 accent-zinc-950"
            />
            <span>持久化写入服务端 <code className="rounded bg-zinc-100 px-1 py-0.5 font-mono text-[11px]">backend/.env</code>（重启服务后依然生效）</span>
          </label>

          {/* Test / Save Feedback */}
          {testResult && (
            <div
              className={`flex items-start gap-2 rounded-xl border px-4 py-3 text-[12.5px] animate-fade-in ${
                testResult.ok
                  ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                  : "border-rose-200 bg-rose-50 text-rose-700"
              }`}
            >
              {testResult.ok ? (
                <CheckCircle2 size={15} className="mt-0.5 shrink-0 text-emerald-600" />
              ) : (
                <AlertCircle size={15} className="mt-0.5 shrink-0 text-rose-600" />
              )}
              <div className="min-w-0 flex-1 break-words">
                <p className="font-medium">{testResult.message}</p>
              </div>
            </div>
          )}

          {notice && (
            <div
              className={`flex items-center gap-2 rounded-xl border px-4 py-3 text-[12.5px] animate-fade-in ${
                notice.type === "success"
                  ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                  : "border-rose-200 bg-rose-50 text-rose-700"
              }`}
            >
              {notice.type === "success" ? <CheckCircle2 size={15} /> : <AlertCircle size={15} />}
              <span>{notice.text}</span>
            </div>
          )}
        </div>

        {/* Action Footer */}
        <div className="flex flex-wrap items-center justify-end gap-2.5 border-t border-zinc-200/75 bg-[#fafbfc] px-6 py-4">
          <button
            type="button"
            disabled={testing || saving}
            onClick={() => void handleTest()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-200 bg-white px-4 py-2 text-[12.5px] font-medium text-zinc-700 shadow-sm transition-colors hover:bg-zinc-50 hover:text-zinc-950 disabled:opacity-50"
          >
            {testing ? <Loader2 size={13.5} className="animate-spin" /> : <Wifi size={13.5} className="text-blue-600" />}
            测试连接
          </button>
          <button
            type="submit"
            disabled={saving || testing}
            className="inline-flex items-center gap-1.5 rounded-xl bg-zinc-950 px-5 py-2 text-[12.5px] font-medium text-white shadow-sm transition-colors hover:bg-zinc-800 disabled:opacity-60"
          >
            {saving ? <Loader2 size={13.5} className="animate-spin" /> : <Save size={13.5} />}
            保存并立即生效
          </button>
        </div>
      </form>
    </div>
  );
}
