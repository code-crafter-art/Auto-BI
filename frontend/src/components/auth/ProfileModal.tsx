"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertCircle,
  AtSign,
  Calendar,
  Camera,
  Check,
  Clock,
  Loader2,
  LogOut,
  Mail,
  MessageSquare,
  Phone,
  ShieldCheck,
  User,
  X,
} from "lucide-react";
import { useAuth } from "@/lib/contexts/AuthContext";
import { changePassword, omniCleanupData, updateProfile, uploadAvatar } from "@/lib/api/client";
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

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [saving, setSaving] = useState(false);
  const [confirmLogout, setConfirmLogout] = useState(false);
  const [message, setMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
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
    return () => {
      window.removeEventListener("keydown", onKey);
      window.clearTimeout(timer);
    };
  }, [isOpen, user]);

  if (!isOpen || !user) return null;

  const showMsg = (type: "success" | "error", text: string) => {
    setMessage({ type, text });
    window.setTimeout(() => setMessage(null), 3200);
  };

  const handleAvatarChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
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

  const handleProfileSave = async () => {
    if (!nickname.trim()) {
      showMsg("error", "昵称不能为空");
      return;
    }
    if (username.trim().length < 2) {
      showMsg("error", "用户名至少 2 个字符");
      return;
    }
    try {
      setSaving(true);
      const data = await updateProfile({
        nickname: nickname.trim(),
        username: username.trim(),
        email: email.trim() || null,
        phone: phone.trim() || null,
        bio: bio.trim() || null,
      });
      updateUser({
        nickname: data.nickname,
        username: data.username,
        email: data.email,
        phone: data.phone,
        bio: data.bio,
      });
      showMsg("success", "个人资料已更新");
    } catch (err: unknown) {
      showMsg("error", normalizeApiError(err as ApiError));
    } finally {
      setSaving(false);
    }
  };

  const handlePasswordChange = async () => {
    if (!currentPassword) {
      showMsg("error", "请输入当前密码");
      return;
    }
    if (newPassword.length < 6) {
      showMsg("error", "新密码至少 6 个字符");
      return;
    }
    if (newPassword !== confirmPassword) {
      showMsg("error", "两次输入的密码不一致");
      return;
    }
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
    try {
      await omniCleanupData();
    } catch {
      // ignore cleanup failure on sign-out
    }
    logout();
    onClose();
  };

  const avatarSrc = user.avatar_url ? `${getApiBaseUrl()}${user.avatar_url}` : null;
  const regDate = user.created_at
    ? new Date(user.created_at).toLocaleDateString("zh-CN", { year: "numeric", month: "long", day: "numeric" })
    : "—";
  const lastLogin = (user as LoginMetadata).last_login;

  const inputCls =
    "w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-[13px] text-zinc-900 placeholder:text-zinc-400 transition-colors focus:border-blue-500/50 focus:outline-none focus:ring-2 focus:ring-blue-500/10";

  return (
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-950/35 p-4 backdrop-blur-sm"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="bezel-outer w-full max-w-[492px] animate-fade-in-up rounded-[20px] p-1.5"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="bezel-inner overflow-hidden rounded-[15px] bg-white">
          {/* Header */}
          <div className="flex items-center justify-between border-b border-zinc-100 bg-[#fafbfc] px-6 py-4">
            <div className="flex items-center gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-zinc-950 via-zinc-900 to-blue-950 text-white shadow-sm">
                <User size={15} />
              </div>
              <div>
                <h2 className="text-[15px] font-semibold tracking-tight text-zinc-950">个人中心</h2>
                <p className="text-[11px] text-zinc-400">管理账号信息与登录安全</p>
              </div>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg p-1.5 text-zinc-400 transition-colors hover:bg-zinc-200/60 hover:text-zinc-700"
              aria-label="关闭"
            >
              <X size={16} />
            </button>
          </div>

          {/* Segmented Tabs */}
          <div className="border-b border-zinc-100 px-6">
            <div className="flex gap-5">
              {(
                [
                  { id: "profile", label: "个人资料", Icon: User },
                  { id: "account", label: "账号信息", Icon: Activity },
                  { id: "password", label: "修改密码", Icon: ShieldCheck },
                ] as const
              ).map(({ id, label, Icon }) => {
                const active = activeTab === id;
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => {
                      setActiveTab(id);
                      setMessage(null);
                    }}
                    className={`relative flex items-center gap-1.5 py-3 text-[12.5px] font-medium transition-colors ${
                      active ? "text-zinc-950" : "text-zinc-400 hover:text-zinc-700"
                    }`}
                  >
                    <Icon size={13.5} />
                    {label}
                    {active && <span className="absolute inset-x-0 bottom-0 h-[2px] rounded-full bg-blue-600" />}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Feedback banner */}
          {message && (
            <div
              className={`mx-6 mt-4 flex items-center gap-2 rounded-lg border px-3.5 py-2 text-[12.5px] animate-fade-in ${
                message.type === "success"
                  ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                  : "border-rose-200 bg-rose-50 text-rose-700"
              }`}
            >
              {message.type === "success" ? <Check size={14} /> : <AlertCircle size={14} />}
              {message.text}
            </div>
          )}

          {/* Profile Tab */}
          {activeTab === "profile" && (
            <div className="max-h-[64vh] space-y-4 overflow-y-auto p-6">
              <div className="flex flex-col items-center gap-2">
                <button
                  type="button"
                  className="group relative rounded-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2"
                  onClick={() => fileInputRef.current?.click()}
                  aria-label="更换头像"
                >
                  <span className="block h-20 w-20 overflow-hidden rounded-full ring-4 ring-zinc-100 shadow-sm">
                    {avatarSrc ? (
                      <span
                        aria-hidden="true"
                        className="block h-full w-full bg-cover bg-center"
                        style={{ backgroundImage: `url(${JSON.stringify(avatarSrc)})` }}
                      />
                    ) : (
                      <span className="flex h-full w-full items-center justify-center bg-gradient-to-br from-zinc-900 to-blue-950 text-2xl font-semibold text-white">
                        {user.username[0].toUpperCase()}
                      </span>
                    )}
                  </span>
                  <span className="absolute inset-0 flex items-center justify-center rounded-full bg-slate-950/45 opacity-0 transition-opacity group-hover:opacity-100">
                    <Camera size={18} className="text-white" />
                  </span>
                </button>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/png,image/jpeg,image/gif,image/webp"
                  className="hidden"
                  onChange={handleAvatarChange}
                />
                <p className="text-[11px] text-zinc-400">支持 JPG / PNG / GIF / WebP，最大 2MB</p>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="space-y-1">
                  <label className="flex items-center gap-1.5 text-[11.5px] font-medium text-zinc-600">
                    <AtSign size={12} className="text-zinc-400" /> 用户名
                  </label>
                  <input type="text" value={username} onChange={(e) => setUsername(e.target.value)} className={inputCls} />
                </div>
                <div className="space-y-1">
                  <label className="flex items-center gap-1.5 text-[11.5px] font-medium text-zinc-600">
                    <User size={12} className="text-zinc-400" /> 昵称
                  </label>
                  <input type="text" value={nickname} onChange={(e) => setNickname(e.target.value)} className={inputCls} placeholder="显示昵称" />
                </div>
                <div className="space-y-1">
                  <label className="flex items-center gap-1.5 text-[11.5px] font-medium text-zinc-600">
                    <Mail size={12} className="text-zinc-400" /> 邮箱
                  </label>
                  <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} className={inputCls} placeholder="可选" />
                </div>
                <div className="space-y-1">
                  <label className="flex items-center gap-1.5 text-[11.5px] font-medium text-zinc-600">
                    <Phone size={12} className="text-zinc-400" /> 手机号
                  </label>
                  <input type="text" value={phone} onChange={(e) => setPhone(e.target.value)} className={inputCls} placeholder="可选" />
                </div>
              </div>

              <div className="space-y-1">
                <label className="flex items-center gap-1.5 text-[11.5px] font-medium text-zinc-600">
                  <MessageSquare size={12} className="text-zinc-400" /> 个人简介
                </label>
                <textarea
                  value={bio}
                  onChange={(e) => setBio(e.target.value)}
                  className={`${inputCls} resize-none`}
                  rows={2}
                  placeholder="介绍一下自己（可选）"
                />
              </div>

              <button
                type="button"
                onClick={() => void handleProfileSave()}
                disabled={saving}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-zinc-950 py-2.5 text-[13px] font-medium text-white shadow-sm transition-colors hover:bg-zinc-800 disabled:opacity-60"
              >
                {saving && <Loader2 size={15} className="animate-spin" />}
                保存修改
              </button>
            </div>
          )}

          {/* Account Tab */}
          {activeTab === "account" && (
            <div className="space-y-4 p-6">
              <div className="rounded-xl border border-zinc-200/80 bg-[#fafafa] p-4">
                <div className="mb-3 flex items-center justify-between">
                  <span className="text-[10.5px] font-semibold uppercase tracking-wider text-zinc-400">账号详情</span>
                  <span className="inline-flex items-center gap-1.5 text-[11.5px] font-medium text-emerald-700">
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                    {user.is_active !== false ? "正常" : "已禁用"}
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  {[
                    { label: "用户 ID", value: String(user.id), mono: true },
                    { label: "用户名", value: `@${user.username}`, mono: true },
                    { label: "角色", value: user.role === "admin" ? "管理员" : "普通用户", mono: false },
                    { label: "邮箱", value: user.email || "未设置", mono: false },
                  ].map((item) => (
                    <div key={item.label} className="rounded-lg border border-zinc-200/70 bg-white px-3 py-2">
                      <p className="text-[10px] text-zinc-400">{item.label}</p>
                      <p className={`mt-0.5 truncate text-[12.5px] font-medium text-zinc-900 ${item.mono ? "font-mono" : ""}`}>
                        {item.value}
                      </p>
                    </div>
                  ))}
                </div>
                <div className="mt-2.5 space-y-2">
                  <div className="flex items-center gap-2.5 rounded-lg border border-zinc-200/70 bg-white px-3 py-2">
                    <Calendar size={13.5} className="shrink-0 text-blue-600" />
                    <div>
                      <p className="text-[10px] text-zinc-400">注册时间</p>
                      <p className="text-[12px] font-medium text-zinc-800">{regDate}</p>
                    </div>
                  </div>
                  {lastLogin && (
                    <div className="flex items-center gap-2.5 rounded-lg border border-zinc-200/70 bg-white px-3 py-2">
                      <Clock size={13.5} className="shrink-0 text-zinc-400" />
                      <div>
                        <p className="text-[10px] text-zinc-400">最后登录</p>
                        <p className="font-mono text-[12px] text-zinc-800">{new Date(lastLogin).toLocaleString("zh-CN")}</p>
                      </div>
                    </div>
                  )}
                  {user.phone && (
                    <div className="flex items-center gap-2.5 rounded-lg border border-zinc-200/70 bg-white px-3 py-2">
                      <Phone size={13.5} className="shrink-0 text-zinc-400" />
                      <div>
                        <p className="text-[10px] text-zinc-400">手机号</p>
                        <p className="font-mono text-[12px] text-zinc-800">{user.phone}</p>
                      </div>
                    </div>
                  )}
                </div>
              </div>

              {confirmLogout ? (
                <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 animate-fade-in">
                  <p className="flex-1 text-[12px] text-rose-700">退出后将清理当前临时工作区文件，确定吗？</p>
                  <button
                    type="button"
                    onClick={() => void handleLogout()}
                    className="rounded-lg bg-rose-600 px-3 py-1.5 text-[12px] font-medium text-white hover:bg-rose-700"
                  >
                    确认
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmLogout(false)}
                    className="rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-[12px] text-zinc-600 hover:bg-zinc-50"
                  >
                    取消
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => setConfirmLogout(true)}
                  className="flex w-full items-center justify-center gap-2 rounded-xl border border-zinc-200 py-2.5 text-[13px] font-medium text-rose-600 transition-colors hover:border-rose-200 hover:bg-rose-50"
                >
                  <LogOut size={14} /> 退出登录
                </button>
              )}
            </div>
          )}

          {/* Password Tab */}
          {activeTab === "password" && (
            <div className="space-y-4 p-6">
              <div className="space-y-3 rounded-xl border border-zinc-200/80 bg-[#fafafa] p-4">
                <div className="space-y-1">
                  <label className="text-[11.5px] font-medium text-zinc-600">当前密码</label>
                  <input
                    type="password"
                    value={currentPassword}
                    onChange={(e) => setCurrentPassword(e.target.value)}
                    className={inputCls}
                    placeholder="输入当前密码"
                    autoComplete="current-password"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-[11.5px] font-medium text-zinc-600">新密码</label>
                  <input
                    type="password"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    className={inputCls}
                    placeholder="至少 6 位"
                    autoComplete="new-password"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-[11.5px] font-medium text-zinc-600">确认新密码</label>
                  <input
                    type="password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    className={inputCls}
                    placeholder="再次输入新密码"
                    autoComplete="new-password"
                  />
                </div>
              </div>

              <button
                type="button"
                onClick={() => void handlePasswordChange()}
                disabled={saving}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-zinc-950 py-2.5 text-[13px] font-medium text-white shadow-sm transition-colors hover:bg-zinc-800 disabled:opacity-60"
              >
                {saving && <Loader2 size={15} className="animate-spin" />}
                修改密码
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
