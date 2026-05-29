"use client";
import React, { useEffect, useState } from 'react';
import { useAuth } from '@/lib/contexts/AuthContext';
import { getApiBaseUrl } from '@/lib/config';
import { ShieldAlert, Trash2, PowerOff, Power, Users } from 'lucide-react';
import { useRouter } from 'next/navigation';

interface User {
  id: number;
  username: string;
  is_active: boolean;
  created_at: string;
}

export default function AdminPage() {
  const { user } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  useEffect(() => {
    // 权限校验
    if (!user) {
        setLoading(false);
        return;
    }
    if (user.username !== 'admin') {
      router.push('/');
      return;
    }
    fetchUsers();
  }, [user]);

  const fetchUsers = async () => {
    setLoading(true);
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/auth/users`);
      const data = await res.json();
      setUsers(data);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (id: number) => {
    if (!confirm('!!! 危险操作 !!!\n确认永久删除该用户吗？所有关联的数据可能丢失！')) return;
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/auth/users/${id}`, { method: 'DELETE' });
      if (res.ok) fetchUsers();
      else alert('删除失败，' + (await res.json()).detail);
    } catch (e) {
      console.error(e);
    }
  };

  const handleToggleActive = async (id: number) => {
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/auth/users/${id}/toggle-active`, { method: 'PUT' });
      if (res.ok) fetchUsers();
      else alert('操作失败');
    } catch (e) {
      console.error(e);
    }
  };

  if (loading) {
     return <div className="p-12 text-center text-slate-500">加载中...</div>;
  }

  if (!user || user.username !== 'admin') {
    return (
      <div className="flex flex-col items-center justify-center h-64 text-slate-500">
        <ShieldAlert size={64} className="mb-4 text-slate-300" />
        <h2 className="text-xl font-bold text-slate-700 mb-2">无权限访问</h2>
        <p>此面板仅对 <b>admin</b> 账号开放，请返回首页并在右上角登录。</p>
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div className="flex justify-between items-center bg-white p-6 rounded-2xl shadow-sm border border-slate-100">
        <div className="flex items-center gap-4">
          <div className="p-3 bg-indigo-50 text-indigo-600 rounded-xl">
             <Users size={24} />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-slate-800 tracking-tight">账号管理</h1>
            <p className="text-slate-500 text-sm mt-1">管理系统内的注册用户、封禁状态与数据权限</p>
          </div>
        </div>
        <div className="text-right">
           <div className="text-3xl font-black text-slate-800">{users.length}</div>
           <div className="text-xs font-semibold text-slate-400 uppercase tracking-widest mt-1">TOTAL USERS</div>
        </div>
      </div>
      
      <div className="bg-white rounded-2xl shadow-sm border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-slate-50/80 border-b border-slate-200 text-sm font-semibold text-slate-500">
                <th className="px-6 py-4">ID</th>
                <th className="px-6 py-4">用户名</th>
                <th className="px-6 py-4">注册时间</th>
                <th className="px-6 py-4">账户状态</th>
                <th className="px-6 py-4 text-right">管理操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm bg-white">
              {users.length === 0 ? (
                <tr><td colSpan={5} className="p-12 text-center text-slate-400">暂无任何用户</td></tr>
              ) : (
                users.map(u => (
                  <tr key={u.id} className="hover:bg-slate-50/50 transition-colors group">
                    <td className="px-6 py-4 text-slate-400 font-medium">#{u.id}</td>
                    <td className="px-6 py-4 font-bold text-slate-700">
                      {u.username}
                      {u.username === 'admin' && <span className="ml-3 align-middle text-[10px] bg-indigo-100 text-indigo-700 px-2 py-0.5 rounded-full uppercase tracking-wider font-black">Super Admin</span>}
                    </td>
                    <td className="px-6 py-4 text-slate-500">{new Date(u.created_at).toLocaleString()}</td>
                    <td className="px-6 py-4">
                      {u.is_active ? 
                        <span className="inline-flex items-center gap-1.5 text-xs bg-emerald-50 text-emerald-600 px-2.5 py-1 rounded-md font-semibold border border-emerald-100">
                           <span className="w-1.5 h-1.5 rounded-full bg-emerald-500"></span>
                           正常
                        </span> :
                        <span className="inline-flex items-center gap-1.5 text-xs bg-rose-50 text-rose-600 px-2.5 py-1 rounded-md font-semibold border border-rose-100">
                           <span className="w-1.5 h-1.5 rounded-full bg-rose-600"></span>
                           已封禁
                        </span>
                      }
                    </td>
                    <td className="px-6 py-4 text-right text-slate-300">
                      <div className="flex justify-end gap-2 opacity-0 group-hover:opacity-100 transition-opacity">
                        {u.username !== 'admin' ? (
                          <>
                            <button 
                              onClick={() => handleToggleActive(u.id)}
                              className={`p-2 rounded-lg border transition-colors ${u.is_active ? 'text-amber-600 hover:bg-amber-50 border-amber-200 bg-amber-50/50' : 'text-emerald-600 hover:bg-emerald-50 border-emerald-200 bg-emerald-50/50'}`}
                              title={u.is_active ? "暂时封禁账号" : "解封账号"}
                            >
                              {u.is_active ? <PowerOff size={16} /> : <Power size={16} />}
                            </button>
                            <button 
                              onClick={() => handleDelete(u.id)}
                              className="p-2 rounded-lg border border-red-200 text-red-600 hover:bg-red-50 bg-red-50/50 transition-colors"
                              title="永久删除此账号"
                            >
                              <Trash2 size={16} />
                            </button>
                          </>
                        ) : (
                          <span className="text-xs text-slate-400 font-medium px-2 py-1">受保护</span>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
