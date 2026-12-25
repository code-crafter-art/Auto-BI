"use client";

import React, { useEffect, useRef, useState } from "react";
import { ArrowRight, KeyRound, Loader2, UserRound, X } from "lucide-react";
import { useAuth } from "@/lib/contexts/AuthContext";
import { getApiBaseUrl } from "@/lib/config";

interface LoginModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export default function LoginModal({ isOpen, onClose }: LoginModalProps) {
  const [isLogin, setIsLogin] = useState(true);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const { login } = useAuth();
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  });

  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onCloseRef.current();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen]);

  if (!isOpen) return null;

  const isSuccessMessage = error.includes("成功");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);

    try {
      const endpoint = isLogin ? "/api/auth/login" : "/api/auth/register";
      const baseUrl = getApiBaseUrl();
      const res = await fetch(`${baseUrl}${endpoint}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: username.trim(), password }),
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || data.message || "操作失败");

      if (isLogin) {
        const meRes = await fetch(`${baseUrl}/api/auth/me`, {
          headers: { Authorization: `Bearer ${data.access_token}` },
        });
        const userData = await meRes.json();
        login(data.access_token, {
          id: userData.id,
          username: userData.username,
          nickname: userData.nickname,
          email: userData.email || null,
          phone: userData.phone || null,
          avatar_url: userData.avatar_url,
          bio: userData.bio || null,
          role: userData.role || "user",
          is_active: userData.is_active !== false,
          created_at: userData.created_at || "",
        });
        onClose();
      } else {
        setIsLogin(true);
        setError("注册成功，请登录");
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "操作失败");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-950/35 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="bezel-outer relative w-full max-w-[416px] animate-fade-in-up rounded-[20px] p-1.5"
        onClick={(e) => e.stopPropagation()}
      >
      <div className="bezel-inner relative overflow-hidden rounded-[15px] bg-white p-7">
        <div className="pointer-events-none absolute inset-x-0 top-0 h-28 bg-gradient-to-b from-blue-50/70 via-sky-50/20 to-transparent" />
        <button
          type="button"
          onClick={onClose}
          className="absolute right-4 top-4 z-10 rounded-lg p-1.5 text-zinc-400 transition-colors hover:bg-zinc-100 hover:text-zinc-700"
          aria-label="关闭登录弹窗"
        >
          <X size={16} />
        </button>

        <div className="relative mb-6">
          <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-zinc-950 via-zinc-900 to-blue-950 text-white shadow-[0_6px_16px_-4px_rgba(37,99,235,0.45)] ring-1 ring-white/20">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
              <path d="M4 18V9" strokeLinecap="round" />
              <path d="M10 18V5" strokeLinecap="round" />
              <path d="M16 18v-6" strokeLinecap="round" />
              <path d="M22 18V7" strokeLinecap="round" />
            </svg>
          </div>
          <h2 className="text-xl font-semibold tracking-tight text-zinc-950">
            {isLogin ? "登录 Auto-BI" : "创建分析账号"}
          </h2>
          <p className="mt-1 text-[13px] text-zinc-500">
            {isLogin ? "继续你的数仓查询与文件分析会话。" : "每位用户拥有独立隔离的文件空间与会话历史。"}
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3.5">
          {error && (
            <div
              className={`rounded-lg border px-3 py-2 text-[12.5px] ${
                isSuccessMessage
                  ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                  : "border-rose-200 bg-rose-50 text-rose-700"
              }`}
            >
              {error}
            </div>
          )}

          <div>
            <label htmlFor="login-username" className="mb-1.5 block text-[12px] font-medium text-zinc-700">
              用户名
            </label>
            <div className="flex items-center gap-2 rounded-lg border border-zinc-200 bg-white px-3 py-2 transition-colors focus-within:border-zinc-900 focus-within:ring-2 focus-within:ring-zinc-900/10">
              <UserRound size={15} className="text-zinc-400" />
              <input
                id="login-username"
                type="text"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="min-w-0 flex-1 bg-transparent text-[13.5px] text-zinc-900 placeholder:text-zinc-400 focus:outline-none"
                placeholder="输入用户名"
                autoComplete="username"
              />
            </div>
          </div>

          <div>
            <label htmlFor="login-password" className="mb-1.5 block text-[12px] font-medium text-zinc-700">
              密码
            </label>
            <div className="flex items-center gap-2 rounded-lg border border-zinc-200 bg-white px-3 py-2 transition-colors focus-within:border-zinc-900 focus-within:ring-2 focus-within:ring-zinc-900/10">
              <KeyRound size={15} className="text-zinc-400" />
              <input
                id="login-password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="min-w-0 flex-1 bg-transparent text-[13.5px] text-zinc-900 placeholder:text-zinc-400 focus:outline-none"
                placeholder="输入密码（至少 6 位）"
                autoComplete={isLogin ? "current-password" : "new-password"}
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="mt-2 flex w-full items-center justify-center gap-2 rounded-lg bg-zinc-950 px-4 py-2.5 text-[13.5px] font-medium text-white transition-colors hover:bg-zinc-800 disabled:opacity-50"
          >
            {loading ? <Loader2 size={15} className="animate-spin" /> : null}
            {isLogin ? "登录" : "创建账号"}
            {!loading && <ArrowRight size={14} />}
          </button>
        </form>

        <p className="mt-5 text-center text-[12.5px] text-zinc-500">
          {isLogin ? "还没有账号？" : "已有账号？"}
          <button
            type="button"
            onClick={() => {
              setIsLogin(!isLogin);
              setError("");
            }}
            className="ml-1 font-medium text-blue-600 underline underline-offset-4 hover:text-blue-700"
          >
            {isLogin ? "注册新账号" : "返回登录"}
          </button>
        </p>
      </div>
      </div>
    </div>
  );
}
