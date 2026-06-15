"use client";

import React, { useState, useRef, useEffect } from "react";
import { X, User, Camera, Loader2, Check, AlertCircle, Calendar, ShieldCheck, Activity, BarChart3, Database, LogOut, Mail, AtSign, Phone, MessageSquare, Clock } from "lucide-react";
import { useAuth } from "@/lib/contexts/AuthContext";
import { updateProfile, changePassword, uploadAvatar, omniCleanupData } from "@/lib/api/client";
import { normalizeApiError } from "@/lib/api/normalize";
import { getApiBaseUrl } from "@/lib/config";

interface ProfileModalProps {
  isOpen: boolean;
  onClose: () => void;
}

type Tab = "profile" | "account" | "password";
type ApiError = { response?: { data?: { detail?: string; message?: string } }; message?: string };
type LoginMetadata = { last_login?: string | null };

export default function ProfileModal({ isOpen, onClose }: ProfileModalProps) {
  const { user, updateUser, logout } = useAuth();
  const [activeTab, setActiveTab] = useState<Tab>("profile");
  const [nickname, setNickname] = useState(user?.nickname || "");
  const [username, setUsername] = useState(user?.username || "");
  const [email, setEmail] = useState(user?.email || "");
  const [phone, setPhone] = useState(user?.phone || "");
  const [bio, setBio] = useState(user?.bio || "");

  // Password state
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  // UI state
  const [saving, setSaving] = useState(false);
  const [confirmLogout, setConfirmLogout] = useState(false);
  const [message, setMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!isOpen) return;
    const timer = window.setTimeout(() => {
      setNickname(user?.nickname || "");
      setUsername(user?.username || "");
      setEmail(user?.email || "");
      setPhone(user?.phone || "");
      setBio(user?.bio || "");
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setMessage(null);
      setConfirmLogout(false);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [isOpen, user]);

  if (!isOpen || !user) return null;

  const showMsg = (type: "success" | "error", text: string) => {
    setMessage({ type, text });
    setTimeout(() => setMessage(null), 3000);
  };

  // ── Avatar Upload ──
  const handleAvatarChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      showMsg("error", "头像文件不能超过 2MB");
      return;
    }
    try {
      setSaving(true);
      const data = await uploadAvatar(file);
      updateUser({ avatar_url: data.avatar_url });
      showMsg("success", "头像更新成功");
    } catch (err: unknown) {
      showMsg("error", normalizeApiError(err as ApiError));
    } finally {
      setSaving(false);
    }
  };

  // ── Profile Save ──
  const handleProfileSave = async () => {
    if (!nickname.trim()) { showMsg("error", "昵称不能为空"); return; }
    try {
      setSaving(true);
      const data = await updateProfile({
        nickname: nickname.trim(),
        username: username.trim(),
        email: email.trim() || null,
        phone: phone.trim() || null,
        bio: bio.trim() || null,
      });
      updateUser({ nickname: data.nickname, username: data.username, email: data.email, phone: data.phone, bio: data.bio });
      showMsg("success", "个人资料已更新");
    } catch (err: unknown) {
      showMsg("error", normalizeApiError(err as ApiError));
    } finally {
      setSaving(false);
    }
  };

  // ── Password Change ──
  const handlePasswordChange = async () => {
    if (!currentPassword) { showMsg("error", "请输入当前密码"); return; }
    if (newPassword.length === 0) { showMsg("error", "新密码不能为空"); return; }
    if (newPassword !== confirmPassword) { showMsg("error", "两次输入的密码不一致"); return; }
    try {
      setSaving(true);
      await changePassword(currentPassword, newPassword);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      showMsg("success", "密码已修改成功");
    } catch (err: unknown) {
      showMsg("error", normalizeApiError(err as ApiError));
    } finally {
      setSaving(false);
    }
  };

  const handleLogout = async () => {
    try { await omniCleanupData(); } catch {}
    logout();
    onClose();
  };

  const avatarSrc = user.avatar_url
    ? `${getApiBaseUrl()}${user.avatar_url}`
    : null;

  // Format registration date
  const regDate = user.created_at
    ? new Date(user.created_at).toLocaleDateString("zh-CN", { year: "numeric", month: "long", day: "numeric" })
    : "—";
  const lastLogin = (user as LoginMetadata).last_login;

  const renderTabButton = (tab: Tab, label: string, icon: React.ReactNode) => (
    <button
      key={tab}
      onClick={() => { setActiveTab(tab); setMessage(null); }}
      className={`flex items-center gap-1.5 pb-3 pt-3 text-sm font-medium border-b-2 transition-all ${
        activeTab === tab
          ? "border-[#7c3aed] text-[#7c3aed]"
          : "border-transparent text-slate-500 hover:text-slate-700"
      }`}
    >
      {icon}
      {label}
    </button>
  );

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-900/50 backdrop-blur-sm p-4" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="bg-white rounded-2xl shadow-xl w-full max-w-lg overflow-hidden animate-fade-in-up" onClick={(e) => e.stopPropagation()}>
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-5 border-b border-slate-100">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#7c3aed] to-[#a855f7] flex items-center justify-center">
              <User size={16} className="text-white" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-slate-800">个人中心</h2>
              <p className="text-[11px] text-slate-400">管理您的账号和个人资料</p>
            </div>
          </div>
          <button onClick={onClose} className="p-1.5 text-slate-400 hover:text-slate-600 hover:bg-slate-100 rounded-lg transition-colors">
            <X size={20} />
          </button>
        </div>

        {/* Tabs */}
        <div className="flex gap-5 border-b border-slate-100 px-6">
          {renderTabButton("profile", "个人资料", <User size={15} />)}
          {renderTabButton("account", "账号信息", <Activity size={15} />)}
          {renderTabButton("password", "修改密码", <ShieldCheck size={15} />)}
        </div>

        {/* Toast message */}
        {message && (
          <div className={`mx-6 mt-4 px-4 py-2.5 rounded-lg text-sm flex items-center gap-2 animate-fade-in-up ${
            message.type === "success"
              ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
              : "bg-red-50 text-red-700 border border-red-200"
          }`}>
            {message.type === "success" ? <Check size={16} /> : <AlertCircle size={16} />}
            {message.text}
          </div>
        )}

        {/* ========== TAB: 个人资料 ========== */}
        {activeTab === "profile" && (
          <div className="p-6 space-y-5">
            {/* Avatar */}
            <div className="flex flex-col items-center gap-3">
              <button
                type="button"
                className="relative group cursor-pointer rounded-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7c3aed] focus-visible:ring-offset-2"
                onClick={() => fileInputRef.current?.click()}
                aria-label="更换头像"
              >
                <span className="block w-24 h-24 rounded-full overflow-hidden ring-4 ring-slate-100 shadow-md">
                  {avatarSrc ? (
                    <span
                      aria-hidden="true"
                      className="block h-full w-full bg-cover bg-center"
                      style={{ backgroundImage: `url(${JSON.stringify(avatarSrc)})` }}
                    />
                  ) : (
                    <span className="flex h-full w-full items-center justify-center bg-[#7c3aed] text-3xl font-bold text-white">
                      {user.username[0].toUpperCase()}
                    </span>
                  )}
                </span>
                <span className="absolute inset-0 rounded-full bg-black/40 flex items-center justify-center opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100">
                  <Camera size={22} className="text-white" />
                </span>
              </button>
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                className="hidden"
                onChange={handleAvatarChange}
              />
              <p className="text-xs text-slate-400">点击头像更换图片（支持 jpg/png/gif，最大 2MB）</p>
            </div>

            {/* Form fields in cards */}
            <div className="space-y-3">
              <div className="bg-slate-50/60 rounded-xl p-4 space-y-3">
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-slate-600 flex items-center gap-1.5">
                    <AtSign size={12} className="text-slate-400" />
                    用户名
                  </label>
                  <input
                    type="text"
                    value={username}
                    onChange={e => setUsername(e.target.value)}
                    className="w-full px-3.5 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-[#7c3aed]/30 focus:border-[#7c3aed]/50 transition-all text-sm bg-white"
                    placeholder="登录用的用户名"
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-slate-600 flex items-center gap-1.5">
                    <User size={12} className="text-slate-400" />
                    昵称
                  </label>
                  <input
                    type="text"
                    value={nickname}
                    onChange={e => setNickname(e.target.value)}
                    className="w-full px-3.5 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-[#7c3aed]/30 focus:border-[#7c3aed]/50 transition-all text-sm bg-white"
                    placeholder="设置您的显示昵称"
                  />
                </div>
              </div>
            </div>

            {/* Extended fields cards */}
            <div className="bg-slate-50/60 rounded-xl p-4 space-y-3">
              <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">联系方式</p>
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-600 flex items-center gap-1.5">
                  <Mail size={12} className="text-slate-400" />
                  邮箱
                </label>
                <input
                  type="email"
                  value={email}
                  onChange={e => setEmail(e.target.value)}
                  className="w-full px-3.5 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-[#7c3aed]/30 focus:border-[#7c3aed]/50 transition-all text-sm bg-white"
                  placeholder="your@email.com"
                />
              </div>
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-600 flex items-center gap-1.5">
                  <Phone size={12} className="text-slate-400" />
                  手机号
                </label>
                <input
                  type="text"
                  value={phone}
                  onChange={e => setPhone(e.target.value)}
                  className="w-full px-3.5 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-[#7c3aed]/30 focus:border-[#7c3aed]/50 transition-all text-sm bg-white"
                  placeholder="可选"
                />
              </div>
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-600 flex items-center gap-1.5">
                  <MessageSquare size={12} className="text-slate-400" />
                  个人简介
                </label>
                <textarea
                  value={bio}
                  onChange={e => setBio(e.target.value)}
                  className="w-full px-3.5 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-[#7c3aed]/30 focus:border-[#7c3aed]/50 transition-all text-sm bg-white resize-none"
                  rows={2}
                  placeholder="介绍一下自己（可选）"
                />
              </div>
            </div>

            {/* Save */}
            <button
              onClick={handleProfileSave}
              disabled={saving}
              className="w-full bg-gradient-to-r from-[#7c3aed] to-[#6d28d9] hover:from-[#6d28d9] hover:to-[#5b21b6] text-white font-medium py-2.5 rounded-xl transition-all flex items-center justify-center gap-2 disabled:opacity-70 shadow-sm hover:shadow-md"
            >
              {saving && <Loader2 size={18} className="animate-spin" />}
              保存修改
            </button>
          </div>
        )}

        {/* ========== TAB: 账号信息 ========== */}
        {activeTab === "account" && (
          <div className="p-6 space-y-5">
            {/* User info card */}
            <div className="bg-gradient-to-br from-slate-50 to-white rounded-xl border border-slate-200 p-5 space-y-3.5">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-semibold text-slate-500 uppercase tracking-wider">账号详情</h4>
                <span className="flex items-center gap-1 text-[11px] text-emerald-600 bg-emerald-50 px-2 py-0.5 rounded-full font-medium">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                  {user.is_active !== false ? "正常" : "已禁用"}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="bg-white rounded-lg p-3 border border-slate-100">
                  <p className="text-[10px] text-slate-400 mb-0.5">用户 ID</p>
                  <p className="text-sm font-semibold text-slate-700 font-mono">{user.id}</p>
                </div>
                <div className="bg-white rounded-lg p-3 border border-slate-100">
                  <p className="text-[10px] text-slate-400 mb-0.5">用户名</p>
                  <p className="text-sm font-semibold text-slate-700">@{user.username}</p>
                </div>
                <div className="bg-white rounded-lg p-3 border border-slate-100">
                  <p className="text-[10px] text-slate-400 mb-0.5">角色</p>
                  <p className="text-xs font-semibold text-slate-700 flex items-center gap-1">
                    {user.role === 'admin' ? (
                      <><span className="w-2 h-2 rounded-full bg-indigo-500" /> 管理员</>
                    ) : (
                      <><span className="w-2 h-2 rounded-full bg-slate-400" /> 普通用户</>
                    )}
                  </p>
                </div>
                <div className="bg-white rounded-lg p-3 border border-slate-100">
                  <p className="text-[10px] text-slate-400 mb-0.5">邮箱</p>
                  <p className="text-xs font-medium text-slate-700 truncate">{user.email || '未设置'}</p>
                </div>
              </div>

              <div className="space-y-2">
                <div className="flex items-center gap-2.5 bg-white rounded-lg p-3 border border-slate-100">
                  <Calendar size={14} className="text-[#7c3aed] shrink-0" />
                  <div>
                    <p className="text-[10px] text-slate-400">注册时间</p>
                    <p className="text-xs font-medium text-slate-700">{regDate}</p>
                  </div>
                </div>
                {lastLogin && (
                  <div className="flex items-center gap-2.5 bg-white rounded-lg p-3 border border-slate-100">
                    <Clock size={14} className="text-slate-400 shrink-0" />
                    <div>
                      <p className="text-[10px] text-slate-400">最后登录</p>
                      <p className="text-xs font-medium text-slate-700">{new Date(lastLogin).toLocaleString('zh-CN')}</p>
                    </div>
                  </div>
                )}
                {user.phone && (
                  <div className="flex items-center gap-2.5 bg-white rounded-lg p-3 border border-slate-100">
                    <span className="text-sm shrink-0">📞</span>
                    <div>
                      <p className="text-[10px] text-slate-400">手机号</p>
                      <p className="text-xs font-medium text-slate-700">{user.phone}</p>
                    </div>
                  </div>
                )}
              </div>

              {user.bio && (
                <div className="bg-white rounded-lg p-3 border border-slate-100">
                  <p className="text-[10px] text-slate-400 mb-1">个人简介</p>
                  <p className="text-xs text-slate-600 leading-relaxed">{user.bio}</p>
                </div>
              )}
            </div>

            {/* Usage stats card */}
            <div className="rounded-xl border border-slate-200 p-5">
              <h4 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3 flex items-center gap-1.5">
                <BarChart3 size={12} />
                使用概览
              </h4>
              <div className="grid grid-cols-2 gap-3">
                <div className="flex items-center gap-3 bg-slate-50/80 rounded-lg p-3">
                  <div className="w-9 h-9 rounded-lg bg-blue-50 flex items-center justify-center">
                    <Database size={16} className="text-blue-500" />
                  </div>
                  <div>
                    <p className="text-lg font-bold text-slate-700">—</p>
                    <p className="text-[10px] text-slate-400">分析任务</p>
                  </div>
                </div>
                <div className="flex items-center gap-3 bg-slate-50/80 rounded-lg p-3">
                  <div className="w-9 h-9 rounded-lg bg-emerald-50 flex items-center justify-center">
                    <Activity size={16} className="text-emerald-500" />
                  </div>
                  <div>
                    <p className="text-lg font-bold text-slate-700">—</p>
                    <p className="text-[10px] text-slate-400">数据文件</p>
                  </div>
                </div>
              </div>
            </div>

            {/* Logout */}
            <div className="pt-2">
              {confirmLogout ? (
                <div className="flex items-center gap-2 bg-red-50 border border-red-200 rounded-xl p-3 animate-fade-in-up">
                  <p className="text-xs text-red-700 flex-1">确定要退出登录吗？</p>
                  <button
                    onClick={handleLogout}
                    className="px-3 py-1.5 bg-red-600 text-white text-xs font-medium rounded-lg hover:bg-red-700 transition-colors"
                  >
                    确认退出
                  </button>
                  <button
                    onClick={() => setConfirmLogout(false)}
                    className="px-3 py-1.5 bg-white text-slate-600 text-xs font-medium rounded-lg border border-slate-200 hover:bg-slate-50 transition-colors"
                  >
                    取消
                  </button>
                </div>
              ) : (
                <button
                  onClick={() => setConfirmLogout(true)}
                  className="w-full flex items-center justify-center gap-2 py-2.5 text-sm text-red-500 hover:text-red-700 hover:bg-red-50 rounded-xl transition-colors font-medium"
                >
                  <LogOut size={15} />
                  退出登录
                </button>
              )}
            </div>
          </div>
        )}

        {/* ========== TAB: 修改密码 ========== */}
        {activeTab === "password" && (
          <div className="p-6 space-y-4">
            <div className="bg-slate-50/60 rounded-xl p-4 space-y-3.5">
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-600">当前密码</label>
                <input
                  type="password"
                  value={currentPassword}
                  onChange={e => setCurrentPassword(e.target.value)}
                  className="w-full px-3.5 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-[#7c3aed]/30 focus:border-[#7c3aed]/50 transition-all text-sm bg-white"
                  placeholder="输入当前密码"
                />
              </div>
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-600">新密码</label>
                <input
                  type="password"
                  value={newPassword}
                  onChange={e => setNewPassword(e.target.value)}
                  className="w-full px-3.5 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-[#7c3aed]/30 focus:border-[#7c3aed]/50 transition-all text-sm bg-white"
                  placeholder="输入新密码"
                />
              </div>
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-600">确认新密码</label>
                <input
                  type="password"
                  value={confirmPassword}
                  onChange={e => setConfirmPassword(e.target.value)}
                  className="w-full px-3.5 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-[#7c3aed]/30 focus:border-[#7c3aed]/50 transition-all text-sm bg-white"
                  placeholder="再次输入新密码"
                />
              </div>
            </div>

            <button
              onClick={handlePasswordChange}
              disabled={saving}
              className="w-full bg-gradient-to-r from-[#7c3aed] to-[#6d28d9] hover:from-[#6d28d9] hover:to-[#5b21b6] text-white font-medium py-2.5 rounded-xl transition-all flex items-center justify-center gap-2 disabled:opacity-70 shadow-sm hover:shadow-md"
            >
              {saving && <Loader2 size={18} className="animate-spin" />}
              修改密码
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
