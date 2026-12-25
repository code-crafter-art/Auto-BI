"use client";
import React, { useEffect, useState, useCallback } from 'react';
import { useAuth } from '@/lib/contexts/AuthContext';
import { getApiBaseUrl } from '@/lib/config';
import { ShieldAlert, Trash2, PowerOff, Power, Users, Search, X, Save, Edit3, Mail, AtSign, UserCircle, Phone, MessageSquare, Crown, User, Shield, PawPrint, Sparkles, Eye, Heart } from 'lucide-react';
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
  plain_password: string | null;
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
  const router = useRouter();

  const fetchUsers = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/auth/users`);
      if (res.ok) setUsers(await res.json());
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, []);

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
      <div className="flex items-center justify-center h-64">
        <div className="flex flex-col items-center gap-3 text-slate-400">
          <div className="w-8 h-8 border-2 border-[#7c3aed] border-t-transparent rounded-full animate-spin" />
          <p className="text-sm">加载中...</p>
        </div>
      </div>
    );
  }

  if (!user || (user.role !== 'admin' && user.username !== 'admin')) {
    return (
      <div className="flex flex-col items-center justify-center h-64 text-slate-500">
        <ShieldAlert size={64} className="mb-4 text-slate-300" />
        <h2 className="text-xl font-bold text-slate-700 mb-2">无权限访问</h2>
        <p>此面板仅对管理员开放</p>
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      {/* Stats bar */}
      <div className="grid grid-cols-4 gap-4">
        <div className="bg-white rounded-xl p-4 border border-slate-200 shadow-sm">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-indigo-50 flex items-center justify-center">
              <Users size={20} className="text-indigo-600" />
            </div>
            <div>
              <p className="text-2xl font-bold text-slate-800">{users.length}</p>
              <p className="text-[11px] text-slate-400 font-medium">总用户数</p>
            </div>
          </div>
        </div>
        <div className="bg-white rounded-xl p-4 border border-slate-200 shadow-sm">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-emerald-50 flex items-center justify-center">
              <Shield size={20} className="text-emerald-600" />
            </div>
            <div>
              <p className="text-2xl font-bold text-slate-800">{users.filter(u => u.is_active).length}</p>
              <p className="text-[11px] text-slate-400 font-medium">活跃用户</p>
            </div>
          </div>
        </div>
        <div className="bg-white rounded-xl p-4 border border-slate-200 shadow-sm">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-amber-50 flex items-center justify-center">
              <PowerOff size={20} className="text-amber-600" />
            </div>
            <div>
              <p className="text-2xl font-bold text-slate-800">{users.filter(u => !u.is_active).length}</p>
              <p className="text-[11px] text-slate-400 font-medium">已封禁</p>
            </div>
          </div>
        </div>
        <div className="bg-white rounded-xl p-4 border border-slate-200 shadow-sm">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-purple-50 flex items-center justify-center">
              <Crown size={20} className="text-purple-600" />
            </div>
            <div>
              <p className="text-2xl font-bold text-slate-800">{users.filter(u => u.role === 'admin').length}</p>
              <p className="text-[11px] text-slate-400 font-medium">管理员</p>
            </div>
          </div>
        </div>
      </div>

      {/* Search & header */}
      <div className="flex items-center justify-between">
        <div className="relative flex-1 max-w-md">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder="搜索用户名、昵称、邮箱..."
            className="w-full pl-9 pr-4 py-2.5 text-sm rounded-xl border border-slate-200 bg-white focus:outline-none focus:ring-2 focus:ring-[#7c3aed]/20 focus:border-[#7c3aed]/40 transition-all"
          />
        </div>
        <button onClick={fetchUsers} className="text-sm text-slate-400 hover:text-[#7c3aed] transition-colors px-3 py-1.5">
          刷新
        </button>
      </div>

      {/* Users table */}
      <div className="bg-white rounded-2xl shadow-sm border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-slate-50/80 border-b border-slate-200 text-xs font-semibold text-slate-500 uppercase tracking-wider">
                <th className="px-5 py-3.5">用户</th>
                <th className="px-5 py-3.5">角色</th>
                <th className="px-5 py-3.5">注册时间</th>
                <th className="px-5 py-3.5">最后活跃</th>
                <th className="px-5 py-3.5">状态</th>
                <th className="px-5 py-3.5">宠物</th>
                <th className="px-5 py-3.5 text-right">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm">
              {filteredUsers.length === 0 ? (
                <tr>
                  <td colSpan={7} className="p-12 text-center text-slate-400">
                    {search ? '未找到匹配的用户' : '暂无任何用户'}
                  </td>
                </tr>
              ) : (
                filteredUsers.map(u => {
                  const isSelf = u.id === user?.id;
                  const isProtected = u.username === 'admin';
                  return (
                    <tr key={u.id} className="hover:bg-slate-50/50 transition-colors group">
                      <td className="px-5 py-3.5">
                        <div className="flex items-center gap-3">
                          <div className="w-9 h-9 rounded-full overflow-hidden bg-[#7c3aed] flex items-center justify-center text-white text-sm font-bold shrink-0">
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
                            <div className="flex items-center gap-2">
                              <span className="font-semibold text-slate-800 truncate">{u.nickname || u.username}</span>
                              {isProtected && (
                                <span className="text-[9px] bg-indigo-100 text-indigo-700 px-1.5 py-0.5 rounded-full font-bold uppercase tracking-wider">Admin</span>
                              )}
                              {isSelf && (
                                <span className="text-[9px] bg-slate-100 text-slate-500 px-1.5 py-0.5 rounded-full">你</span>
                              )}
                            </div>
                            <p className="text-[11px] text-slate-400">@{u.username}</p>
                          </div>
                        </div>
                      </td>
                      <td className="px-5 py-3.5">
                        {u.role === 'admin' ? (
                          <span className="inline-flex items-center gap-1 text-xs text-indigo-600 bg-indigo-50 px-2 py-0.5 rounded-full font-medium">
                            <Crown size={11} /> 管理员
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-xs text-slate-500 bg-slate-100 px-2 py-0.5 rounded-full">
                            <User size={11} /> 用户
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3.5 text-xs text-slate-500">{formatDate(u.created_at)}</td>
                      <td className="px-5 py-3.5 text-xs text-slate-500">{timeAgo(u.last_login)}</td>
                      <td className="px-5 py-3.5">
                        {u.is_active ? (
                          <span className="inline-flex items-center gap-1.5 text-xs bg-emerald-50 text-emerald-600 px-2.5 py-0.5 rounded-full font-medium border border-emerald-100">
                            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" /> 正常
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1.5 text-xs bg-rose-50 text-rose-600 px-2.5 py-0.5 rounded-full font-medium border border-rose-100">
                            <span className="w-1.5 h-1.5 rounded-full bg-rose-500" /> 已封禁
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3.5">
                        {(() => {
                          const isAdminUser = u.role === 'admin';
                          const hasPet = isAdminUser || !!petPerms[u.id];
                          const busy = petBusy === u.id;
                          return (
                            <div className="flex items-center gap-2">
                              {isAdminUser ? (
                                <span className="inline-flex items-center gap-1 text-xs text-purple-600 bg-purple-50 px-2 py-0.5 rounded-full font-medium border border-purple-100">
                                  <PawPrint size={11} /> 默认拥有
                                </span>
                              ) : petPerms[u.id] ? (
                                <span className="inline-flex items-center gap-1 text-xs text-emerald-600 bg-emerald-50 px-2 py-0.5 rounded-full font-medium border border-emerald-100">
                                  <PawPrint size={11} /> 已授权
                                </span>
                              ) : (
                                <span className="inline-flex items-center gap-1 text-xs text-slate-400 bg-slate-100 px-2 py-0.5 rounded-full">
                                  <PawPrint size={11} /> 未授权
                                </span>
                              )}
                              <div className="flex gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                                {!isAdminUser && (
                                  petPerms[u.id] ? (
                                    <button
                                      onClick={() => revokePet(u.id)}
                                      disabled={busy}
                                      className="p-1.5 rounded-lg border border-amber-200 text-amber-600 hover:bg-amber-50 transition-all disabled:opacity-50"
                                      title="撤销养宠物权限"
                                    >
                                      <X size={13} />
                                    </button>
                                  ) : (
                                    <button
                                      onClick={() => grantPet(u.id)}
                                      disabled={busy}
                                      className="p-1.5 rounded-lg border border-emerald-200 text-emerald-600 hover:bg-emerald-50 transition-all disabled:opacity-50"
                                      title="授予养宠物权限"
                                    >
                                      <PawPrint size={13} />
                                    </button>
                                  )
                                )}
                                {hasPet && (
                                  <>
                                    <button
                                      onClick={() => viewPet(u.id)}
                                      disabled={petLoading}
                                      className="p-1.5 rounded-lg border border-slate-200 text-slate-500 hover:text-[#7c3aed] hover:border-[#7c3aed]/30 hover:bg-[#ede9fe]/50 transition-all disabled:opacity-50"
                                      title="查看宠物详情"
                                    >
                                      <Eye size={13} />
                                    </button>
                                    <button
                                      onClick={() => maxLevelPet(u.id)}
                                      disabled={busy}
                                      className="p-1.5 rounded-lg border border-amber-200 text-amber-500 hover:bg-amber-50 transition-all disabled:opacity-50"
                                      title="一键满级（传说形态）"
                                    >
                                      <Sparkles size={13} />
                                    </button>
                                  </>
                                )}
                              </div>
                            </div>
                          );
                        })()}
                      </td>
                      <td className="px-5 py-3.5 text-right">
                        <div className="flex justify-end gap-1.5 opacity-0 group-hover:opacity-100 transition-opacity">
                          {canEdit && (
                            <button
                              onClick={() => openEdit(u)}
                              className="p-2 rounded-lg border border-slate-200 text-slate-500 hover:text-[#7c3aed] hover:border-[#7c3aed]/30 hover:bg-[#ede9fe]/50 transition-all"
                              title="编辑用户信息"
                            >
                              <Edit3 size={14} />
                            </button>
                          )}
                          {canEdit && !isProtected && (
                            <>
                              <button
                                onClick={() => handleToggleActive(u.id)}
                                className={`p-2 rounded-lg border transition-all ${u.is_active ? 'text-amber-600 hover:bg-amber-50 border-amber-200' : 'text-emerald-600 hover:bg-emerald-50 border-emerald-200'}`}
                                title={u.is_active ? '封禁账号' : '解封账号'}
                              >
                                {u.is_active ? <PowerOff size={14} /> : <Power size={14} />}
                              </button>
                              <button
                                onClick={() => handleDelete(u.id)}
                                className="p-2 rounded-lg border border-red-200 text-red-500 hover:bg-red-50 transition-all"
                                title="永久删除"
                              >
                                <Trash2 size={14} />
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

      {/* Edit Modal */}
      {editingUser && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-900/50 backdrop-blur-sm p-4" onClick={(e) => { if (e.target === e.currentTarget) setEditingUser(null); }}>
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-lg overflow-hidden animate-fade-in-up">
            <div className="flex items-center justify-between px-6 py-5 border-b border-slate-100">
              <div className="flex items-center gap-3">
                <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#7c3aed] to-[#a855f7] flex items-center justify-center">
                  <Edit3 size={15} className="text-white" />
                </div>
                <div>
                  <h3 className="text-lg font-bold text-slate-800">编辑用户</h3>
                  <p className="text-[11px] text-slate-400">@{editingUser.username} (ID: {editingUser.id})</p>
                </div>
              </div>
              <button onClick={() => setEditingUser(null)} className="p-1.5 text-slate-400 hover:text-slate-600 hover:bg-slate-100 rounded-lg transition-colors">
                <X size={20} />
              </button>
            </div>

            <div className="p-6 space-y-4 max-h-[60vh] overflow-y-auto">
              {/* Username */}
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-600 flex items-center gap-1.5">
                  <AtSign size={12} className="text-slate-400" /> 用户名
                </label>
                <input
                  type="text"
                  value={editForm.username || ''}
                  onChange={e => setEditForm(f => ({ ...f, username: e.target.value }))}
                  className="w-full px-3.5 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-[#7c3aed]/30 focus:border-[#7c3aed]/50 transition-all text-sm"
                />
              </div>

              {/* Nickname */}
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-600 flex items-center gap-1.5">
                  <UserCircle size={12} className="text-slate-400" /> 昵称
                </label>
                <input
                  type="text"
                  value={editForm.nickname || ''}
                  onChange={e => setEditForm(f => ({ ...f, nickname: e.target.value }))}
                  className="w-full px-3.5 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-[#7c3aed]/30 focus:border-[#7c3aed]/50 transition-all text-sm"
                  placeholder="未设置"
                />
              </div>

              {/* Email & Phone */}
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-slate-600 flex items-center gap-1.5">
                    <Mail size={12} className="text-slate-400" /> 邮箱
                  </label>
                  <input
                    type="email"
                    value={editForm.email || ''}
                    onChange={e => setEditForm(f => ({ ...f, email: e.target.value }))}
                    className="w-full px-3.5 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-[#7c3aed]/30 focus:border-[#7c3aed]/50 transition-all text-sm"
                    placeholder="未设置"
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-slate-600 flex items-center gap-1.5">
                    <Phone size={12} className="text-slate-400" /> 手机号
                  </label>
                  <input
                    type="text"
                    value={editForm.phone || ''}
                    onChange={e => setEditForm(f => ({ ...f, phone: e.target.value }))}
                    className="w-full px-3.5 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-[#7c3aed]/30 focus:border-[#7c3aed]/50 transition-all text-sm"
                    placeholder="未设置"
                  />
                </div>
              </div>

              {/* Bio */}
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-slate-600 flex items-center gap-1.5">
                  <MessageSquare size={12} className="text-slate-400" /> 个人简介
                </label>
                <textarea
                  value={editForm.bio || ''}
                  onChange={e => setEditForm(f => ({ ...f, bio: e.target.value }))}
                  className="w-full px-3.5 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-[#7c3aed]/30 focus:border-[#7c3aed]/50 transition-all text-sm resize-none"
                  rows={2}
                  placeholder="未设置"
                />
              </div>

              {/* Current Password Display */}
              <div className="pt-2 border-t border-slate-100">
                <div className="bg-slate-50 rounded-lg p-3 border border-slate-200">
                  <label className="text-xs font-medium text-slate-500 flex items-center gap-1.5 mb-1.5">
                    🔑 当前密码
                  </label>
                  {editingUser.plain_password ? (
                    <div className="flex items-center gap-2">
                      <code className="text-sm font-mono text-slate-800 bg-white px-2.5 py-1 rounded-md border border-slate-200 select-all">
                        {editingUser.plain_password}
                      </code>
                      <button
                        onClick={() => navigator.clipboard.writeText(editingUser.plain_password || '')}
                        className="text-[10px] text-slate-400 hover:text-[#7c3aed] px-1.5 py-1 rounded hover:bg-[#ede9fe]/50 transition-colors"
                        title="复制密码"
                      >
                        复制
                      </button>
                    </div>
                  ) : (
                    <p className="text-xs text-slate-400 italic">
                      旧账号无明文记录，可通过下方重置密码设置新密码
                    </p>
                  )}
                </div>
              </div>

              {/* Password Reset */}
              <div className="pt-2 border-t border-slate-100">
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-slate-600 flex items-center gap-1.5">
                    <span className="text-xs">✏️</span> 重置密码
                  </label>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={editForm.password || ''}
                      onChange={e => setEditForm(f => ({ ...f, password: e.target.value }))}
                      className="flex-1 px-3.5 py-2 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-[#7c3aed]/30 focus:border-[#7c3aed]/50 transition-all text-sm"
                      placeholder="留空则不修改密码"
                    />
                    {editForm.password && (
                      <button
                        onClick={() => setEditForm(f => ({ ...f, password: '' }))}
                        className="px-3 py-2 text-xs text-red-600 rounded-lg hover:bg-red-50 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500/30"
                      >
                        清除
                      </button>
                    )}
                  </div>
                  <p className="text-[10px] text-slate-400">留空则保持原密码不变</p>
                </div>
              </div>

              {/* Role & Status */}
              <div className="grid grid-cols-2 gap-3 pt-2 border-t border-slate-100">
                <div>
                  <label className="text-xs font-medium text-slate-600 mb-1.5 block">角色</label>
                  <div className="flex gap-2">
                    <button
                      onClick={() => setEditForm(f => ({ ...f, role: 'user' }))}
                      className={`flex-1 px-3 py-2 rounded-lg text-xs font-medium border transition-all ${
                        editForm.role === 'user'
                          ? 'bg-slate-100 border-slate-300 text-slate-700'
                          : 'bg-white border-slate-200 text-slate-500 hover:bg-slate-50'
                      }`}
                    >
                      普通用户
                    </button>
                    <button
                      onClick={() => setEditForm(f => ({ ...f, role: 'admin' }))}
                      disabled={editingUser.username === 'admin'}
                      className={`flex-1 px-3 py-2 rounded-lg text-xs font-medium border transition-all ${
                        editForm.role === 'admin'
                          ? 'bg-indigo-50 border-indigo-300 text-indigo-700'
                          : 'bg-white border-slate-200 text-slate-500 hover:bg-slate-50'
                      }`}
                    >
                      管理员
                    </button>
                  </div>
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600 mb-1.5 block">账号状态</label>
                  <div className="flex gap-2">
                    <button
                      onClick={() => setEditForm(f => ({ ...f, is_active: true }))}
                      className={`flex-1 px-3 py-2 rounded-lg text-xs font-medium border transition-all ${
                        editForm.is_active
                          ? 'bg-emerald-50 border-emerald-300 text-emerald-700'
                          : 'bg-white border-slate-200 text-slate-500 hover:bg-slate-50'
                      }`}
                    >
                      正常
                    </button>
                    <button
                      onClick={() => setEditForm(f => ({ ...f, is_active: false }))}
                      disabled={editingUser.username === 'admin'}
                      className={`flex-1 px-3 py-2 rounded-lg text-xs font-medium border transition-all ${
                        !editForm.is_active
                          ? 'bg-rose-50 border-rose-300 text-rose-700'
                          : 'bg-white border-slate-200 text-slate-500 hover:bg-slate-50'
                      }`}
                    >
                      封禁
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <div className="px-6 py-4 bg-slate-50 border-t border-slate-100 flex justify-end gap-3">
              <button
                onClick={() => setEditingUser(null)}
                className="px-4 py-2 text-sm font-medium text-slate-600 hover:bg-white rounded-lg border border-slate-200 transition-colors"
              >
                取消
              </button>
              <button
                onClick={handleSaveEdit}
                disabled={saving}
                className="px-5 py-2 bg-gradient-to-r from-[#7c3aed] to-[#6d28d9] text-white text-sm font-medium rounded-lg hover:from-[#6d28d9] hover:to-[#5b21b6] transition-all flex items-center gap-2 disabled:opacity-70 shadow-sm"
              >
                {saving ? (
                  <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                ) : (
                  <Save size={15} />
                )}
                保存修改
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Pet Detail Modal */}
      {viewingPet && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-900/50 backdrop-blur-sm p-4" onClick={(e) => { if (e.target === e.currentTarget) setViewingPet(null); }}>
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-md overflow-hidden animate-fade-in-up">
            <div className="flex items-center justify-between px-6 py-5 border-b border-slate-100 bg-gradient-to-r from-[#ede9fe] to-white">
              <div className="flex items-center gap-3">
                <div className="w-12 h-12 rounded-xl bg-white shadow-sm border border-purple-100 flex items-center justify-center text-2xl">
                  {viewingPet.emoji}
                </div>
                <div>
                  <h3 className="text-lg font-bold text-slate-800 flex items-center gap-2">
                    {viewingPet.name}
                    {viewingPet.is_legendary && (
                      <span className="text-[9px] bg-amber-100 text-amber-700 px-1.5 py-0.5 rounded-full font-bold uppercase tracking-wider">传说</span>
                    )}
                  </h3>
                  <p className="text-[11px] text-slate-400">{viewingPet.pet_type_name} · {viewingPet.evolution_name} · {viewingPet.mood_emoji} {viewingPet.is_sleeping ? '睡眠中' : '清醒'}</p>
                </div>
              </div>
              <button onClick={() => setViewingPet(null)} className="p-1.5 text-slate-400 hover:text-slate-600 hover:bg-slate-100 rounded-lg transition-colors">
                <X size={20} />
              </button>
            </div>

            <div className="p-6 space-y-4 max-h-[60vh] overflow-y-auto">
              {/* Level & EXP */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-slate-700">Lv.{viewingPet.level}</span>
                  <span className="text-slate-400">{viewingPet.experience} / {viewingPet.max_experience} EXP</span>
                </div>
                <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
                  <div
                    className="h-full bg-gradient-to-r from-[#7c3aed] to-[#a855f7] rounded-full"
                    style={{ width: `${Math.min(100, Math.round((viewingPet.experience / Math.max(1, viewingPet.max_experience)) * 100))}%` }}
                  />
                </div>
              </div>

              {/* Stats grid */}
              <div className="grid grid-cols-2 gap-3">
                {[
                  { label: '快乐值', value: viewingPet.happiness, icon: '😊' },
                  { label: '能量值', value: viewingPet.energy, icon: '⚡' },
                  { label: '智力值', value: viewingPet.intelligence, icon: '🧠' },
                  { label: '友谊值', value: viewingPet.friendship, icon: '💜' },
                ].map(s => (
                  <div key={s.label} className="bg-slate-50 rounded-lg p-3 border border-slate-100">
                    <p className="text-[11px] text-slate-400 mb-0.5">{s.icon} {s.label}</p>
                    <p className="text-lg font-bold text-slate-800">{s.value}</p>
                  </div>
                ))}
              </div>

              {/* Interaction stats */}
              <div className="grid grid-cols-3 gap-3 text-center">
                <div>
                  <p className="text-lg font-bold text-slate-800">{viewingPet.total_analyses}</p>
                  <p className="text-[11px] text-slate-400">分析次数</p>
                </div>
                <div>
                  <p className="text-lg font-bold text-slate-800">{viewingPet.total_feeds}</p>
                  <p className="text-[11px] text-slate-400">喂食次数</p>
                </div>
                <div>
                  <p className="text-lg font-bold text-slate-800">{viewingPet.total_plays}</p>
                  <p className="text-[11px] text-slate-400">玩耍次数</p>
                </div>
              </div>

              <div className="flex items-center justify-between text-xs pt-3 border-t border-slate-100">
                <span className="inline-flex items-center gap-1.5 text-slate-500">
                  <Heart size={12} className="text-rose-400" /> {viewingPet.owner_title || '主人'}
                </span>
                <span className="text-emerald-600 font-medium">分析加成 +{Math.round((viewingPet.analysis_bonus || 0) * 100)}%</span>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
