'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Eye, FileText, X } from 'lucide-react';
import PipelinePanel from '@/components/omni/PipelinePanel';
import FloatingPet from '@/components/pet/FloatingPet';
import { usePet } from '@/lib/hooks/usePet';
import WorkspacePanel from '@/components/omni/WorkspacePanel';
import InspectorPanel from '@/components/omni/InspectorPanel';
import GeneratedResultsPanel from '@/components/omni/GeneratedResultsPanel';
import HistoryDialog from '@/components/chat/HistoryDialog';
import { useAuth } from '@/lib/contexts/AuthContext';
import { getChatSession, omniExecuteCode, omniListFiles, omniListGenerated, omniPreviewFile } from '@/lib/api/client';
import type { ChatImageRef, OmniChatMessage, GenFile, OmniArtifactRef, OmniFile, OmniTaskOptions, PreviewData, StageId, StageStatus, TechDetails } from '@/components/omni/types';
import type { ChatHistoryMessage } from '@/lib/api/types';

type StageStatusMap = Record<StageId, StageStatus>;
type PanelSizes = { left: number; center: number; right: number };
type WorkspaceLoadErrors = { files?: string; generated?: string };

const DEFAULT_PANEL_SIZES: PanelSizes = { left: 18, center: 57, right: 25 };
const PANEL_SIZES_STORAGE_KEY = 'autobi_workspace_panel_sizes';

const idleStages = (): StageStatusMap => ({ understand: 'idle', execute: 'idle', report: 'idle' });

function parseStoredPanelSizes(value: string | null): PanelSizes | null {
  if (!value) return null;
  try {
    const parsed = JSON.parse(value) as Partial<PanelSizes>;
    const { left, center, right } = parsed;
    if (
      typeof left !== 'number' ||
      typeof center !== 'number' ||
      typeof right !== 'number' ||
      left < 10 || left > 40 ||
      center < 30 || center > 70 ||
      right < 10 || right > 60 ||
      Math.abs(left + center + right - 100) > 1
    ) {
      return null;
    }
    return { left, center, right };
  } catch {
    return null;
  }
}

function readStoredPanelSizes(): PanelSizes | null {
  try {
    return parseStoredPanelSizes(localStorage.getItem(PANEL_SIZES_STORAGE_KEY));
  } catch {
    return null;
  }
}

function writeStoredPanelSizes(sizes: PanelSizes) {
  try {
    localStorage.setItem(PANEL_SIZES_STORAGE_KEY, JSON.stringify(sizes));
  } catch {
    // Storage may be unavailable in private mode or full quota; the workspace should still run.
  }
}

function getWorkspaceLoadError(area: 'files' | 'generated') {
  return area === 'files'
    ? '无法加载数据文件，请检查后端服务或稍后重试'
    : '无法加载生成结果，请检查后端服务或稍后重试';
}

function toArtifacts(files?: string[] | GenFile[]): OmniArtifactRef[] {
  if (!files || !Array.isArray(files)) return [];
  return files.map((item) => {
    const filename = typeof item === 'string' ? item : item.filename;
    const lower = filename.toLowerCase();
    const kind: OmniArtifactRef['kind'] = /\.(png|jpe?g|gif|svg|webp|bmp)$/.test(lower)
      ? 'image'
      : /\.(csv|xlsx?|json)$/.test(lower)
      ? 'table'
      : 'file';
    return {
      filename,
      size: typeof item === 'string' ? undefined : item.size,
      kind,
    };
  });
}

function historyMessageToWorkspaceMessage(message: ChatHistoryMessage): OmniChatMessage {
  const artifacts = toArtifacts(
    Array.from(new Set((message.content || '').match(/[\w.()\-一-鿿 ]+\.(?:csv|xlsx?|json|md|txt|png|jpe?g|webp)/gi) || [])),
  );
  return {
    id: `history-${message.id}`,
    role: message.role,
    type: message.is_error ? 'error' : 'text',
    content: message.content || message.insights || '',
    status: message.is_error ? 'error' : 'done',
    artifacts: artifacts.length ? artifacts : undefined,
  };
}

