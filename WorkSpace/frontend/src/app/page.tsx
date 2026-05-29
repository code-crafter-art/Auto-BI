import ChatShell from "@/components/chat/ChatShell";
import Header from "@/components/layout/Header";
import Sidebar from "@/components/layout/Sidebar";

export default function Home() {
  return (
    <div className="flex h-screen overflow-hidden bg-slate-50">
      <Sidebar />
      <main className="flex-1 flex flex-col relative min-w-0">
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