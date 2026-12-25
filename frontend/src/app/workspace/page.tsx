'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { ArrowLeft, Database, Maximize2, Minimize2, X } from 'lucide-react';
import PipelinePanel from '@/components/omni/PipelinePanel';
import LocalSqlPanel from '@/components/omni/LocalSqlPanel';
import WorkspacePanel from '@/components/omni/WorkspacePanel';
import InspectorPanel from '@/components/omni/InspectorPanel';
import GeneratedResultsPanel from '@/components/omni/GeneratedResultsPanel';
import HistoryDialog from '@/components/chat/HistoryDialog';
import { useAuth } from '@/lib/contexts/AuthContext';
import { getChatSession, omniExecuteCode, omniListFiles, omniListGenerated, omniPreviewFile } from '@/lib/api/client';
import { createBrowserDemoLocalFile, parseLocalFile } from '@/lib/local/fileParser';
import type {
  ChatImageRef,
  GenFile,
  InterruptPayload,
  LocalFileEntry,
  OmniArtifactRef,
  OmniChatMessage,
  OmniFile,
  OmniTaskOptions,
  PreviewData,
  ReActTraceStep,
  StageId,
  StageStatus,
  TechDetails,
  WorkspaceViewTab,
} from '@/components/omni/types';
import type { ChatHistoryMessage } from '@/lib/api/types';

type StageStatusMap = Record<StageId, StageStatus>;
const idleStages = (): StageStatusMap => ({ understand: 'idle', execute: 'idle', report: 'idle' });

function toArtifacts(files?: string[] | GenFile[]): OmniArtifactRef[] {
  if (!files || !Array.isArray(files)) return [];
  return files.map((item) => {
    const filename = typeof item === 'string' ? item : item.filename;
    const lower = filename.toLowerCase();
    const kind: OmniArtifactRef['kind'] = /\.(png|jpe?g|gif|svg|webp|bmp)$/.test(lower)
      ? 'image'
      : /\.(csv|xlsx?|parquet|json)$/.test(lower)
      ? 'table'
      : 'file';
    return { filename, size: typeof item === 'string' ? undefined : item.size, kind };
  });
}

function historyMessageToWorkspaceMessage(message: ChatHistoryMessage): OmniChatMessage {
  return {
    id: `history-${message.id}`,
    role: message.role,
    type: message.is_error ? 'error' : 'text',
    content: message.content || message.insights || '',
    charts: message.charts || [],
    sqlQuery: message.sql_query || null,
    status: message.is_error ? 'error' : 'done',
  };
}

