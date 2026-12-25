"use client";
import React, { useEffect, useState, useCallback } from 'react';
import { useAuth } from '@/lib/contexts/AuthContext';
import { getApiBaseUrl } from '@/lib/config';
import Link from 'next/link';
import LLMSettingsPanel from '@/components/admin/LLMSettingsPanel';
import { ShieldAlert, Trash2, PowerOff, Power, Users, Search, X, Save, Edit3, Mail, AtSign, UserCircle, Phone, MessageSquare, Crown, User, Shield, PawPrint, Sparkles, Eye, Heart, ArrowLeft, RefreshCw, KeyRound } from 'lucide-react';
import { useRouter } from 'next/navigation';

interface UserInfo {
  id: number;
  username: string;
  nickname: string | null;
  email: string | null;
  phone: string | null;
  avatar_url: string | null;
  bio: string | null;
  role: string;
  is_active: boolean;
  created_at: string;
  last_login: string | null;
}

type EditableUserField = 'nickname' | 'username' | 'email' | 'phone' | 'bio' | 'role' | 'is_active';
type EditableUserValue = string | boolean | null;

interface PetDetail {
  user_id: number;
  name: string;
  pet_type: string;
  pet_type_name: string;
  evolution: string;
  evolution_name: string;
  emoji: string;
  mood: string;
  mood_emoji: string;
  level: number;
  experience: number;
  max_experience: number;
  happiness: number;
  energy: number;
  intelligence: number;
  friendship: number;
  total_analyses: number;
  total_feeds: number;
  total_plays: number;
  birthday: string;
  is_legendary: boolean;
  owner_title: string;
  is_sleeping: boolean;
  analysis_bonus: number;
}

function formatDate(d: string | null) {
  if (!d) return '—';
  try {
    return new Date(d).toLocaleString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
  } catch { return '—'; }
}

function timeAgo(d: string | null) {
  if (!d) return '—';
  const diff = Date.now() - new Date(d).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return '刚刚';
  if (mins < 60) return `${mins} 分钟前`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours} 小时前`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days} 天前`;
  return formatDate(d);
}