export default function OmniPage() {
  const router = useRouter();
  const { user, isInitialized, token } = useAuth();
  const { hasPermission, petData } = usePet();
  const authHeaders = useCallback((): Record<string, string> => {
    if (!token) return {};
    return { Authorization: `Bearer ${token}` };
  }, [token]);
  const containerRef = useRef<HTMLDivElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  const [files, setFiles] = useState<OmniFile[]>([]);
  const [generatedFiles, setGeneratedFiles] = useState<GenFile[]>([]);
  const [workspaceLoadErrors, setWorkspaceLoadErrors] = useState<WorkspaceLoadErrors>({});
  const [selectedFile, setSelectedFile] = useState<{ filename: string } | null>(null);
  const [preview, setPreview] = useState<PreviewData | null>(null);
  const [executableCode, setExecutableCode] = useState('');
  const [techDetails, setTechDetails] = useState<TechDetails>({});
  const [showTechDetails, setShowTechDetails] = useState(false);
  const [reactThoughts, setReactThoughts] = useState<string[]>([]);
  const [reactTrace, setReactTrace] = useState<import('@/components/omni/types').ReActTraceStep[]>([]);
  const [showReactTrace, setShowReactTrace] = useState(false);
  const [messages, setMessages] = useState<OmniChatMessage[]>([]);
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [streamingStatus, setStreamingStatus] = useState('');
  const [stageStatuses, setStageStatuses] = useState<StageStatusMap>(idleStages);
  const [selectedFilenames, setSelectedFilenames] = useState<string[]>([]);
  const [sizes, setSizes] = useState<PanelSizes>(DEFAULT_PANEL_SIZES);
  const [panelSizesReady, setPanelSizesReady] = useState(false);
  const [dragging, setDragging] = useState<string | null>(null);
  const [mobileResultsOpen, setMobileResultsOpen] = useState(false);
  const [mobileResultsView, setMobileResultsView] = useState<'preview' | 'generated'>('preview');

  const loadGenerated = useCallback(async () => {
    try {
      const data = await omniListGenerated();
      setGeneratedFiles(data.files || []);
      setWorkspaceLoadErrors((prev) => ({ ...prev, generated: undefined }));
    } catch (error) {
      console.error('Failed to load generated files:', error);
      setWorkspaceLoadErrors((prev) => ({ ...prev, generated: getWorkspaceLoadError('generated') }));
    }
  }, []);

  const loadFiles = useCallback(async () => {
    try {
      const data = await omniListFiles();
      const nextFiles: OmniFile[] = data.files || [];
      const availableNames = nextFiles.map((f) => f.filename);
      setFiles(nextFiles);
      setSelectedFilenames((prev) => prev.filter((filename) => availableNames.includes(filename)));
      setWorkspaceLoadErrors((prev) => ({ ...prev, files: undefined }));
    } catch (error) {
      console.error('Failed to load files:', error);
      setWorkspaceLoadErrors((prev) => ({ ...prev, files: getWorkspaceLoadError('files') }));
    }
  }, []);

  useEffect(() => {
    if (!isInitialized) return;
    if (!user) {
      router.replace('/');
      return;
    }
    queueMicrotask(() => {
      void Promise.all([loadFiles(), loadGenerated()]);
    });
  }, [isInitialized, user, loadFiles, loadGenerated, router]);

  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (!active) return;
      const storedSizes = readStoredPanelSizes();
      if (storedSizes) setSizes(storedSizes);
      setPanelSizesReady(true);
    });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!panelSizesReady) return;
    writeStoredPanelSizes(sizes);
  }, [panelSizesReady, sizes]);

  useEffect(() => {
    if (!mobileResultsOpen) return;

    const previousOverflow = document.body.style.overflow;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMobileResultsOpen(false);
    };

    document.body.style.overflow = 'hidden';
    document.addEventListener('keydown', handleKeyDown);

    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [mobileResultsOpen]);

  const handleWorkspaceSelectFile = useCallback((file: OmniFile, previewData: PreviewData) => {
    setSelectedFile({ filename: file.filename });
    setPreview(previewData);
  }, []);

  const handlePreviewFile = useCallback(async (filename: string) => {
    try {
      const data = await omniPreviewFile(filename);
      setSelectedFile({ filename });
      setPreview(data);
    } catch (error) {
      console.error('Failed to preview file:', error);
    }
  }, []);

  const handleToggleTaskFile = useCallback((filename: string) => {
    setSelectedFilenames((prev) => (
      prev.includes(filename)
        ? prev.filter((item) => item !== filename)
        : [...prev, filename]
    ));
  }, []);

  const handleUploadedFilesSelected = useCallback((uploadedFiles: OmniFile[]) => {
    if (uploadedFiles.length === 0) return;
    setFiles((prev) => {
      const next = new Map(prev.map((file) => [file.filename, file]));
      uploadedFiles.forEach((file) => next.set(file.filename, file));
      return Array.from(next.values());
    });
    setSelectedFilenames((prev) => {
      const next = new Set(prev);
      uploadedFiles.forEach((file) => next.add(file.filename));
      return Array.from(next);
    });
  }, []);

  const handleClearTaskFiles = useCallback(() => {
    setSelectedFilenames([]);
  }, []);

  const handleSelectAllTaskFiles = useCallback(() => {
    setSelectedFilenames(files.map((file) => file.filename));
  }, [files]);

  const handleInvertTaskFiles = useCallback(() => {
    setSelectedFilenames((prev) => {
      const selected = new Set(prev);
      return files.map((file) => file.filename).filter((filename) => !selected.has(filename));
    });
  }, [files]);

  const updateAssistantMessage = useCallback((assistantId: string, patch: Partial<OmniChatMessage>) => {
    setMessages((prev) => prev.map((msg) => (msg.id === assistantId ? { ...msg, ...patch } : msg)));
  }, []);

  // ──────────── 核心 SSE 分析流（节流优化版）────────────
  async function runStream(
    assistantId: string,
    message: string,
    options: OmniTaskOptions,
    controller: AbortController,
  ) {
    const taskFiles = Array.from(new Set(selectedFilenames)).filter(Boolean);

    try {
      const response = await fetch('/api/omni/analyze/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders() },
        body: JSON.stringify({
          query: message,
          files: taskFiles,
          mode: options.mode,
          output_type: options.outputType,
          session_id: currentSessionId,
        }),
        signal: controller.signal,
      });

      if (!response.ok || !response.body) {
        const text = await response.text().catch(() => '');
        throw new Error(text || `HTTP ${response.status}`);
      }

      let fullContent = '';
      let executedCode = '';
      let lastArtifacts: OmniArtifactRef[] = [];
      let chartImages: ChatImageRef[] = [];
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let shouldStop = false;

      // ── 节流：token 文本累积，每 80ms 批量 flush 一次 ──
      let pendingContent = '';
      let contentFlushTimer: ReturnType<typeof setTimeout> | null = null;
      const flushContent = () => {
        if (contentFlushTimer) {
          clearTimeout(contentFlushTimer);
          contentFlushTimer = null;
        }
        if (pendingContent) {
          const text = pendingContent;
          pendingContent = '';
          if (!fullContent || fullContent === '正在准备分析任务...') fullContent = '';
          fullContent += text;
          updateAssistantMessage(assistantId, { content: fullContent, status: 'active' });
        }
      };
      const scheduleFlush = () => {
        if (!contentFlushTimer) {
          contentFlushTimer = setTimeout(flushContent, 80);
        }
      };

      // ── 节流：status / stage 状态每 100ms 更新一次 ──
      let pendingStatus: string | null = null;
      let pendingStage: string | null = null;
      let statusFlushTimer: ReturnType<typeof setTimeout> | null = null;
      const flushStatus = () => {
        if (statusFlushTimer) {
          clearTimeout(statusFlushTimer);
          statusFlushTimer = null;
        }
        if (pendingStatus !== null) {
          setStreamingStatus(pendingStatus);
          pendingStatus = null;
        }
        if (pendingStage !== null) {
          const stage = pendingStage as StageId;
          setStageStatuses((prev) => ({ ...prev, [stage]: 'active' }));
          pendingStage = null;
        }
      };
      const scheduleStatusFlush = () => {
        if (!statusFlushTimer) {
          statusFlushTimer = setTimeout(flushStatus, 100);
        }
      };

      // ── 节流：thought 每 150ms 批量追加 ──
      let pendingThoughts: string[] = [];
      let thoughtFlushTimer: ReturnType<typeof setTimeout> | null = null;
      const flushThoughts = () => {
        if (thoughtFlushTimer) {
          clearTimeout(thoughtFlushTimer);
          thoughtFlushTimer = null;
        }
        if (pendingThoughts.length > 0) {
          const batch = pendingThoughts;
          pendingThoughts = [];
          setReactThoughts((prev) => [...prev, ...batch]);
          setTechDetails((prev) => ({
            ...prev,
            reactThoughts: [...(prev.reactThoughts || []), ...batch],
          }));
        }
      };
      const scheduleThoughtFlush = () => {
        if (!thoughtFlushTimer) {
          thoughtFlushTimer = setTimeout(flushThoughts, 150);
        }
      };

      while (!shouldStop) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;
          try {
            const data = JSON.parse(line.slice(6));
            if (typeof data.session_id === 'string' && data.session_id) {
              setCurrentSessionId(data.session_id);
            }

            if (data.type === 'status') {
              pendingStatus = data.message || '';
              if (data.stage) pendingStage = data.stage;
              scheduleStatusFlush();
            }

            if (data.type === 'react_thought' && data.thought) {
              pendingThoughts.push(data.thought as string);
              scheduleThoughtFlush();
            }

            if (data.type === 'react_trace' && data.trace) {
              // trace 是低频事件，直接更新
              setReactTrace(data.trace as import('@/components/omni/types').ReActTraceStep[]);
              setTechDetails((prev) => ({
                ...prev,
                reactTrace: data.trace as import('@/components/omni/types').ReActTraceStep[],
              }));
            }

            if (data.type === 'token' && data.text) {
              pendingContent += data.text;
              scheduleFlush();
            }

            if (data.type === 'stage') {
              // stage 完成/失败状态需要立即反映，不节流
              if (data.stage) {
                const nextStatus: StageStatus = data.success === false ? 'error' : 'done';
                setStageStatuses((prev) => ({
                  ...prev,
                  [data.stage as StageId]: nextStatus,
                }));
              }
              if (data.executable_code) {
                executedCode = data.executable_code;
                setExecutableCode(executedCode);
                setTechDetails((prev) => ({ ...prev, code: executedCode }));
              }
              if (typeof data.stdout === 'string' || typeof data.stderr === 'string') {
                setTechDetails((prev) => ({
                  ...prev,
                  stdout: typeof data.stdout === 'string' ? data.stdout : prev.stdout,
                  stderr: typeof data.stderr === 'string' ? data.stderr : prev.stderr,
                }));
              }
              if (typeof data.draft_content === 'string' && data.draft_content.trim()) {
                setTechDetails((prev) => ({
                  ...prev,
                  analysis: (prev.analysis || '') + data.draft_content + '\n',
                }));
              }
              if (Array.isArray(data.generated_files)) {
                lastArtifacts = toArtifacts(data.generated_files);
                updateAssistantMessage(assistantId, { artifacts: lastArtifacts });
              }
              if (data.content) {
                setTechDetails((prev) => ({
                  ...prev,
                  analysis: (prev.analysis || '') + data.content + '\n',
                }));
                // understand 阶段是代码生成初稿、report 阶段只是完成标记；两者都不拼进最终正文，避免重复。
                if (data.stage !== 'understand' && data.stage !== 'report') {
                  fullContent = fullContent ? `${fullContent}\n\n${data.content}` : data.content;
                  updateAssistantMessage(assistantId, { content: fullContent, artifacts: lastArtifacts });
                }
              }
              if (data.plots && Array.isArray(data.plots)) {
                const imageArtifacts = lastArtifacts.filter((artifact) => artifact.kind === 'image');
                const nextImages = data.plots
                  .map((b64: string, idx: number): ChatImageRef | null => {
                    if (!b64) return null;
                    const artifact = imageArtifacts[idx];
                    return {
                      src: `data:image/png;base64,${b64}`,
                      title: artifact?.filename ? `图 ${idx + 1}：${artifact.filename}` : `图 ${idx + 1}：分析图表`,
                      filename: artifact?.filename,
                    };
                  })
                  .filter((item: ChatImageRef | null): item is ChatImageRef => item !== null);
                if (nextImages.length > 0) {
                  chartImages = nextImages;
                  updateAssistantMessage(assistantId, { chartImages });
                }
              }
            }

            if (data.type === 'done') {
              shouldStop = true;
              // 结束前 flush 所有 pending
              flushContent();
              flushStatus();
              flushThoughts();
              updateAssistantMessage(assistantId, { status: 'done', artifacts: lastArtifacts });
              if (typeof data.execution_time === 'number') {
                setTechDetails((prev) => ({ ...prev, executionTime: data.execution_time }));
              }
              break;
            }

            if (data.type === 'error') {
              flushContent();
              flushStatus();
              flushThoughts();
              console.error('SSE error:', data.message);
              const errorText = `❌ ${data.message || '分析出错'}`;
              fullContent = fullContent ? `${fullContent}\n\n${errorText}` : errorText;
              updateAssistantMessage(assistantId, {
                content: fullContent,
                type: 'error',
                status: 'error',
              });
              setStageStatuses((prev) => {
                const activeStage = (Object.keys(prev) as StageId[]).find((stage) => prev[stage] === 'active') || 'understand';
                return { ...prev, [activeStage]: 'error' };
              });
            }
          } catch {
            // 跳过无法解析的 SSE 行
          }
        }
      }

      setLoading(false);
      setStreamingStatus('Complete');
      abortControllerRef.current = null;
      await loadGenerated();
    } catch (error: unknown) {
      const err = error as { name?: string; message?: string };
      if (err?.name === 'AbortError') {
        updateAssistantMessage(assistantId, {
          content: fullContentOrDefault(messages, assistantId, '已取消本次分析。'),
          status: 'error',
          type: 'error',
        });
        return;
      }
      console.error('Request failed:', error);
      updateAssistantMessage(assistantId, {
        content: `❌ 请求失败：${err?.message || '未知错误'}`,
        type: 'error',
        status: 'error',
      });
      setStageStatuses((prev) => {
        const activeStage = (Object.keys(prev) as StageId[]).find((stage) => prev[stage] === 'active') || 'understand';
        return { ...prev, [activeStage]: 'error' };
      });
      setStreamingStatus('Error');
    } finally {
      setLoading(false);
      abortControllerRef.current = null;
    }
  }

  const handleSendMessage = async (message: string, options: OmniTaskOptions) => {
    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;

    const requestId = `omni-${Date.now()}`;
    const assistantId = `${requestId}-assistant`;
    const userMessage: OmniChatMessage = {
      id: `${requestId}-user`,
      role: 'user',
      type: 'text',
      content: message,
    };
    const assistantMessage: OmniChatMessage = {
      id: assistantId,
      role: 'assistant',
      type: 'text',
      content: '正在准备分析任务...',
      status: 'active',
    };

    setMessages((prev) => [...prev, userMessage, assistantMessage]);
    setLoading(true);
    setStreamingStatus('📖 正在理解数据...');
    setStageStatuses({ understand: 'active', execute: 'idle', report: 'idle' });
    setTechDetails({});
    setShowTechDetails(false);
    setExecutableCode('');
    setReactThoughts([]);
    setReactTrace([]);
    setShowReactTrace(false);

    await runStream(assistantId, message, options, controller);
  };

  const handleEditMessage = async (messageId: string, newContent: string, options: OmniTaskOptions) => {
    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;

    const msgIndex = messages.findIndex((m) => m.id === messageId);
    if (msgIndex === -1) return;

    const keep = messages.slice(0, msgIndex);
    const editedMsg: OmniChatMessage = {
      ...messages[msgIndex],
      content: newContent,
      edited: true,
    };

    const requestId = `omni-edit-${Date.now()}`;
    const assistantId = `${requestId}-assistant`;
    const assistantMessage: OmniChatMessage = {
      id: assistantId,
      role: 'assistant',
      type: 'text',
      content: '正在重新分析...',
      status: 'active',
    };

    setMessages([...keep, editedMsg, assistantMessage]);
    setLoading(true);
    setStreamingStatus('📖 正在重新分析...');
    setStageStatuses({ understand: 'active', execute: 'idle', report: 'idle' });
    setTechDetails({});
    setShowTechDetails(false);
    setExecutableCode('');
    setReactThoughts([]);
    setReactTrace([]);
    setShowReactTrace(false);

    await runStream(assistantId, newContent, options, controller);
  };

  const handleRegenerate = async (anchorMessageId: string, options: OmniTaskOptions) => {
    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;

    // 找到锚定消息及其前面的 user 消息
    const anchorIndex = messages.findIndex((m) => m.id === anchorMessageId);
    if (anchorIndex === -1) return;

    let userIndex = anchorIndex;
    if (messages[anchorIndex].role === 'assistant') {
      // 向前找最近的 user 消息
      for (let i = anchorIndex - 1; i >= 0; i--) {
        if (messages[i].role === 'user') {
          userIndex = i;
          break;
        }
      }
    }

    const userMsg = messages[userIndex];
    const keep = messages.slice(0, userIndex + 1);

    const requestId = `omni-regen-${Date.now()}`;
    const assistantId = `${requestId}-assistant`;
    const assistantMessage: OmniChatMessage = {
      id: assistantId,
      role: 'assistant',
      type: 'text',
      content: '正在重新生成...',
      status: 'active',
    };

    setMessages([...keep, assistantMessage]);
    setLoading(true);
    setStreamingStatus('📖 正在重新生成...');
    setStageStatuses({ understand: 'active', execute: 'idle', report: 'idle' });
    setTechDetails({});
    setShowTechDetails(false);
    setExecutableCode('');
    setReactThoughts([]);
    setReactTrace([]);
    setShowReactTrace(false);

    await runStream(assistantId, userMsg.content, options, controller);
  };

  const handleCancel = () => {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    setLoading(false);
    setStreamingStatus('Cancelled');
    setStageStatuses((prev) => {
      const next = { ...prev };
      (Object.keys(next) as StageId[]).forEach((stage) => {
        if (next[stage] === 'active') next[stage] = 'error';
      });
      return next;
    });
  };

  const handleRunCode = async (code: string) => {
    if (!code.trim()) return;
    setLoading(true);
    setStreamingStatus('⚡ 正在执行当前代码...');
    setStageStatuses((prev) => ({ ...prev, execute: 'active' }));
    try {
      const data = await omniExecuteCode(code);
      const artifacts = toArtifacts(data.generated_files || []);
      setTechDetails((prev) => ({
        ...prev,
        code,
        stdout: data.stdout || '',
        stderr: data.stderr || '',
      }));
      setStageStatuses((prev) => ({
        ...prev,
        execute: data.success ? 'done' : 'error',
      }));
      setStreamingStatus(data.success ? 'Code executed' : 'Code execution failed');
      const imageArtifacts = artifacts.filter((artifact) => artifact.kind === 'image');
      const chartImages = Array.isArray(data.plots)
        ? data.plots
            .map((b64: string, idx: number): ChatImageRef | null => {
              if (!b64) return null;
              const artifact = imageArtifacts[idx];
              return {
                src: `data:image/png;base64,${b64}`,
                title: artifact?.filename ? `图 ${idx + 1}：${artifact.filename}` : `图 ${idx + 1}：手动运行图表`,
                filename: artifact?.filename,
              };
            })
            .filter((item: ChatImageRef | null): item is ChatImageRef => item !== null)
        : [];
      setMessages((prev) => [
        ...prev,
        {
          id: `manual-run-${Date.now()}`,
          role: 'assistant',
          type: data.success ? 'text' : 'error',
          content: data.success
            ? '✅ 手动运行完成。可在技术详情查看 stdout，并在右侧查看生成结果。'
            : `❌ 手动运行失败：${data.stderr || data.error || '未知错误'}`,
          status: data.success ? 'done' : 'error',
          artifacts,
          chartImages,
        },
      ]);
      await loadGenerated();
    } catch (error) {
      console.error('Failed to run code:', error);
      setStageStatuses((prev) => ({ ...prev, execute: 'error' }));
      setStreamingStatus('Code execution failed');
    } finally {
      setLoading(false);
    }
  };

  const handleNewWorkspaceSession = () => {
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    setCurrentSessionId(null);
    setMessages([]);
    setExecutableCode('');
    setTechDetails({});
    setShowTechDetails(false);
    setStageStatuses(idleStages());
    setStreamingStatus('已开启新的 Workspace 上下文');
    setLoading(false);
  };

  const handleSelectHistorySession = async (sessionId: string) => {
    try {
      const detail = await getChatSession(sessionId);
      setCurrentSessionId(sessionId);
      setMessages((detail.messages || []).map(historyMessageToWorkspaceMessage));
      setExecutableCode('');
      setTechDetails({});
      setShowTechDetails(false);
      setStageStatuses(idleStages());
      setStreamingStatus('已恢复历史 Workspace 上下文');
      await loadGenerated();
    } catch (error) {
      console.error('Failed to load workspace history:', error);
      setStreamingStatus('历史上下文加载失败');
    }
  };

  const onMouseDown = (position: string, e: React.MouseEvent) => {
    e.preventDefault();
    setDragging(position);

    const startX = e.clientX;
    const startSizes = sizes;

    const handleMouseMove = (moveEvent: MouseEvent) => {
      const deltaX = moveEvent.clientX - startX;
      const containerWidth = containerRef.current?.offsetWidth || 1200;
      const deltaPercent = (deltaX / containerWidth) * 100;

      if (position === 'left-center') {
        const newLeft = Math.max(10, Math.min(40, startSizes.left + deltaPercent));
        const diff = newLeft - startSizes.left;
        setSizes({
          left: newLeft,
          center: startSizes.center - diff,
          right: startSizes.right,
        });
      } else if (position === 'center-right') {
        const newCenter = Math.max(30, Math.min(70, startSizes.center + deltaPercent));
        const diff = newCenter - startSizes.center;
        setSizes({
          left: startSizes.left,
          center: newCenter,
          right: startSizes.right - diff,
        });
      }
    };

    const handleMouseUp = () => {
      setDragging(null);
      document.removeEventListener('mousemove', handleMouseMove);
      document.removeEventListener('mouseup', handleMouseUp);
    };

    document.addEventListener('mousemove', handleMouseMove);
    document.addEventListener('mouseup', handleMouseUp);
  };

  const resizePanelWithKeyboard = (position: 'left-center' | 'center-right', direction: -1 | 1) => {
    const step = 3;
    setSizes((current) => {
      if (position === 'left-center') {
        const nextLeft = Math.max(10, Math.min(40, current.left + direction * step));
        const diff = nextLeft - current.left;
        return { ...current, left: nextLeft, center: current.center - diff };
      }

      const nextCenter = Math.max(30, Math.min(70, current.center + direction * step));
      const diff = nextCenter - current.center;
      return { ...current, center: nextCenter, right: current.right - diff };
    });
  };

  const handleResizeKeyDown = (position: 'left-center' | 'center-right', e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'Home') {
      e.preventDefault();
      setSizes(DEFAULT_PANEL_SIZES);
      return;
    }
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    e.preventDefault();
    resizePanelWithKeyboard(position, e.key === 'ArrowRight' ? 1 : -1);
  };

  if (!isInitialized) {
    return (
      <div className="flex h-screen items-center justify-center bg-[#f1f3f6] text-sm text-slate-500">
        正在进入工作区...
      </div>
    );
  }

  if (!user) {
    return (
      <div className="flex h-screen items-center justify-center bg-[#f1f3f6] text-sm text-slate-500">
        请先登录，正在返回首页...
      </div>
    );
  }

  const workspaceLoadError = [workspaceLoadErrors.files, workspaceLoadErrors.generated]
    .filter(Boolean)
    .join('；');

  const handleRetryWorkspaceLoad = () => {
    setWorkspaceLoadErrors({});
    void Promise.all([loadFiles(), loadGenerated()]);
  };

  const renderWorkspacePanel = () => (
    <WorkspacePanel
      files={files}
      selectedFilenames={selectedFilenames}
      loadError={workspaceLoadError || null}
      onRetryLoad={handleRetryWorkspaceLoad}
      onFilesChange={() => { loadFiles(); loadGenerated(); }}
      onSelectFile={handleWorkspaceSelectFile}
      onToggleTaskFile={handleToggleTaskFile}
      onUploadedFilesSelected={handleUploadedFilesSelected}
      onClearTaskFiles={handleClearTaskFiles}
      onSelectAllTaskFiles={handleSelectAllTaskFiles}
      onInvertTaskFiles={handleInvertTaskFiles}
    />
  );

  const openMobileResults = (view: 'preview' | 'generated' = selectedFile ? 'preview' : 'generated') => {
    setMobileResultsView(view);
    setMobileResultsOpen(true);
  };

  return (
    <div ref={containerRef} className="flex h-[100svh] flex-col overflow-hidden md:h-screen md:flex-row" style={{ backgroundColor: '#f1f3f6' }}>
      {/* Mobile data workspace */}
      <div className="h-[34svh] min-h-[240px] shrink-0 overflow-hidden border-b border-[#e2e6ed] md:hidden">
        {renderWorkspacePanel()}
      </div>

      {/* Left Panel - Workspace */}
      <div
        className="hidden shrink-0 overflow-hidden md:block"
        style={{ width: `${sizes.left}%` }}
      >
        {renderWorkspacePanel()}
      </div>

      {/* Resize handle: left | center */}
      <div
        role="separator"
        aria-orientation="vertical"
        aria-label="调整数据工作区宽度"
        aria-valuemin={10}
        aria-valuemax={40}
        aria-valuenow={Math.round(sizes.left)}
        aria-keyshortcuts="ArrowLeft ArrowRight Home"
        title="方向键调整宽度，Home 恢复默认布局"
        tabIndex={0}
        className={`resize-handle hidden md:block ${dragging === 'left-center' ? 'dragging' : ''}`}
        onMouseDown={(e) => onMouseDown('left-center', e)}
        onKeyDown={(e) => handleResizeKeyDown('left-center', e)}
      />

      {/* Center Panel - Pipeline */}
      <div className="min-h-0 min-w-0 flex flex-1 flex-col overflow-hidden">
        <PipelinePanel
          onSendMessage={handleSendMessage}
          onCancel={handleCancel}
          onRunCode={handleRunCode}
          loading={loading}
          streamingStatus={streamingStatus}
          stageStatuses={stageStatuses}
          messages={messages}
          executableCode={executableCode}
          techDetails={techDetails}
          showTechDetails={showTechDetails}
          onToggleTechDetails={() => setShowTechDetails((v) => !v)}
          contextFilenames={selectedFilenames}
          sessionId={currentSessionId}
          onNewSession={handleNewWorkspaceSession}
          onOpenHistory={() => setHistoryOpen(true)}
          hasPetPermission={hasPermission}
          reactThoughts={reactThoughts}
          showReactTrace={showReactTrace}
          onToggleReactTrace={() => setShowReactTrace((v) => !v)}
          onEditMessage={handleEditMessage}
          onRegenerate={handleRegenerate}
        />
      </div>

      {/* Resize handle: center | right */}
      <div
        role="separator"
        aria-orientation="vertical"
        aria-label="调整结果检查区宽度"
        aria-valuemin={30}
        aria-valuemax={70}
        aria-valuenow={Math.round(sizes.center)}
        aria-keyshortcuts="ArrowLeft ArrowRight Home"
        title="方向键调整宽度，Home 恢复默认布局"
        tabIndex={0}
        className={`resize-handle hidden lg:block ${dragging === 'center-right' ? 'dragging' : ''}`}
        onMouseDown={(e) => onMouseDown('center-right', e)}
        onKeyDown={(e) => handleResizeKeyDown('center-right', e)}
      />

      {/* Right Panel - Split: Inspector top + Generated Files bottom */}
      <div
        className="shrink-0 overflow-hidden hidden lg:flex lg:flex-col"
        style={{ width: `${sizes.right}%` }}
      >
        {/* Top: Inspector Panel */}
        <div className="flex-1 overflow-hidden border-b border-slate-200">
          <InspectorPanel
            selectedFile={selectedFile}
            preview={preview}
            generatedFiles={generatedFiles}
            onSelectGenerated={(filename) => {
              handlePreviewFile(filename);
            }}
          />
        </div>

        {/* Bottom: Generated Results (charts & tables) */}
        <div className="h-1/3 min-h-[200px] flex flex-col border-t-2 border-emerald-200">
          <GeneratedResultsPanel
            files={generatedFiles}
            onSelectFile={(file) => {
              handlePreviewFile(file.filename);
            }}
          />
        </div>
      </div>

      <HistoryDialog
        isOpen={historyOpen}
        onClose={() => setHistoryOpen(false)}
        onSelectConversation={(sessionId) => {
          void handleSelectHistorySession(sessionId);
        }}
      />

      <div className="lg:hidden">
        <button
          type="button"
          onClick={() => openMobileResults()}
          className="fixed bottom-4 right-4 z-40 inline-flex items-center gap-2 rounded-full border border-[#d8dde7] bg-white px-4 py-3 text-sm font-semibold text-[#1e2330] shadow-lg shadow-slate-900/10 transition-all hover:border-[#7c3aed]/40 hover:text-[#6d28d9] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7c3aed] focus-visible:ring-offset-2 focus-visible:ring-offset-[#f1f3f6] active:scale-[0.98]"
          aria-label="打开预览与生成结果面板"
        >
          {selectedFile ? <Eye size={16} className="text-[#7c3aed]" /> : <FileText size={16} className="text-[#7c3aed]" />}
          <span>{selectedFile ? '预览当前文件' : '预览与结果'}</span>
          {generatedFiles.length > 0 && (
            <span className="rounded-full bg-[#ede9fe] px-2 py-0.5 text-[10px] font-bold text-[#6d28d9]">
              {generatedFiles.length}
            </span>
          )}
        </button>

        {mobileResultsOpen && (
          <div
            className="fixed inset-0 z-50 flex items-end bg-[#1e2330]/30 p-3 sm:p-5"
            role="dialog"
            aria-modal="true"
            aria-label="预览与生成结果"
            onClick={() => setMobileResultsOpen(false)}
          >
            <div
              className="mx-auto flex h-[min(78svh,680px)] w-full max-w-3xl flex-col overflow-hidden rounded-[1.5rem] border border-[#d8dde7] bg-white shadow-[0_24px_70px_rgba(30,35,48,0.22)]"
              onClick={(event) => event.stopPropagation()}
            >
              <div className="flex items-start justify-between gap-3 border-b border-[#e2e6ed] bg-[#eef3fa] px-4 py-3">
                <div className="min-w-0">
                  <h2 className="text-sm font-semibold text-[#1e2330]">预览与结果</h2>
                  <p className="mt-0.5 truncate text-[11px] text-[#5b6478]">检查数据结构，查看生成文件</p>
                </div>
                <button
                  type="button"
                  onClick={() => setMobileResultsOpen(false)}
                  className="rounded-full border border-[#e2e6ed] bg-white p-2 text-[#5b6478] shadow-sm transition-colors hover:bg-[#f8fafc] hover:text-[#1e2330] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7c3aed] focus-visible:ring-offset-2"
                  aria-label="关闭预览与结果面板"
                >
                  <X size={16} />
                </button>
              </div>

              <div
                role="tablist"
                aria-label="切换预览与生成结果"
                className="grid grid-cols-2 border-b border-[#e2e6ed] bg-white p-1.5 text-xs font-semibold"
              >
                <button
                  type="button"
                  role="tab"
                  id="mobile-results-preview-tab"
                  aria-selected={mobileResultsView === 'preview'}
                  aria-controls="mobile-results-preview-panel"
                  onClick={() => setMobileResultsView('preview')}
                  className={`rounded-xl px-3 py-2 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7c3aed] focus-visible:ring-offset-1 ${mobileResultsView === 'preview' ? 'bg-[#ede9fe] text-[#6d28d9]' : 'text-[#5b6478] hover:bg-[#f8fafc]'}`}
                >
                  文件预览
                </button>
                <button
                  type="button"
                  role="tab"
                  id="mobile-results-generated-tab"
                  aria-selected={mobileResultsView === 'generated'}
                  aria-controls="mobile-results-generated-panel"
                  onClick={() => setMobileResultsView('generated')}
                  className={`rounded-xl px-3 py-2 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7c3aed] focus-visible:ring-offset-1 ${mobileResultsView === 'generated' ? 'bg-[#ede9fe] text-[#6d28d9]' : 'text-[#5b6478] hover:bg-[#f8fafc]'}`}
                >
                  生成结果 {generatedFiles.length > 0 ? `(${generatedFiles.length})` : ''}
                </button>
              </div>

              <div
                id={mobileResultsView === 'preview' ? 'mobile-results-preview-panel' : 'mobile-results-generated-panel'}
                role="tabpanel"
                aria-labelledby={mobileResultsView === 'preview' ? 'mobile-results-preview-tab' : 'mobile-results-generated-tab'}
                tabIndex={0}
                className="min-h-0 flex-1 bg-[#f1f3f6] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#7c3aed]"
              >
                {mobileResultsView === 'preview' ? (
                  <InspectorPanel
                    selectedFile={selectedFile}
                    preview={preview}
                    generatedFiles={generatedFiles}
                    onSelectGenerated={(filename) => {
                      void handlePreviewFile(filename);
                    }}
                  />
                ) : (
                  <GeneratedResultsPanel
                    files={generatedFiles}
                    onSelectFile={(file) => {
                      void handlePreviewFile(file.filename);
                      setMobileResultsView('preview');
                    }}
                  />
                )}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* 🐾 悬浮宠物 */}
      <FloatingPet
        petInfo={petData}
        hasPermission={hasPermission}
        onOpenPetPage={() => window.open('/pet', '_blank')}
      />
    </div>
  );
}

function fullContentOrDefault(messages: OmniChatMessage[], assistantId: string, fallback: string) {
  return messages.find((msg) => msg.id === assistantId)?.content || fallback;
}