export default function OmniPage() {
  const router = useRouter();
  const { user, isInitialized, token } = useAuth();
  const authHeaders = useCallback((): Record<string, string> => (token ? { Authorization: `Bearer ${token}` } : {}), [token]);
  const abortControllerRef = useRef<AbortController | null>(null);

  const [files, setFiles] = useState<OmniFile[]>([]);
  const [localFiles, setLocalFiles] = useState<LocalFileEntry[]>([]);
  const [zeroUploadMode, setZeroUploadMode] = useState(true);
  const [activeTab, setActiveTab] = useState<WorkspaceViewTab>('chat');
  const [selectedLocalFileObj, setSelectedLocalFileObj] = useState<File | null>(null);
  const [generatedFiles, setGeneratedFiles] = useState<GenFile[]>([]);
  const [selectedFile, setSelectedFile] = useState<{ filename: string } | null>(null);
  const [preview, setPreview] = useState<PreviewData | null>(null);
  const [executableCode, setExecutableCode] = useState('');
  const [techDetails, setTechDetails] = useState<TechDetails>({});
  const [messages, setMessages] = useState<OmniChatMessage[]>([]);
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [streamingStatus, setStreamingStatus] = useState('');
  const [stageStatuses, setStageStatuses] = useState<StageStatusMap>(idleStages);
  const [selectedFilenames, setSelectedFilenames] = useState<string[]>([]);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [inspectorOpen, setInspectorOpen] = useState(false); // Collapsed by default for generous canvas!
  const [inspectorWide, setInspectorWide] = useState(false);
  const [externalDraft, setExternalDraft] = useState<string | null>(null);

  const loadFiles = useCallback(async () => {
    try {
      const data = await omniListFiles();
      const nextFiles: OmniFile[] = data.files || [];
      setFiles(nextFiles);
      setSelectedFilenames((prev) => prev.filter((fn) => nextFiles.some((f) => f.filename === fn)));
    } catch {
      // ignore
    }
  }, []);

  const loadGenerated = useCallback(async () => {
    try {
      const data = await omniListGenerated();
      setGeneratedFiles(data.files || []);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    if (!isInitialized) return;
    if (!user) {
      router.replace('/');
      return;
    }
    const t = window.setTimeout(() => {
      void Promise.all([loadFiles(), loadGenerated()]);
    }, 0);
    return () => window.clearTimeout(t);
  }, [isInitialized, user, loadFiles, loadGenerated, router]);

  const updateAssistant = useCallback((id: string, patch: Partial<OmniChatMessage>) => {
    setMessages((prev) => prev.map((m) => (m.id === id ? { ...m, ...patch } : m)));
  }, []);

  async function runStream(
    assistantId: string,
    payload: { query: string; options: OmniTaskOptions; threadId?: string | null; resume?: string | null },
    controller: AbortController
  ) {
    try {
      const res = await fetch('/api/omni/analyze/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders() },
        body: JSON.stringify({
          query: payload.query,
          files: Array.from(new Set(selectedFilenames)),
          mode: payload.options.mode,
          workspace_mode: payload.options.workspaceMode,
          output_type: payload.options.outputType,
          allow_web_search: payload.options.allowWebSearch,
          session_id: currentSessionId,
          thread_id: payload.threadId || currentSessionId,
          resume: payload.resume ?? null,
        }),
        signal: controller.signal,
      });
      if (!res.ok || !res.body) throw new Error((await res.text().catch(() => '')) || `HTTP ${res.status}`);

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let content = '';
      let activeThreadId = payload.threadId || currentSessionId;
      let artifacts: OmniArtifactRef[] = [];
      let localTech: TechDetails = {};

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          try {
            const data = JSON.parse(line.slice(6));
            if (typeof data.session_id === 'string' && data.session_id) setCurrentSessionId(data.session_id);
            if (typeof data.thread_id === 'string' && data.thread_id) activeThreadId = data.thread_id;

            if (data.type === 'status') {
              setStreamingStatus(data.message || '');
              if (data.stage) setStageStatuses((prev) => ({ ...prev, [data.stage as StageId]: 'active' }));
            }

            if (data.type === 'react_thought' && data.thought) {
              localTech = { ...localTech, reactThoughts: [...(localTech.reactThoughts || []), String(data.thought)] };
              setTechDetails(localTech);
            }

            if (data.type === 'react_trace' && Array.isArray(data.trace)) {
              localTech = { ...localTech, reactTrace: data.trace as ReActTraceStep[] };
              setTechDetails(localTech);
              updateAssistant(assistantId, { techDetails: localTech });
            }

            if (data.type === 'interrupt' && data.payload) {
              const intr = data.payload as InterruptPayload;
              updateAssistant(assistantId, {
                content: intr.question || '请确认分析口径',
                interrupt: intr,
                threadId: activeThreadId,
                status: 'done',
              });
              setStreamingStatus('等待确认');
            }

            if (data.type === 'stage' && data.stage === 'execute') {
              if (Array.isArray(data.generated_files)) artifacts = toArtifacts(data.generated_files);
              const plotImages: ChatImageRef[] = Array.isArray(data.plots)
                ? data.plots.filter(Boolean).map((b64: string, idx: number) => ({
                    src: `data:image/png;base64,${b64}`,
                    title: `图 ${idx + 1}`,
                  }))
                : [];
              if (data.executable_code) setExecutableCode(data.executable_code);
              localTech = {
                ...localTech,
                code: data.executable_code || localTech.code,
                stdout: data.stdout ?? localTech.stdout,
                stderr: data.stderr ?? localTech.stderr,
                sqlQuery: data.sql_query ?? localTech.sqlQuery,
                engineUsed: data.engine_used ?? localTech.engineUsed,
                sandboxMode: data.sandbox_mode ?? localTech.sandboxMode,
                guardrailBlocked: Boolean(data.guardrail_blocked),
                ragHits: data.rag_hits ?? localTech.ragHits,
                totalTokens: data.total_tokens ?? localTech.totalTokens,
              };
              setTechDetails(localTech);
              updateAssistant(assistantId, {
                artifacts,
                ...(plotImages.length ? { chartImages: plotImages } : {}),
                charts: data.charts || [],
                sqlQuery: data.sql_query || null,
                sqlColumns: data.sql_columns || [],
                sqlRows: data.sql_rows || [],
                sqlRowCount: data.sql_row_count ?? 0,
                subResults: Array.isArray(data.sub_results) ? data.sub_results : [],
                engineUsed: data.engine_used || null,
                sandboxMode: data.sandbox_mode || null,
                guardrailBlocked: Boolean(data.guardrail_blocked),
                ragHits: data.rag_hits || [],
                followUpQuestions: data.follow_up_questions || [],
                originalQuery: payload.query,
                techDetails: localTech,
              });
            }

            if (data.type === 'token' && data.text) {
              content += String(data.text);
              updateAssistant(assistantId, { content, status: 'active' });
            }

            if (data.type === 'done') {
              if (typeof data.execution_time === 'number') localTech = { ...localTech, executionTime: data.execution_time };
              if (typeof data.total_tokens === 'number') localTech = { ...localTech, totalTokens: data.total_tokens };
              setTechDetails(localTech);
              if (!data.interrupted) updateAssistant(assistantId, { status: 'done', artifacts, techDetails: localTech });
              break;
            }

            if (data.type === 'error') {
              updateAssistant(assistantId, {
                type: 'error',
                status: 'error',
                content: `执行失败：${data.message || '未知错误'}`,
              });
            }
          } catch {
            // ignore
          }
        }
      }
      await loadGenerated();
    } catch (err) {
      const e = err as { name?: string; message?: string };
      if (e?.name !== 'AbortError') {
        updateAssistant(assistantId, { type: 'error', status: 'error', content: `请求失败：${e?.message || '未知错误'}` });
      }
    } finally {
      setLoading(false);
      abortControllerRef.current = null;
    }
  }

  const startNewTurn = (query: string, options: OmniTaskOptions, threadId?: string | null, resume?: string | null) => {
    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;

    const uid = `u-${Date.now()}`;
    const aid = `a-${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      { id: uid, role: 'user', type: 'text', content: resume ? `确认口径：${resume}` : query },
      { id: aid, role: 'assistant', type: 'text', content: '', status: 'active', originalQuery: query },
    ]);
    setLoading(true);
    setStreamingStatus('正在路由与检索语义层...');
    setStageStatuses({ understand: 'active', execute: 'idle', report: 'idle' });
    setTechDetails({});
    setExecutableCode('');
    void runStream(aid, { query, options, threadId, resume }, controller);
  };

  const handleRunCode = async (code: string) => {
    setLoading(true);
    try {
      const data = await omniExecuteCode(code);
      const artifacts = toArtifacts(data.generated_files || []);
      const plots: ChatImageRef[] = Array.isArray(data.plots)
        ? data.plots.map((b64: string, i: number) => ({ src: `data:image/png;base64,${b64}`, title: `图 ${i + 1}` }))
        : [];
      setMessages((prev) => [
        ...prev,
        {
          id: `run-${Date.now()}`,
          role: 'assistant',
          type: data.success ? 'text' : 'error',
          content: data.success ? 'Python 代码已重新执行完成。' : `执行失败：${data.stderr || data.error || ''}`,
          artifacts,
          chartImages: plots,
          sandboxMode: data.sandbox_mode || null,
          techDetails: { code, stdout: data.stdout || '', stderr: data.stderr || '', sandboxMode: data.sandbox_mode || null },
          status: data.success ? 'done' : 'error',
        },
      ]);
      await loadGenerated();
    } finally {
      setLoading(false);
    }
  };

  const handlePreviewFile = useCallback(async (filename: string) => {
    const data = await omniPreviewFile(filename);
    setSelectedLocalFileObj(null);
    setSelectedFile({ filename });
    setPreview(data);
    setInspectorOpen(true);
  }, []);

  const handleAddLocalFiles = useCallback(async (incoming: File[]) => {
    const existing = new Set(localFiles.map((f) => f.tableName));
    const parsed: LocalFileEntry[] = [];
    for (const file of incoming) {
      const entry = await parseLocalFile(file, existing);
      existing.add(entry.tableName);
      parsed.push(entry);
    }
    if (parsed.length) {
      setLocalFiles((prev) => [...parsed, ...prev]);
      setSelectedLocalFileObj(parsed[0].file);
      setSelectedFile({ filename: parsed[0].filename });
      setPreview(parsed[0].preview);
      setInspectorOpen(true);
    }
  }, [localFiles]);

  const handleLoadDemoLocal = useCallback(async (): Promise<LocalFileEntry> => {
    const existing = new Set(localFiles.map((f) => f.tableName));
    const demo = await createBrowserDemoLocalFile(existing);
    setLocalFiles((prev) => [demo, ...prev]);
    setSelectedLocalFileObj(demo.file);
    setSelectedFile({ filename: demo.filename });
    setPreview(demo.preview);
    return demo;
  }, [localFiles]);

  const handleRemoveLocalFile = useCallback((id: string) => {
    setLocalFiles((prev) => {
      const target = prev.find((f) => f.id === id);
      if (target?.localUrl) URL.revokeObjectURL(target.localUrl);
      if (target && selectedFile?.filename === target.filename) {
        setSelectedFile(null);
        setPreview(null);
        setSelectedLocalFileObj(null);
      }
      return prev.filter((f) => f.id !== id);
    });
  }, [selectedFile?.filename]);

  const localFilesRef = useRef<LocalFileEntry[]>([]);
  useEffect(() => {
    localFilesRef.current = localFiles;
  }, [localFiles]);
  useEffect(() => {
    return () => {
      for (const f of localFilesRef.current) {
        if (f.localUrl) URL.revokeObjectURL(f.localUrl);
      }
    };
  }, []);

  if (!isInitialized || !user) {
    return (
      <div className="flex h-screen items-center justify-center bg-white text-[13px] text-zinc-400">
        Loading workspace...
      </div>
    );
  }

  const sidebarProps = {
    files,
    localFiles,
    zeroUploadMode,
    onToggleZeroUpload: (v: boolean) => setZeroUploadMode(v),
    onAddLocalFiles: handleAddLocalFiles,
    onSelectLocalFile: (lf: LocalFileEntry) => {
      setSelectedLocalFileObj(lf.file);
      setSelectedFile({ filename: lf.filename });
      setPreview(lf.preview);
      setInspectorOpen(true);
      setMobileSidebarOpen(false);
    },
    onRemoveLocalFile: handleRemoveLocalFile,
    onOpenLocalSql: () => {
      setActiveTab('sql');
      setMobileSidebarOpen(false);
    },
    selectedFilenames,
    onFilesChange: () => {
      void loadFiles();
      void loadGenerated();
    },
    onSelectFile: (f: OmniFile, p: PreviewData) => {
      setSelectedLocalFileObj(null);
      setSelectedFile({ filename: f.filename });
      setPreview(p);
      setInspectorOpen(true);
      setMobileSidebarOpen(false);
    },
    onToggleTaskFile: (fn: string) =>
      setSelectedFilenames((prev) => (prev.includes(fn) ? prev.filter((x) => x !== fn) : [...prev, fn])),
    onUploadedFilesSelected: (uploaded: OmniFile[]) =>
      setSelectedFilenames((prev) => Array.from(new Set([...prev, ...uploaded.map((u) => u.filename)]))),
    onClearTaskFiles: () => setSelectedFilenames([]),
    onSelectAllTaskFiles: () => setSelectedFilenames(files.map((f) => f.filename)),
    onInvertTaskFiles: () =>
      setSelectedFilenames((prev) => files.map((f) => f.filename).filter((fn) => !prev.includes(fn))),
    onNewSession: () => {
      abortControllerRef.current?.abort();
      setActiveTab('chat');
      setCurrentSessionId(null);
      setMessages([]);
      setExecutableCode('');
      setTechDetails({});
      setStageStatuses(idleStages());
      setMobileSidebarOpen(false);
    },
    onOpenHistory: () => {
      setHistoryOpen(true);
      setMobileSidebarOpen(false);
    },
    onQuickPrompt: (p: string) => {
      setActiveTab('chat');
      setExternalDraft(p);
      setMobileSidebarOpen(false);
    },
  };

  return (
    <div className="flex h-screen overflow-hidden bg-[#f2f4f7] text-zinc-950">
      {/* Collapsible Left Context Rail (252px desktop, seamless mist shell) */}
      {sidebarOpen && (
        <div className="hidden h-full w-[252px] shrink-0 md:block">
          <WorkspacePanel {...sidebarProps} onCollapse={() => setSidebarOpen(false)} />
        </div>
      )}

      {/* Mobile Left Drawer */}
      {mobileSidebarOpen && (
        <div
          className="fixed inset-0 z-50 flex bg-slate-950/30 backdrop-blur-[2px] md:hidden"
          onClick={(e) => {
            if (e.target === e.currentTarget) setMobileSidebarOpen(false);
          }}
        >
          <div className="h-full w-[272px] max-w-[84vw] shadow-2xl">
            <WorkspacePanel {...sidebarProps} onCollapse={() => setMobileSidebarOpen(false)} />
          </div>
        </div>
      )}

      {/* Inset Elevated Center Workspace Sheet (Linear / Raycast / Hex feel) */}
      <main className={`flex min-w-0 flex-1 flex-col overflow-hidden md:py-2 ${sidebarOpen ? "md:pr-2" : "md:px-2"} ${inspectorOpen ? "lg:pr-2" : ""}`}>
        <div className="flex h-full min-h-0 flex-col overflow-hidden bg-white md:rounded-2xl md:border md:border-zinc-200/85 md:shadow-[0_2px_10px_-3px_rgba(15,23,42,0.06),0_1px_0_rgba(255,255,255,0.8)_inset]">
          {activeTab !== 'chat' && (
            <header className="flex h-[52px] shrink-0 items-center justify-between gap-3 border-b border-zinc-200/80 bg-white px-4">
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => setActiveTab('chat')}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-2.5 py-1 text-[12px] font-medium text-zinc-700 transition-colors hover:bg-zinc-50 hover:text-zinc-950"
                >
                  <ArrowLeft size={13} /> 返回对话
                </button>
                <span className="h-4 w-px bg-zinc-200" />
                <span className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-zinc-900">
                  <Database size={14} className="text-emerald-600" /> 本地 SQL 预览
                </span>
              </div>
              <span className="hidden rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 font-mono text-[10px] font-medium text-emerald-700 sm:inline-flex">
                浏览器本地运行 · 零上传
              </span>
            </header>
          )}

          <div className={activeTab === 'chat' ? 'flex min-h-0 flex-1 flex-col' : 'hidden'}>
        <PipelinePanel
          onSendMessage={(q, opts) => startNewTurn(q, opts)}
          onResumeInterrupt={(tid, ans, orig, opts) => startNewTurn(orig, opts, tid, ans)}
          onCancel={() => {
            abortControllerRef.current?.abort();
            setLoading(false);
            setStreamingStatus('已停止');
          }}
          onRunCode={(code) => void handleRunCode(code)}
          loading={loading}
          streamingStatus={streamingStatus}
          stageStatuses={stageStatuses}
          messages={messages}
          executableCode={executableCode}
          techDetails={techDetails}
          contextFilenames={selectedFilenames}
          sessionId={currentSessionId}
          sidebarOpen={sidebarOpen}
          onToggleSidebar={() => {
            if (typeof window !== 'undefined' && window.innerWidth < 768) {
              setMobileSidebarOpen((v) => !v);
            } else {
              setSidebarOpen((v) => !v);
            }
          }}
          inspectorOpen={inspectorOpen}
          onToggleInspector={() => setInspectorOpen((v) => !v)}
          onRegenerate={(anchorId, opts) => {
            const idx = messages.findIndex((m) => m.id === anchorId);
            if (idx === -1) return;
            const userMsg = messages[idx].role === 'user' ? messages[idx] : messages[idx - 1];
            if (userMsg?.role === 'user') startNewTurn(userMsg.content, opts);
          }}
          externalDraft={externalDraft}
          onConsumeExternalDraft={() => setExternalDraft(null)}
        />
          </div>

          {activeTab === 'sql' && (
            <LocalSqlPanel
              localFiles={localFiles}
              onLoadDemo={handleLoadDemoLocal}
              onSwitchToUpload={() => setSidebarOpen(true)}
            />
          )}
        </div>
      </main>

      {/* Slide-open Right Inspector Sheet (Desktop + Mobile overlay) */}
      {inspectorOpen && (
        <>
          <div className={`hidden h-full shrink-0 py-2 pr-2 transition-[width] duration-200 lg:flex ${inspectorWide || preview?.kind === 'pdf' ? 'w-[540px] max-w-[46vw]' : 'w-[368px]'}`}>
            <aside className="flex h-full w-full flex-col overflow-hidden rounded-2xl border border-zinc-200/85 bg-white shadow-[0_2px_10px_-3px_rgba(15,23,42,0.06)]">
              <div className="flex h-[52px] shrink-0 items-center justify-between border-b border-zinc-200/70 bg-[#fafbfc] px-4">
                <span className="text-[12.5px] font-semibold text-zinc-900">数据检查器</span>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => setInspectorWide((v) => !v)}
                    className="rounded-md p-1 text-zinc-400 transition-colors hover:bg-zinc-200/60 hover:text-zinc-800"
                    title={inspectorWide ? '恢复窄栏' : '加宽预览'}
                  >
                    {inspectorWide ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
                  </button>
                  <button
                    type="button"
                    onClick={() => setInspectorOpen(false)}
                    className="rounded-md p-1 text-zinc-400 transition-colors hover:bg-zinc-200/60 hover:text-zinc-800"
                    title="关闭检查器"
                  >
                    <X size={15} />
                  </button>
                </div>
              </div>
              <div className="min-h-0 flex-1 overflow-hidden border-b border-zinc-200/70">
                <InspectorPanel
                  selectedFile={selectedFile}
                  preview={preview}
                  localFile={selectedLocalFileObj}
                  generatedFiles={generatedFiles}
                  onSelectGenerated={(fn) => void handlePreviewFile(fn)}
                />
              </div>
              <div className="h-[210px] shrink-0 overflow-hidden">
                <GeneratedResultsPanel files={generatedFiles} onSelectFile={(f) => void handlePreviewFile(f.filename)} />
              </div>
            </aside>
          </div>

          <div
            className="fixed inset-0 z-50 flex justify-end bg-zinc-950/30 backdrop-blur-[1px] lg:hidden"
            onClick={(e) => {
              if (e.target === e.currentTarget) setInspectorOpen(false);
            }}
          >
            <aside className="flex h-full w-[360px] max-w-[90vw] flex-col border-l border-zinc-200/90 bg-white shadow-xl">
              <div className="flex h-[52px] shrink-0 items-center justify-between border-b border-zinc-200/80 px-4">
                <span className="text-[12.5px] font-semibold text-zinc-900">数据检查器</span>
                <button
                  type="button"
                  onClick={() => setInspectorOpen(false)}
                  className="rounded-md p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-800"
                >
                  <X size={15} />
                </button>
              </div>
              <div className="min-h-0 flex-1 overflow-hidden border-b border-zinc-200/80">
                <InspectorPanel
                  selectedFile={selectedFile}
                  preview={preview}
                  localFile={selectedLocalFileObj}
                  generatedFiles={generatedFiles}
                  onSelectGenerated={(fn) => void handlePreviewFile(fn)}
                />
              </div>
              <div className="h-[200px] shrink-0 overflow-hidden">
                <GeneratedResultsPanel files={generatedFiles} onSelectFile={(f) => void handlePreviewFile(f.filename)} />
              </div>
            </aside>
          </div>
        </>
      )}

      <HistoryDialog
        isOpen={historyOpen}
        onClose={() => setHistoryOpen(false)}
        onSelectConversation={(sid) => {
          void getChatSession(sid).then((detail) => {
            setActiveTab('chat');
            setCurrentSessionId(sid);
            setMessages((detail.messages || []).map(historyMessageToWorkspaceMessage));
            setStageStatuses(idleStages());
            setTechDetails({});
          });
        }}
      />
    </div>
  );
}
