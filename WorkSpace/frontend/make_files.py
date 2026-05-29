import os

def ensure_dir(filepath):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)

def write_file(filepath, content):
    ensure_dir(filepath)
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content.strip() + '\n')

# 1. AuthContext.tsx
write_file('src/lib/contexts/AuthContext.tsx', '''
"use client";
import React, { createContext, useContext, useState, useEffect } from 'react';

interface User {
  username: string;
}

interface AuthContextType {
  user: User | null;
  token: string | null;
  login: (token: string, username: string) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);

  useEffect(() => {
    const storedToken = localStorage.getItem('autobi_token');
    const storedUsername = localStorage.getItem('autobi_username');
    if (storedToken && storedUsername) {
      setToken(storedToken);
      setUser({ username: storedUsername });
    }
  }, []);

  const login = (newToken: string, username: string) => {
    setToken(newToken);
    setUser({ username });
    localStorage.setItem('autobi_token', newToken);
    localStorage.setItem('autobi_username', username);
  };

  const logout = () => {
    setToken(null);
    setUser(null);
    localStorage.removeItem('autobi_token');
    localStorage.removeItem('autobi_username');
  };

  return (
    <AuthContext.Provider value={{ user, token, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
''')

# 2. LoginModal.tsx
write_file('src/components/auth/LoginModal.tsx', '''
"use client";
import React, { useState } from 'react';
import { X, Loader2 } from 'lucide-react';
import { useAuth } from '@/lib/contexts/AuthContext';
import { getApiBaseUrl } from '@/lib/api/normalize';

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
        body: JSON.stringify({ username, password })
      });

      const data = await res.json();

      if (!res.ok) {
        throw new Error(data.detail || data.message || '操作失败');
      }

      if (isLogin) {
        login(data.access_token, username);
        onClose();
      } else {
        setIsLogin(true);
        setError('注册成功，请登录');
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-900/50 backdrop-blur-sm p-4">
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-md overflow-hidden animate-in fade-in zoom-in-95 duration-200">
        <div className="flex items-center justify-between p-6 border-b border-slate-100">
          <h2 className="text-xl font-bold text-slate-800">{isLogin ? '欢迎回来' : '创建账号'}</h2>
          <button onClick={onClose} className="p-2 text-slate-400 hover:text-slate-600 hover:bg-slate-100 rounded-full transition-colors">
            <X size={20} />
          </button>
        </div>
        
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {error && (
            <div className={`p-3 rounded-lg text-sm ${error.includes('成功') ? 'bg-green-50 text-green-600' : 'bg-red-50 text-red-600'}`}>
              {error}
            </div>
          )}
          
          <div className="space-y-1.5">
            <label className="text-sm font-medium text-slate-700">用户名</label>
            <input 
              type="text" 
              required
              value={username}
              onChange={e => setUsername(e.target.value)}
              className="w-full px-4 py-2.5 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all"
              placeholder="请输入用户名" 
            />
          </div>
          
          <div className="space-y-1.5">
            <label className="text-sm font-medium text-slate-700">密码</label>
            <input 
              type="password" 
              required
              value={password}
              onChange={e => setPassword(e.target.value)}
              className="w-full px-4 py-2.5 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all"
              placeholder="请输入密码" 
            />
          </div>

          <button 
            type="submit" 
            disabled={loading}
            className="w-full pt-2"
          >
            <div className="w-full bg-blue-600 hover:bg-blue-700 text-white font-medium py-2.5 rounded-lg transition-colors flex items-center justify-center gap-2 disabled:opacity-70 disabled:cursor-not-allowed">
              {loading && <Loader2 size={18} className="animate-spin" />}
              {isLogin ? '登录' : '注册账号'}
            </div>
          </button>
        </form>

        <div className="px-6 py-4 bg-slate-50 border-t border-slate-100 text-center">
          <p className="text-sm text-slate-500">
            {isLogin ? '还没有账号？' : '已有账号？'}
            <button 
              type="button"
              onClick={() => {setIsLogin(!isLogin); setError('');}}
              className="text-blue-600 hover:text-blue-700 font-medium ml-1"
            >
              {isLogin ? '立即注册' : '去登录'}
            </button>
          </p>
        </div>
      </div>
    </div>
  );
}
''')

