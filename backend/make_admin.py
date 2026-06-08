import os

def write_file(filepath, content):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content.strip() + '\n')

write_file('src/app/admin/layout.tsx', '''
export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <header className="h-16 bg-slate-900 text-white flex items-center px-6 shrink-0 shadow-md">
        <div className="font-bold text-lg tracking-wide flex items-center gap-2">
          <div className="w-8 h-8 rounded bg-blue-600 flex items-center justify-center">BI</div>
          Admin 控制台
        </div>
      </header>
      <main className="flex-1 p-6 overflow-y-auto">
        {children}
      </main>
    </div>
  );
}
''')

write_file('src/app/admin/page.tsx', '''
"use client";
import React, { useEffect, useState } from 'react';
import { useAuth } from '@/lib/contexts/AuthContext';
import { getApiBaseUrl } from '@/lib/api/normalize';
import { ShieldAlert, Trash2, PowerOff, Power } from 'lucide-react';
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
    // 强制只能 admin 用户访问
    if (!user) return;
    if (user.username !== 'admin') {
      router.push('/');
      return;
    }
    fetchUsers();
  }, [user]);

  const fetchUsers = async () => {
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
    if (!confirm('确认删除该用户吗？')) return;
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/auth/users/${id}`, { method: 'DELETE' });
      if (res.ok) fetchUsers();
      else alert('删除失败，可能不能删除管理员');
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

  if (!user || user.username !== 'admin') {
    return (
      <div className="flex flex-col items-center justify-center h-64 text-slate-500">
        <ShieldAlert size={48} className="mb-4 text-slate-300" />
        <p>无权限访问。请使用 admin 账号登录。</p>
      </div>
    );
  }

  return (
    <div className="max-w-6xl mx-auto">
      <div className="flex justify-between items-center mb-6">
        <h1 className="text-2xl font-bold text-slate-800">账号管理面板</h1>
      </div>
      
      <div className="bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-sm font-medium text-slate-600">
                <th className="px-6 py-4">ID</th>
                <th className="px-6 py-4">用户名</th>
                <th className="px-6 py-4">注册时间</th>
                <th className="px-6 py-4">状态</th>
                <th className="px-6 py-4 text-right">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm bg-white">
              {loading ? (
                <tr><td colSpan={5} className="p-8 text-center text-slate-400">加载中...</td></tr>
              ) : users.length === 0 ? (
                <tr><td colSpan={5} className="p-8 text-center text-slate-400">暂无用户</td></tr>
              ) : (
                users.map(u => (
                  <tr key={u.id} className="hover:bg-slate-50/50">
                    <td className="px-6 py-4 text-slate-500">#{u.id}</td>
                    <td className="px-6 py-4 font-medium text-slate-800">
                      {u.username}
                      {u.username === 'admin' && <span className="ml-2 text-xs bg-indigo-100 text-indigo-700 px-2 py-0.5 rounded-full">超级管理员</span>}
                    </td>
                    <td className="px-6 py-4 text-slate-500">{new Date(u.created_at).toLocaleString()}</td>
                    <td className="px-6 py-4">
                      {u.is_active ? 
                        <span className="text-xs bg-emerald-100 text-emerald-700 px-2 py-1 rounded-full font-medium">正常</span> :
                        <span className="text-xs bg-rose-100 text-rose-700 px-2 py-1 rounded-full font-medium">禁用</span>
                      }
                    </td>
                    <td className="px-6 py-4 text-right">
                      <div className="flex justify-end gap-2">
                        {u.username !== 'admin' && (
                          <>
                            <button 
                              onClick={() => handleToggleActive(u.id)}
                              className={`p-1.5 rounded-lg border transition-colors ${u.is_active ? 'text-amber-600 hover:bg-amber-50 border-amber-200' : 'text-emerald-600 hover:bg-emerald-50 border-emerald-200'}`}
                              title={u.is_active ? "禁用账号" : "启用账号"}
                            >
                              {u.is_active ? <PowerOff size={16} /> : <Power size={16} />}
                            </button>
                            <button 
                              onClick={() => handleDelete(u.id)}
                              className="p-1.5 rounded-lg border border-red-200 text-red-600 hover:bg-red-50 transition-colors"
                              title="删除此账号"
                            >
                              <Trash2 size={16} />
                            </button>
                          </>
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
''')

print("Admin pages generated successfully!")