export default function AdminPage() {
  const { user, token } = useAuth();
  const [users, setUsers] = useState<UserInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [editingUser, setEditingUser] = useState<UserInfo | null>(null);
  const [editForm, setEditForm] = useState<Partial<UserInfo> & { password?: string }>({});
  const [saving, setSaving] = useState(false);
  const [petPerms, setPetPerms] = useState<Record<number, boolean>>({});
  const [petBusy, setPetBusy] = useState<number | null>(null);
  const [viewingPet, setViewingPet] = useState<PetDetail | null>(null);
  const [petLoading, setPetLoading] = useState(false);
  const [adminTab, setAdminTab] = useState<'users' | 'llm'>('users');
  const router = useRouter();

  const fetchUsers = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/auth/users`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (res.ok) setUsers(await res.json());
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, [token]);

  const fetchPetPerms = useCallback(async () => {
    if (!token) return;
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/pet/admin/permissions`, {
        headers: { 'Authorization': `Bearer ${token}` },
      });
      if (res.ok) {
        const data = await res.json();
        const map: Record<number, boolean> = {};
        for (const p of (data.permissions || [])) {
          if (p.is_active) map[p.user_id] = true;
        }
        setPetPerms(map);
      }
    } catch (e) {
      console.error(e);
    }
  }, [token]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      if (!user) { setLoading(false); return; }
      if (user.role !== 'admin' && user.username !== 'admin') {
        router.push('/');
        return;
      }
      fetchUsers();
      fetchPetPerms();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [user, router, fetchUsers, fetchPetPerms]);

  const handleDelete = async (id: number) => {
    if (!confirm('!!! 危险操作 !!!\n确认永久删除该用户吗？所有关联的数据可能丢失！')) return;
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/auth/users/${id}`, {
        method: 'DELETE',
        headers: { 'Authorization': `Bearer ${token}` },
      });
      if (res.ok) fetchUsers();
      else alert('删除失败，' + ((await res.json()).detail || ''));
    } catch (e) { console.error(e); }
  };

  const handleToggleActive = async (id: number) => {
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/auth/users/${id}/toggle-active`, {
        method: 'PUT',
        headers: { 'Authorization': `Bearer ${token}` },
      });
      if (res.ok) fetchUsers();
      else alert('操作失败');
    } catch (e) { console.error(e); }
  };

  const petApi = async (path: string, userId: number) => {
    setPetBusy(userId);
    try {
      const res = await fetch(`${getApiBaseUrl()}${path}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` },
        body: JSON.stringify({ user_id: userId }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) alert(data.detail || '操作失败');
      return { ok: res.ok, data };
    } catch (e) {
      console.error(e);
      alert('操作失败');
      return { ok: false, data: {} };
    } finally {
      setPetBusy(null);
    }
  };

  const grantPet = async (id: number) => {
    const r = await petApi('/api/pet/admin/grant', id);
    if (r.ok) fetchPetPerms();
  };

  const revokePet = async (id: number) => {
    if (!confirm('确认撤销该用户的养宠物权限吗？')) return;
    const r = await petApi('/api/pet/admin/revoke', id);
    if (r.ok) fetchPetPerms();
  };

  const maxLevelPet = async (id: number) => {
    if (!confirm('确认将该用户的宠物一键升级到满级传说形态吗？')) return;
    const r = await petApi('/api/pet/admin/max-level', id);
    if (r.ok && r.data?.success) alert(r.data.message || '🌟 已升级为满级传说形态！');
    else if (r.ok) alert(r.data?.message || '该用户还没有宠物');
  };

  const viewPet = async (id: number) => {
    setPetLoading(true);
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/pet/admin/user/${id}`, {
        headers: { 'Authorization': `Bearer ${token}` },
      });
      if (res.ok) {
        setViewingPet(await res.json());
      } else if (res.status === 404) {
        alert('该用户还没有宠物');
      } else {
        alert('获取宠物信息失败');
      }
    } catch (e) {
      console.error(e);
      alert('获取宠物信息失败');
    } finally {
      setPetLoading(false);
    }
  };

  const openEdit = (u: UserInfo) => {
    setEditingUser(u);
    setEditForm({
      nickname: u.nickname || '',
      username: u.username,
      email: u.email || '',
      phone: u.phone || '',
      bio: u.bio || '',
      role: u.role,
      is_active: u.is_active,
      password: '',
    });
  };

  const handleSaveEdit = async () => {
    if (!editingUser) return;
    setSaving(true);
    try {
      const body: Record<string, EditableUserValue> = {};
      const fields: EditableUserField[] = ['nickname', 'username', 'email', 'phone', 'bio', 'role', 'is_active'];
      for (const f of fields) {
        const nextValue = editForm[f] as EditableUserValue | undefined;
        const currentValue = editingUser[f] as EditableUserValue;
        if (nextValue !== undefined && nextValue !== currentValue) {
          body[f] = nextValue;
        }
      }
      if (editForm.password) {
        body.password = editForm.password;
      }
      if (Object.keys(body).length === 0) { setEditingUser(null); setSaving(false); return; }

      const res = await fetch(`${getApiBaseUrl()}/api/auth/users/${editingUser.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` },
        body: JSON.stringify(body),
      });
      if (res.ok) {
        fetchUsers();
        setEditingUser(null);
      } else {
        alert('保存失败: ' + ((await res.json()).detail || ''));
      }
    } catch (e) {
      console.error(e);
      alert('保存失败');
    } finally {
      setSaving(false);
    }
  };

  const filteredUsers = users.filter(u =>
    !search || u.username.toLowerCase().includes(search.toLowerCase()) ||
    u.nickname?.toLowerCase().includes(search.toLowerCase()) ||
    u.email?.toLowerCase().includes(search.toLowerCase())
  );

  const canEdit = user?.role === 'admin' || user?.username === 'admin';

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#fafafa]">
        <div className="flex flex-col items-center gap-3 text-zinc-400">
          <div className="h-6 w-6 animate-spin rounded-full border-2 border-zinc-900 border-t-transparent" />
          <p className="text-[12.5px]">加载中...</p>
        </div>
      </div>
    );
  }

  if (!user || (user.role !== 'admin' && user.username !== 'admin')) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-[#fafafa] text-zinc-500">
        <ShieldAlert size={40} className="mb-3 text-zinc-300" />
        <h2 className="mb-1 text-[16px] font-semibold text-zinc-900">无权限访问</h2>
        <p className="text-[12.5px]">此面板仅对管理员开放</p>
        <Link href="/workspace" className="mt-4 rounded-md border border-zinc-200 bg-white px-3 py-1.5 text-[12px] text-zinc-700 hover:bg-zinc-50">返回工作台</Link>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#f2f4f7] text-zinc-950">
      <header className="sticky top-0 z-20 border-b border-zinc-200/80 bg-white/85 backdrop-blur-xl">
        <div className="mx-auto flex h-[52px] max-w-6xl items-center justify-between gap-4 px-5">
          <div className="flex items-center gap-3">
            <Link
              href="/workspace"
              className="inline-flex items-center gap-1.5 rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-[12px] font-medium text-zinc-600 transition-colors hover:bg-zinc-50 hover:text-zinc-950"
            >
              <ArrowLeft size={13} /> 工作台
            </Link>
            <div className="hidden h-4 w-px bg-zinc-200 sm:block" />
            <h1 className="text-[13.5px] font-semibold tracking-tight text-zinc-950">管理后台</h1>
          </div>
          <div className="flex items-center gap-2">
            <Link
              href="/observability"
              className="rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-[12px] font-medium text-zinc-600 transition-colors hover:bg-zinc-50 hover:text-zinc-950"
            >
              可观测性
            </Link>
            {adminTab === 'users' && (
              <button
                onClick={fetchUsers}
                className="inline-flex items-center gap-1.5 rounded-md bg-zinc-950 px-3 py-1.5 text-[12px] font-medium text-white transition-colors hover:bg-zinc-800"
              >
                <RefreshCw size={12.5} /> 刷新
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-5 px-5 py-6">
        {/* Admin Section Tabs */}
        <div className="flex items-center justify-between gap-3">
          <div className="inline-flex items-center rounded-xl border border-zinc-200/80 bg-white p-1 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
            <button
              type="button"
              onClick={() => setAdminTab('users')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-[12.5px] font-medium transition-all ${
                adminTab === 'users'
                  ? 'bg-zinc-950 text-white shadow-sm'
                  : 'text-zinc-500 hover:text-zinc-950'
              }`}
            >
              <Users size={13.5} /> 用户管理
            </button>
            <button
              type="button"
              onClick={() => setAdminTab('llm')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-[12.5px] font-medium transition-all ${
                adminTab === 'llm'
                  ? 'bg-zinc-950 text-white shadow-sm'
                  : 'text-zinc-500 hover:text-zinc-950'
              }`}
            >
              <KeyRound size={13.5} /> 模型与 API 配置
            </button>
          </div>
        </div>

        {adminTab === 'llm' ? (
          <LLMSettingsPanel />
        ) : (
        <>
        {/* Monochrome KPI Strip */}
        <section className="overflow-hidden rounded-2xl border border-zinc-200/85 bg-white shadow-[0_2px_10px_-4px_rgba(15,23,42,0.06)]">
          <div className="grid grid-cols-2 divide-y divide-zinc-200/80 sm:grid-cols-4 sm:divide-x sm:divide-y-0">
            {[
              { label: '总用户数', value: users.length, Icon: Users },
              { label: '活跃用户', value: users.filter(u => u.is_active).length, Icon: Shield },
              { label: '已封禁', value: users.filter(u => !u.is_active).length, Icon: PowerOff },
              { label: '管理员', value: users.filter(u => u.role === 'admin').length, Icon: Crown },
            ].map(({ label, value, Icon }) => (
              <div key={label} className="flex items-center justify-between p-4">
                <div>
                  <p className="text-[11px] font-medium text-zinc-500">{label}</p>
                  <p className="mt-1 font-mono text-[20px] font-semibold tracking-tight tabular-nums text-zinc-950">{value}</p>
                </div>
                <Icon size={16} className="text-zinc-300" />
              </div>
            ))}
          </div>
        </section>

        {/* Search bar */}
        <div className="flex items-center justify-between gap-3">
          <div className="relative flex-1 max-w-sm">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-400" />
            <input
              type="text"
              value={search}
              onChange={e => setSearch(e.target.value)}
              placeholder="搜索用户名、昵称、邮箱..."
              className="w-full rounded-lg border border-zinc-200 bg-white py-2 pl-9 pr-3 text-[12.5px] text-zinc-900 placeholder:text-zinc-400 transition-colors focus:border-zinc-400 focus:outline-none"
            />
          </div>
          <span className="font-mono text-[11px] tabular-nums text-zinc-400">
            {filteredUsers.length} / {users.length} 用户
          </span>
        </div>

        {/* Users table */}
        <div className="overflow-hidden rounded-2xl border border-zinc-200/85 bg-white shadow-[0_2px_10px_-4px_rgba(15,23,42,0.06)]">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left">
              <thead>
                <tr className="border-b border-zinc-200/80 bg-zinc-50/70 text-[10.5px] font-medium uppercase tracking-wider text-zinc-400">
                  <th className="px-5 py-2.5">用户</th>
                  <th className="px-4 py-2.5">角色</th>
                  <th className="px-4 py-2.5">注册时间</th>
                  <th className="px-4 py-2.5">最后活跃</th>
                  <th className="px-4 py-2.5">状态</th>
                  <th className="px-4 py-2.5">宠物</th>
                  <th className="px-5 py-2.5 text-right">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100 text-[12.5px]">
                {filteredUsers.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="p-12 text-center text-zinc-400">
                      {search ? '未找到匹配的用户' : '暂无任何用户'}
                    </td>
                  </tr>
                ) : (
                  filteredUsers.map(u => {
                    const isSelf = u.id === user?.id;
                    const isProtected = u.username === 'admin';
                    return (
                      <tr key={u.id} className="group transition-colors hover:bg-zinc-50/70">
                        <td className="px-5 py-3">
                          <div className="flex items-center gap-3">
                            <div className="flex h-8 w-8 shrink-0 items-center justify-center overflow-hidden rounded-full bg-zinc-900 text-[12px] font-medium text-white">
                              {u.avatar_url ? (
                                <span
                                  aria-hidden="true"
                                  className="block h-full w-full bg-cover bg-center"
                                  style={{ backgroundImage: `url(${JSON.stringify(`${getApiBaseUrl()}${u.avatar_url}`)})` }}
                                />
                              ) : (
                                u.username[0].toUpperCase()
                              )}
                            </div>
                            <div className="min-w-0">
                              <div className="flex items-center gap-1.5">
                                <span className="truncate font-medium text-zinc-900">{u.nickname || u.username}</span>
                                {isProtected && (
                                  <span className="rounded border border-zinc-200 bg-zinc-100 px-1.5 py-0.5 font-mono text-[9px] font-medium uppercase text-zinc-600">Owner</span>
                                )}
                                {isSelf && (
                                  <span className="rounded bg-zinc-100 px-1.5 py-0.5 text-[9px] text-zinc-500">你</span>
                                )}
                              </div>
                              <p className="font-mono text-[11px] text-zinc-400">@{u.username}</p>
                            </div>
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          {u.role === 'admin' ? (
                            <span className="inline-flex items-center gap-1 rounded border border-zinc-300 bg-zinc-950 px-2 py-0.5 text-[11px] font-medium text-white">
                              <Crown size={10} /> 管理员
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 rounded border border-zinc-200 bg-zinc-50 px-2 py-0.5 text-[11px] text-zinc-600">
                              <User size={10} /> 用户
                            </span>
                          )}
                        </td>
                        <td className="px-4 py-3 font-mono text-[11px] tabular-nums text-zinc-500">{formatDate(u.created_at)}</td>
                        <td className="px-4 py-3 text-[11.5px] text-zinc-500">{timeAgo(u.last_login)}</td>
                        <td className="px-4 py-3">
                          {u.is_active ? (
                            <span className="inline-flex items-center gap-1.5 text-[11.5px] text-zinc-700">
                              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> 正常
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1.5 text-[11.5px] text-rose-600">
                              <span className="h-1.5 w-1.5 rounded-full bg-rose-500" /> 已封禁
                            </span>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          {(() => {
                            const isAdminUser = u.role === 'admin';
                            const hasPet = isAdminUser || !!petPerms[u.id];
                            const busy = petBusy === u.id;
                            return (
                              <div className="flex items-center gap-2">
                                {isAdminUser ? (
                                  <span className="inline-flex items-center gap-1 rounded border border-zinc-200 bg-zinc-50 px-2 py-0.5 text-[11px] text-zinc-700">
                                    <PawPrint size={10.5} /> 默认拥有
                                  </span>
                                ) : petPerms[u.id] ? (
                                  <span className="inline-flex items-center gap-1 rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] text-emerald-700">
                                    <PawPrint size={10.5} /> 已授权
                                  </span>
                                ) : (
                                  <span className="inline-flex items-center gap-1 rounded border border-zinc-200 bg-zinc-50 px-2 py-0.5 text-[11px] text-zinc-400">
                                    <PawPrint size={10.5} /> 未授权
                                  </span>
                                )}
                                <div className="flex gap-1 opacity-0 transition-opacity group-hover:opacity-100">
                                  {!isAdminUser && (
                                    petPerms[u.id] ? (
                                      <button
                                        onClick={() => revokePet(u.id)}
                                        disabled={busy}
                                        className="rounded-md border border-zinc-200 p-1 text-zinc-500 transition-colors hover:border-amber-300 hover:bg-amber-50 hover:text-amber-700 disabled:opacity-50"
                                        title="撤销养宠物权限"
                                      >
                                        <X size={12.5} />
                                      </button>
                                    ) : (
                                      <button
                                        onClick={() => grantPet(u.id)}
                                        disabled={busy}
                                        className="rounded-md border border-zinc-200 p-1 text-zinc-500 transition-colors hover:border-emerald-300 hover:bg-emerald-50 hover:text-emerald-700 disabled:opacity-50"
                                        title="授予养宠物权限"
                                      >
                                        <PawPrint size={12.5} />
                                      </button>
                                    )
                                  )}
                                  {hasPet && (
                                    <>
                                      <button
                                        onClick={() => viewPet(u.id)}
                                        disabled={petLoading}
                                        className="rounded-md border border-zinc-200 p-1 text-zinc-500 transition-colors hover:border-zinc-400 hover:bg-zinc-100 hover:text-zinc-900 disabled:opacity-50"
                                        title="查看宠物详情"
                                      >
                                        <Eye size={12.5} />
                                      </button>
                                      <button
                                        onClick={() => maxLevelPet(u.id)}
                                        disabled={busy}
                                        className="rounded-md border border-zinc-200 p-1 text-zinc-500 transition-colors hover:border-amber-300 hover:bg-amber-50 hover:text-amber-700 disabled:opacity-50"
                                        title="一键满级（传说形态）"
                                      >
                                        <Sparkles size={12.5} />
                                      </button>
                                    </>
                                  )}
                                </div>
                              </div>
                            );
                          })()}
                        </td>
                        <td className="px-5 py-3 text-right">
                          <div className="flex justify-end gap-1 opacity-0 transition-opacity group-hover:opacity-100">
                            {canEdit && (
                              <button
                                onClick={() => openEdit(u)}
                                className="rounded-md border border-zinc-200 p-1.5 text-zinc-500 transition-colors hover:border-zinc-400 hover:bg-zinc-100 hover:text-zinc-950"
                                title="编辑用户信息"
                              >
                                <Edit3 size={13} />
                              </button>
                            )}
                            {canEdit && !isProtected && (
                              <>
                                <button
                                  onClick={() => handleToggleActive(u.id)}
                                  className={`rounded-md border border-zinc-200 p-1.5 transition-colors ${u.is_active ? 'text-zinc-500 hover:border-amber-300 hover:bg-amber-50 hover:text-amber-700' : 'text-emerald-600 hover:border-emerald-300 hover:bg-emerald-50'}`}
                                  title={u.is_active ? '封禁账号' : '解封账号'}
                                >
                                  {u.is_active ? <PowerOff size={13} /> : <Power size={13} />}
                                </button>
                                <button
                                  onClick={() => handleDelete(u.id)}
                                  className="rounded-md border border-zinc-200 p-1.5 text-zinc-500 transition-colors hover:border-rose-300 hover:bg-rose-50 hover:text-rose-600"
                                  title="永久删除"
                                >
                                  <Trash2 size={13} />
                                </button>
                              </>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
        </>
        )}
      </main>

      {/* Edit Modal */}
      {editingUser && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-zinc-950/30 p-4 backdrop-blur-[2px]" onClick={(e) => { if (e.target === e.currentTarget) setEditingUser(null); }}>
          <div className="w-full max-w-lg overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-xl animate-fade-in-up">
            <div className="flex items-center justify-between border-b border-zinc-100 px-6 py-4">
              <div className="flex items-center gap-3">
                <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-zinc-950 text-white">
                  <Edit3 size={14} />
                </div>
                <div>
                  <h3 className="text-[15px] font-semibold text-zinc-950">编辑用户</h3>
                  <p className="font-mono text-[11px] text-zinc-400">@{editingUser.username} · ID {editingUser.id}</p>
                </div>
              </div>
              <button onClick={() => setEditingUser(null)} className="rounded-md p-1.5 text-zinc-400 transition-colors hover:bg-zinc-100 hover:text-zinc-800">
                <X size={16} />
              </button>
            </div>

            <div className="max-h-[60vh] space-y-4 overflow-y-auto p-6">
              {/* Username */}
              <div className="space-y-1.5">
                <label className="flex items-center gap-1.5 text-[11.5px] font-medium text-zinc-600">
                  <AtSign size={12} className="text-zinc-400" /> 用户名
                </label>
                <input
                  type="text"
                  value={editForm.username || ''}
                  onChange={e => setEditForm(f => ({ ...f, username: e.target.value }))}
                  className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-[13px] transition-colors focus:border-zinc-500 focus:outline-none"
                />
              </div>

              {/* Nickname */}
              <div className="space-y-1.5">
                <label className="flex items-center gap-1.5 text-[11.5px] font-medium text-zinc-600">
                  <UserCircle size={12} className="text-zinc-400" /> 昵称
                </label>
                <input
                  type="text"
                  value={editForm.nickname || ''}
                  onChange={e => setEditForm(f => ({ ...f, nickname: e.target.value }))}
                  className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-[13px] transition-colors focus:border-zinc-500 focus:outline-none"
                  placeholder="未设置"
                />
              </div>

              {/* Email & Phone */}
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <label className="flex items-center gap-1.5 text-[11.5px] font-medium text-zinc-600">
                    <Mail size={12} className="text-zinc-400" /> 邮箱
                  </label>
                  <input
                    type="email"
                    value={editForm.email || ''}
                    onChange={e => setEditForm(f => ({ ...f, email: e.target.value }))}
                    className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-[13px] transition-colors focus:border-zinc-500 focus:outline-none"
                    placeholder="未设置"
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="flex items-center gap-1.5 text-[11.5px] font-medium text-zinc-600">
                    <Phone size={12} className="text-zinc-400" /> 手机号
                  </label>
                  <input
                    type="text"
                    value={editForm.phone || ''}
                    onChange={e => setEditForm(f => ({ ...f, phone: e.target.value }))}
                    className="w-full rounded-lg border border-zinc-200 px-3 py-2 text-[13px] transition-colors focus:border-zinc-500 focus:outline-none"
                    placeholder="未设置"
                  />
                </div>
              </div>

              {/* Bio */}
              <div className="space-y-1.5">
                <label className="flex items-center gap-1.5 text-[11.5px] font-medium text-zinc-600">
                  <MessageSquare size={12} className="text-zinc-400" /> 个人简介
                </label>
                <textarea
                  value={editForm.bio || ''}
                  onChange={e => setEditForm(f => ({ ...f, bio: e.target.value }))}
                  className="w-full resize-none rounded-lg border border-zinc-200 px-3 py-2 text-[13px] transition-colors focus:border-zinc-500 focus:outline-none"
                  rows={2}
                  placeholder="未设置"
                />
              </div>

              {/* Security Note */}
              <div className="border-t border-zinc-100 pt-3">
                <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-3">
                  <p className="text-[11.5px] text-zinc-500">
                    密码均采用 bcrypt 单向哈希存储，系统不再保留或展示明文密码。如需修改，请使用下方重置密码。
                  </p>
                </div>
              </div>

              {/* Password Reset */}
              <div className="space-y-1.5 pt-1">
                <label className="block text-[11.5px] font-medium text-zinc-600">重置密码</label>
                <div className="flex gap-2">
                  <input
                    type="password"
                    value={editForm.password || ''}
                    onChange={e => setEditForm(f => ({ ...f, password: e.target.value }))}
                    className="flex-1 rounded-lg border border-zinc-200 px-3 py-2 text-[13px] transition-colors focus:border-zinc-500 focus:outline-none"
                    placeholder="留空则不修改密码"
                  />
                  {editForm.password && (
                    <button
                      onClick={() => setEditForm(f => ({ ...f, password: '' }))}
                      className="rounded-lg px-3 py-2 text-[12px] text-rose-600 transition-colors hover:bg-rose-50"
                    >
                      清除
                    </button>
                  )}
                </div>
              </div>

              {/* Role & Status */}
              <div className="grid grid-cols-2 gap-3 border-t border-zinc-100 pt-3">
                <div>
                  <label className="mb-1.5 block text-[11.5px] font-medium text-zinc-600">角色</label>
                  <div className="flex gap-2">
                    <button
                      onClick={() => setEditForm(f => ({ ...f, role: 'user' }))}
                      className={`flex-1 rounded-lg border px-3 py-2 text-[12px] font-medium transition-colors ${
                        editForm.role === 'user'
                          ? 'border-zinc-950 bg-zinc-950 text-white'
                          : 'border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-50'
                      }`}
                    >
                      普通用户
                    </button>
                    <button
                      onClick={() => setEditForm(f => ({ ...f, role: 'admin' }))}
                      disabled={editingUser.username === 'admin'}
                      className={`flex-1 rounded-lg border px-3 py-2 text-[12px] font-medium transition-colors disabled:opacity-50 ${
                        editForm.role === 'admin'
                          ? 'border-zinc-950 bg-zinc-950 text-white'
                          : 'border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-50'
                      }`}
                    >
                      管理员
                    </button>
                  </div>
                </div>
                <div>
                  <label className="mb-1.5 block text-[11.5px] font-medium text-zinc-600">账号状态</label>
                  <div className="flex gap-2">
                    <button
                      onClick={() => setEditForm(f => ({ ...f, is_active: true }))}
                      className={`flex-1 rounded-lg border px-3 py-2 text-[12px] font-medium transition-colors ${
                        editForm.is_active
                          ? 'border-emerald-300 bg-emerald-50 text-emerald-700'
                          : 'border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-50'
                      }`}
                    >
                      正常
                    </button>
                    <button
                      onClick={() => setEditForm(f => ({ ...f, is_active: false }))}
                      disabled={editingUser.username === 'admin'}
                      className={`flex-1 rounded-lg border px-3 py-2 text-[12px] font-medium transition-colors disabled:opacity-50 ${
                        !editForm.is_active
                          ? 'border-rose-300 bg-rose-50 text-rose-700'
                          : 'border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-50'
                      }`}
                    >
                      封禁
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <div className="flex justify-end gap-2.5 border-t border-zinc-100 bg-zinc-50 px-6 py-3.5">
              <button
                onClick={() => setEditingUser(null)}
                className="rounded-lg border border-zinc-200 bg-white px-4 py-1.5 text-[12.5px] font-medium text-zinc-600 transition-colors hover:bg-zinc-100"
              >
                取消
              </button>
              <button
                onClick={handleSaveEdit}
                disabled={saving}
                className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-950 px-4 py-1.5 text-[12.5px] font-medium text-white transition-colors hover:bg-zinc-800 disabled:opacity-70"
              >
                {saving ? (
                  <div className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent" />
                ) : (
                  <Save size={13.5} />
                )}
                保存修改
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Pet Detail Modal */}
      {viewingPet && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-zinc-950/30 p-4 backdrop-blur-[2px]" onClick={(e) => { if (e.target === e.currentTarget) setViewingPet(null); }}>
          <div className="w-full max-w-md overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-xl animate-fade-in-up">
            <div className="flex items-center justify-between border-b border-zinc-100 bg-zinc-50 px-6 py-4">
              <div className="flex items-center gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-zinc-200 bg-white text-2xl">
                  {viewingPet.emoji}
                </div>
                <div>
                  <h3 className="flex items-center gap-2 text-[15px] font-semibold text-zinc-950">
                    {viewingPet.name}
                    {viewingPet.is_legendary && (
                      <span className="rounded border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wider text-amber-700">传说</span>
                    )}
                  </h3>
                  <p className="text-[11px] text-zinc-400">{viewingPet.pet_type_name} · {viewingPet.evolution_name} · {viewingPet.is_sleeping ? '睡眠中' : '清醒'}</p>
                </div>
              </div>
              <button onClick={() => setViewingPet(null)} className="rounded-md p-1.5 text-zinc-400 transition-colors hover:bg-zinc-200/60 hover:text-zinc-800">
                <X size={16} />
              </button>
            </div>

            <div className="max-h-[60vh] space-y-4 overflow-y-auto p-6">
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-[12px]">
                  <span className="font-mono font-semibold text-zinc-900">Lv.{viewingPet.level}</span>
                  <span className="font-mono text-[11px] tabular-nums text-zinc-400">{viewingPet.experience} / {viewingPet.max_experience} EXP</span>
                </div>
                <div className="h-1.5 overflow-hidden rounded-full bg-zinc-100">
                  <div
                    className="h-full rounded-full bg-zinc-900"
                    style={{ width: `${Math.min(100, Math.round((viewingPet.experience / Math.max(1, viewingPet.max_experience)) * 100))}%` }}
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2.5">
                {[
                  { label: '快乐值', value: viewingPet.happiness },
                  { label: '能量值', value: viewingPet.energy },
                  { label: '智力值', value: viewingPet.intelligence },
                  { label: '友谊值', value: viewingPet.friendship },
                ].map(s => (
                  <div key={s.label} className="rounded-lg border border-zinc-200/80 bg-zinc-50 p-3">
                    <p className="text-[11px] text-zinc-500">{s.label}</p>
                    <p className="mt-0.5 font-mono text-[18px] font-semibold tabular-nums text-zinc-950">{s.value}</p>
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-3 gap-3 text-center">
                <div>
                  <p className="font-mono text-[16px] font-semibold tabular-nums text-zinc-950">{viewingPet.total_analyses}</p>
                  <p className="text-[11px] text-zinc-400">分析次数</p>
                </div>
                <div>
                  <p className="font-mono text-[16px] font-semibold tabular-nums text-zinc-950">{viewingPet.total_feeds}</p>
                  <p className="text-[11px] text-zinc-400">喂食次数</p>
                </div>
                <div>
                  <p className="font-mono text-[16px] font-semibold tabular-nums text-zinc-950">{viewingPet.total_plays}</p>
                  <p className="text-[11px] text-zinc-400">玩耍次数</p>
                </div>
              </div>

              <div className="flex items-center justify-between border-t border-zinc-100 pt-3 text-[12px]">
                <span className="inline-flex items-center gap-1.5 text-zinc-500">
                  <Heart size={12} className="text-zinc-400" /> {viewingPet.owner_title || '主人'}
                </span>
                <span className="font-mono text-emerald-700">分析加成 +{Math.round((viewingPet.analysis_bonus || 0) * 100)}%</span>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