# 3. Header.tsx
write_file('src/components/layout/Header.tsx', '''
"use client";
import React, { useState } from 'react';
import { User, LogOut, Settings } from 'lucide-react';
import { useAuth } from '@/lib/contexts/AuthContext';
import LoginModal from '@/components/auth/LoginModal';

export default function Header() {
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [isLoginModalOpen, setIsLoginModalOpen] = useState(false);
  const { user, logout } = useAuth();
  const isLoggedIn = !!user;

  return (
    <>
      <header className="h-16 border-b border-slate-200 bg-white px-4 md:px-8 flex items-center justify-between sticky top-0 z-40 shadow-sm shrink-0">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center text-white font-bold">
            BI
          </div>
          <span className="font-semibold text-slate-800 text-lg tracking-tight">Auto-BI Workspace</span>
        </div>

        <div className="flex items-center gap-4">
          {isLoggedIn ? (
            <div className="relative">
              <button 
                onClick={() => setIsMenuOpen(!isMenuOpen)}
                className="flex items-center gap-2 pr-4 pl-2 py-1.5 hover:bg-slate-50 border border-slate-100 rounded-full transition-colors group"
              >
                <div className="w-7 h-7 bg-indigo-100 text-indigo-600 rounded-full flex items-center justify-center font-bold">
                  <User size={14} />
                </div>
                <span className="text-sm font-medium text-slate-700 group-hover:text-slate-900">{user.username}</span>
              </button>

              {isMenuOpen && (
                <div className="absolute right-0 mt-2 w-48 bg-white rounded-xl shadow-lg border border-slate-100 py-1 overflow-hidden">
                  <div className="px-4 py-2 border-b border-slate-50 mb-1">
                    <p className="text-xs text-slate-500 font-medium">当前登录账号</p>
                    <p className="text-sm text-slate-800 font-bold truncate">{user.username}</p>
                  </div>
                  <button className="w-full px-4 py-2.5 text-left text-sm text-slate-700 hover:bg-slate-50 flex items-center gap-2 transition-colors">
                    <Settings size={16} className="text-slate-400" />
                    个人设置
                  </button>
                  <div className="h-px bg-slate-100 my-1"></div>
                  <button 
                    onClick={() => {
                        logout();
                        setIsMenuOpen(false);
                    }}
                    className="w-full px-4 py-2.5 text-left text-sm text-red-600 hover:bg-red-50 flex items-center gap-2 transition-colors"
                  >
                    <LogOut size={16} className="text-red-400" />
                    退出登录
                  </button>
                </div>
              )}
            </div>
          ) : (
            <button 
              onClick={() => setIsLoginModalOpen(true)}
              className="text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 px-5 py-2 rounded-full transition-all shadow-sm hover:shadow active:scale-95"
            >
              注册 / 登录
            </button>
          )}
        </div>
      </header>

      <LoginModal 
        isOpen={isLoginModalOpen} 
        onClose={() => setIsLoginModalOpen(false)} 
      />
    </>
  );
}
''')

# 4. page.tsx
write_file('src/app/page.tsx', '''
import ChatShell from "@/components/chat/ChatShell";
import Header from "@/components/layout/Header";

export default function Home() {
  return (
    <div className="flex h-screen overflow-hidden bg-slate-50">
      {/* 
        This is the main area. If you want a sidebar later, 
        you can drop <Sidebar /> here before <main>.
      */}
      <main className="flex-1 flex flex-col relative w-full h-full min-w-0">
        <Header />
        
        <div className="flex-1 overflow-y-auto">
          <div className="z-10 w-full max-w-5xl mx-auto font-sans text-sm p-4 md:px-8 md:pt-8 md:pb-4">
            <h1 className="flex items-center justify-center gap-3 text-2xl md:text-3xl font-extrabold tracking-tight text-slate-800 sm:justify-start">
              <span className="block rounded-lg bg-blue-600 p-2 text-white shadow-md shadow-blue-200">
                Auto-BI
              </span>
              智能分析工作站
            </h1>
            <p className="mt-2 text-center font-medium text-slate-500 sm:text-left">
              基于 Olist 数据集、LangGraph Agent 与 ECharts 的企业级分析平台。
            </p>
          </div>
          
          <div className="max-w-5xl mx-auto w-full px-4 md:px-8 pb-8">
            <ChatShell />
          </div>
        </div>
      </main>
    </div>
  );
}
''')

# 5. layout.tsx
write_file('src/app/layout.tsx', '''
import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { AuthProvider } from "@/lib/contexts/AuthContext";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Auto-BI 智能业务工作站",
  description: "自然语言驱动的数据分析工作台，自动生成 SQL、图表与业务洞察。",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="zh-CN"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col m-0 p-0 overflow-hidden">
        <AuthProvider>
          {children}
        </AuthProvider>
      </body>
    </html>
  );
}
''')

print("All frontend files generated successfully!")
