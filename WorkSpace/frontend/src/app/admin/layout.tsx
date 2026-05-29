export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <header className="h-16 bg-slate-900 text-white flex items-center px-6 shrink-0 shadow-md justify-between">
        <div className="font-bold text-lg tracking-wide flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center font-black">BI</div>
          Auto-BI Administrator
        </div>
        <a href="/" className="text-sm text-slate-300 hover:text-white transition-colors">返回工作站</a>
      </header>
      <main className="flex-1 p-6 overflow-y-auto">
        {children}
      </main>
    </div>
  );
}
