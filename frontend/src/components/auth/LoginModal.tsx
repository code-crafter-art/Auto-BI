"use client";
import React, { useState } from 'react';
import { ArrowRight, CheckCircle2, Database, KeyRound, Loader2, LockKeyhole, ShieldCheck, UserRound, X } from 'lucide-react';
import { useAuth } from '@/lib/contexts/AuthContext';
import { getApiBaseUrl } from '@/lib/config';

interface LoginModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export default function LoginModal({ isOpen, onClose }: LoginModalProps) {
  const [isLogin, setIsLogin] = useState(true);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const { login } = useAuth();

  if (!isOpen) return null;

  const isSuccessMessage = error.includes('成功');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      const endpoint = isLogin ? '/api/auth/login' : '/api/auth/register';
      const baseUrl = getApiBaseUrl();
      const res = await fetch(`${baseUrl}${endpoint}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: username.trim(), password })
      });

      const data = await res.json();

      if (!res.ok) {
        throw new Error(data.detail || data.message || '操作失败');
      }

      if (isLogin) {
        const meRes = await fetch(`${baseUrl}/api/auth/me`, {
          headers: { 'Authorization': `Bearer ${data.access_token}` }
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
          role: userData.role || 'user',
          is_active: userData.is_active !== false,
          created_at: userData.created_at || '',
        });
        onClose();
      } else {
        setIsLogin(true);
        setError('注册成功，请登录');
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : '操作失败');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[100] flex items-end justify-center overflow-y-auto bg-[#1e2330]/35 p-3 backdrop-blur-sm sm:items-center sm:p-4">
      <div className="relative max-h-[94svh] w-full max-w-4xl overflow-y-auto rounded-[1.5rem] border border-[#d8dde7] bg-white shadow-[0_28px_90px_rgba(30,35,48,0.22)] sm:rounded-[2rem]">
        <button
          type="button"
          onClick={onClose}
          className="absolute right-4 top-4 z-20 rounded-full border border-[#e2e6ed] bg-white p-2 text-[#5b6478] shadow-sm transition-colors hover:bg-[#f8fafc] hover:text-[#1e2330] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7c3aed] focus-visible:ring-offset-2"
          aria-label="关闭登录弹窗"
        >
          <X size={18} />
        </button>

        <div className="relative z-10 grid grid-cols-1 lg:min-h-[520px] lg:grid-cols-[0.92fr_1.08fr]">
          <aside className="hidden border-r border-[#e2e6ed] bg-[#f8fafc] p-8 text-[#1e2330] lg:flex lg:flex-col lg:justify-between">
            <div>
              <div className="flex items-center gap-3">
                <span className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[#ede9fe] text-[#7c3aed] shadow-sm">
                  <Database size={20} />
                </span>
                <div>
                  <p className="text-base font-bold leading-none">Auto-BI</p>
                  <p className="mt-1 text-xs text-[#5b6478]">数据分析账号</p>
                </div>
              </div>

              <h2 className="mt-10 max-w-sm text-4xl font-black leading-tight tracking-[-0.04em]">
                确认身份后，再选择分析模式。
              </h2>
              <p className="mt-4 max-w-sm text-sm leading-7 text-[#5b6478]">
                登录完成后，可继续选择新版工作区或经典对话模式。
              </p>
            </div>

            <div className="space-y-3">
              {[
                '个人文件空间隔离',
                '分析结果归档到账号',
                '登录后选择分析模式',
              ].map((item) => (
                <div key={item} className="flex items-center gap-2 rounded-2xl border border-[#e2e6ed] bg-white px-3 py-2 text-sm text-[#1e2330] shadow-sm">
                  <CheckCircle2 size={15} className="text-emerald-600" />
                  {item}
                </div>
              ))}
            </div>
          </aside>

          <section className="bg-white p-6 text-[#1e2330] sm:p-8 lg:p-10">
            <div className="mb-7 pr-12 lg:pr-0">
              <div className="inline-flex items-center gap-2 rounded-full bg-[#ede9fe] px-3 py-1 text-xs font-bold text-[#6d28d9]">
                <ShieldCheck size={13} />
                安全登录
              </div>
              <h2 className="mt-4 text-3xl font-black tracking-[-0.035em] text-[#1e2330]">
                {isLogin ? '欢迎回来' : '创建分析账号'}
              </h2>
              <p className="mt-2 max-w-md text-sm leading-6 text-[#5b6478]">
                {isLogin
                  ? '登录后选择新版工作区或经典对话模式。'
                  : '创建账号后即可登录，后续分析文件和生成结果会归档到你的账号。'}
              </p>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              {error && (
                <div className={`rounded-2xl border px-4 py-3 text-sm font-medium ${isSuccessMessage ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : 'border-red-200 bg-red-50 text-red-700'}`}>
                  {error}
                </div>
              )}

              <div className="space-y-1.5">
                <label htmlFor="login-username" className="text-sm font-semibold text-[#1e2330]">用户名</label>
                <div className="flex items-center gap-2 rounded-2xl border border-[#d8dde7] bg-[#f8fafc] px-3 py-2.5 transition-colors focus-within:border-[#7c3aed] focus-within:bg-white focus-within:ring-2 focus-within:ring-[#ede9fe]">
                  <UserRound size={17} className="text-[#5b6478]" />
                  <input
                    id="login-username"
                    type="text"
                    required
                    value={username}
                    onChange={e => setUsername(e.target.value)}
                    className="min-w-0 flex-1 bg-transparent text-sm font-medium text-[#1e2330] placeholder:text-[#5b6478] focus:outline-none"
                    placeholder="输入用户名"
                    autoComplete="username"
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <label htmlFor="login-password" className="text-sm font-semibold text-[#1e2330]">密码</label>
                <div className="flex items-center gap-2 rounded-2xl border border-[#d8dde7] bg-[#f8fafc] px-3 py-2.5 transition-colors focus-within:border-[#7c3aed] focus-within:bg-white focus-within:ring-2 focus-within:ring-[#ede9fe]">
                  <KeyRound size={17} className="text-[#5b6478]" />
                  <input
                    id="login-password"
                    type="password"
                    required
                    value={password}
                    onChange={e => setPassword(e.target.value)}
                    className="min-w-0 flex-1 bg-transparent text-sm font-medium text-[#1e2330] placeholder:text-[#5b6478] focus:outline-none"
                    placeholder="输入密码"
                    autoComplete={isLogin ? 'current-password' : 'new-password'}
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="group flex w-full items-center justify-center gap-2 rounded-2xl bg-[#7c3aed] px-4 py-3 text-sm font-bold text-white shadow-[0_16px_35px_rgba(124,58,237,0.28)] transition-colors hover:bg-[#6d28d9] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7c3aed] focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:bg-[#b8a6ef]"
              >
                {loading ? <Loader2 size={18} className="animate-spin" /> : <LockKeyhole size={17} />}
                {isLogin ? '登录' : '创建账号'}
                {!loading && <ArrowRight size={16} className="transition-transform group-hover:translate-x-0.5" />}
              </button>
            </form>

            <div className="mt-6 rounded-2xl border border-[#e2e6ed] bg-[#f8fafc] px-4 py-3 text-center">
              <p className="text-sm text-[#5b6478]">
                {isLogin ? '还没有账号？' : '已有账号？'}
                <button
                  type="button"
                  onClick={() => { setIsLogin(!isLogin); setError(''); }}
                  className="ml-1 font-bold text-[#6d28d9] transition-colors hover:text-[#5b21b6] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7c3aed] focus-visible:ring-offset-2"
                >
                  {isLogin ? '创建一个账号' : '返回登录'}
                </button>
              </p>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
