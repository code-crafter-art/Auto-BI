"use client";
import React, { useState } from 'react';
import { User, LogOut, Settings, UserCircle } from 'lucide-react';
import { useAuth } from '@/lib/contexts/AuthContext';
import LoginModal from '@/components/auth/LoginModal';
import ProfileModal from '@/components/auth/ProfileModal';

interface HeaderProps {
  children?: React.ReactNode;
}

export default function Header({ children }: HeaderProps) {
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [isLoginModalOpen, setIsLoginModalOpen] = useState(false);
  const [isProfileModalOpen, setIsProfileModalOpen] = useState(false);
  const { user, logout } = useAuth();
  const isLoggedIn = !!user;

  const handleLogout = () => {
    logout();
    setIsMenuOpen(false);
  };

  return (
    <>
      <header className="h-16 border-b border-slate-200/70 bg-white/80 backdrop-blur-lg px-4 md:px-8 flex items-center justify-between sticky top-0 z-40 shadow-sm shrink-0">
        <div className="flex items-center gap-2">
          <div className="w-9 h-9 bg-gradient-to-br from-blue-600 to-indigo-600 rounded-xl flex items-center justify-center text-white font-bold text-sm shadow-md shadow-blue-200">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
          </div>
          <span className="font-semibold text-slate-800 text-lg tracking-tight">
            Auto-BI <span className="text-blue-600">Workspace</span>
          </span>
        </div>

        <div className="flex items-center gap-4">
          {children}
          {isLoggedIn ? (
            <div className="relative">
              <button 
                onClick={() => setIsMenuOpen(!isMenuOpen)}
                className="flex items-center gap-2 pr-4 pl-2 py-1.5 hover:bg-slate-50 border border-slate-100 rounded-full transition-colors group"
              >
                <div className="w-7 h-7 rounded-full overflow-hidden flex items-center justify-center font-bold">
                  {user.avatar_url ? (
                    <img src={(() => { try { return new URL(user.avatar_url, window.location.origin).href; } catch { return user.avatar_url || ''; } })()} alt="" className="w-full h-full object-cover" />
                  ) : (
                    <div className="w-full h-full bg-gradient-to-br from-indigo-100 to-indigo-200 text-indigo-600 flex items-center justify-center">
                      <User size={14} />
                    </div>
                  )}
                </div>
                <span className="text-sm font-medium text-slate-700 group-hover:text-slate-900">{user.username}</span>
              </button>

              {isMenuOpen && (
                <div className="absolute right-0 mt-2 w-48 bg-white rounded-xl shadow-lg border border-slate-100 py-1 overflow-hidden">
                  <div className="px-4 py-2 border-b border-slate-50 mb-1">
                    <p className="text-xs text-slate-500 font-medium">当前登录账号</p>
                    <p className="text-sm text-slate-800 font-bold truncate">{user.username}</p>
                  </div>
                  <button
                    onClick={() => {
                      setIsMenuOpen(false);
                      setIsProfileModalOpen(true);
                    }}
                    className="w-full px-4 py-2.5 text-left text-sm text-slate-700 hover:bg-slate-50 flex items-center gap-2 transition-colors"
                  >
                    <UserCircle size={16} className="text-slate-400" />
                    个人中心
                  </button>
                  <div className="h-px bg-slate-100 my-1"></div>
                  <button
                    onClick={handleLogout}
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
              className="text-sm font-medium text-white bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 px-5 py-2 rounded-full transition-all shadow-md shadow-blue-200/50 hover:shadow-lg active:scale-95"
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
      <ProfileModal
        isOpen={isProfileModalOpen}
        onClose={() => setIsProfileModalOpen(false)}
      />
    </>
  );
}
