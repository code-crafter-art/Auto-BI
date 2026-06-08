'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import PipelinePanel from '@/components/omni/PipelinePanel';
import WorkspacePanel from '@/components/omni/WorkspacePanel';
import InspectorPanel from '@/components/omni/InspectorPanel';
import GeneratedResultsPanel from '@/components/omni/GeneratedResultsPanel';
import { useAuth } from '@/lib/contexts/AuthContext';
import { omniExecuteCode, omniListFiles, omniListGenerated, omniPreviewFile } from '@/lib/api/client';
import type { ChatMessage, GenFile, OmniArtifactRef, OmniFile, OmniTaskOptions, PreviewData, StageId, StageStatus, TechDetails } from '@/components/omni/types';

type StageStatusMap = Record<StageId, StageStatus>;

const idleStages = (): StageStatusMap => ({ understand: 'idle', execute: 'idle', report: 'idle' });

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

export default function OmniPage() {
  const { user, isInitialized, token } = useAuth();
  const authHeaders = useCallback((): Record<string, string> => {
    if (!token) return {};
    return { Authorization: `Bearer ${token}` };
  }, [token]);
  const containerRef = useRef<HTMLDivElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const selectionTouchedRef = useRef(false);

  const [files, setFiles] = useState<OmniFile[]>([]);
  const [generatedFiles, setGeneratedFiles] = useState<GenFile[]>([]);
  const [selectedFile, setSelectedFile] = useState<{ filename: string } | null>(null);
  const [preview, setPreview] = useState<PreviewData | null>(null);
  const [executableCode, setExecutableCode] = useState('');
  const [techDetails, setTechDetails] = useState<TechDetails>({});
  const [showTechDetails, setShowTechDetails] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [streamingStatus, setStreamingStatus] = useState('');
  const [stageStatuses, setStageStatuses] = useState<StageStatusMap>(idleStages);
  const [selectedFilenames, setSelectedFilenames] = useState<string[]>([]);
  const [sizes, setSizes] = useState({ left: 18, center: 57, right: 25 });
  const [dragging, setDragging] = useState<string | null>(null);

  const loadGenerated = useCallback(async () => {
    try {
      const data = await omniListGenerated();
      setGeneratedFiles(data.files || []);
    } catch (error) {
      console.error('Failed to load generated files:', error);
    }
  }, []);

  const loadFiles = useCallback(async () => {
    try {
      const data = await omniListFiles();
      const nextFiles: OmniFile[] = data.files || [];
      const availableNames = nextFiles.map((f) => f.filename);
      setFiles(nextFiles);
      setSelectedFilenames((prev) => {
        const retained = prev.filter((filename) => availableNames.includes(filename));
        if (selectionTouchedRef.current) return retained;
        return retained.length > 0 ? retained : availableNames;
      });
    } catch (error) {
      console.error('Failed to load files:', error);
    }
  }, []);

  useEffect(() => {
    if (!isInitialized) return;
    if (!user) {
      if (typeof window !== 'undefined') {
        window.location.href = '/';
      }
      return;
    }
    const timer = window.setTimeout(() => {
      loadFiles();
      loadGenerated();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [isInitialized, user, loadFiles, loadGenerated]);

  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
    };
  }, []);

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
    selectionTouchedRef.current = true;
    setSelectedFilenames((prev) => (
      prev.includes(filename)
        ? prev.filter((item) => item !== filename)
        : [...prev, filename]
    ));
  }, []);

  const handleUploadedFileSelected = useCallback((filename: string) => {
    selectionTouchedRef.current = true;
    setSelectedFilenames((prev) => (prev.includes(filename) ? prev : [...prev, filename]));
  }, []);

  const handleClearTaskFiles = useCallback(() => {
    selectionTouchedRef.current = true;
    setSelectedFilenames([]);
  }, []);

  const handleSelectAllTaskFiles = useCallback(() => {
    selectionTouchedRef.current = true;
    setSelectedFilenames(files.map((file) => file.filename));
  }, [files]);

  const handleInvertTaskFiles = useCallback(() => {
    selectionTouchedRef.current = true;
    setSelectedFilenames((prev) => {
      const selected = new Set(prev);
      return files.map((file) => file.filename).filter((filename) => !selected.has(filename));
    });
  }, [files]);

  const updateAssistantMessage = useCallback((assistantId: string, patch: Partial<ChatMessage>) => {
    setMessages((prev) => prev.map((msg) => (msg.id === assistantId ? { ...msg, ...patch } : msg)));
  }, []);

  const handleSendMessage = async (message: string, options: OmniTaskOptions) => {
    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;

    const taskFiles = selectedFilenames.filter((filename) => files.some((file) => file.filename === filename));
    const requestId = `omni-${Date.now()}`;
    const assistantId = `${requestId}-assistant`;
    const userMessage: ChatMessage = {
      id: `${requestId}-user`,
      role: 'user',
      type: 'text',
      content: message,
    };
    const assistantMessage: ChatMessage = {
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

    try {
      const response = await fetch('/api/omni/analyze/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders() },
        body: JSON.stringify({
          query: message,
          files: taskFiles,
          mode: options.mode,
          output_type: options.outputType,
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
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let shouldStop = false;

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

            if (data.type === 'status') {
              setStreamingStatus(data.message || '');
              if (data.stage) {
                setStageStatuses((prev) => ({
                  ...prev,
                  [data.stage as StageId]: 'active',
                }));
              }
            }

            if (data.type === 'token' && data.text) {
              if (!fullContent || fullContent === '正在准备分析任务...') fullContent = '';
              fullContent += data.text;
              updateAssistantMessage(assistantId, { content: fullContent, status: 'active' });
            }

            if (data.type === 'stage') {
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
                data.plots.forEach((b64: string, idx: number) => {
                  if (b64) {
                    setMessages((prev) => [
                      ...prev,
                      {
                        id: `plot-${Date.now()}-${idx}`,
                        role: 'assistant',
                        type: 'image',
                        content: '分析图表',
                        imageData: `data:image/png;base64,${b64}`,
                      },
                    ]);
                  }
                });
              }
            }

            if (data.type === 'done') {
              shouldStop = true;
              updateAssistantMessage(assistantId, { status: 'done', artifacts: lastArtifacts });
              break;
            }

            if (data.type === 'error') {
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
        },
      ]);
      if (Array.isArray(data.plots)) {
        data.plots.forEach((b64: string, idx: number) => {
          if (b64) {
            setMessages((prev) => [
              ...prev,
              {
                id: `manual-plot-${Date.now()}-${idx}`,
                role: 'assistant',
                type: 'image',
                content: '手动运行图表',
                imageData: `data:image/png;base64,${b64}`,
              },
            ]);
          }
        });
      }
      await loadGenerated();
    } catch (error) {
      console.error('Failed to run code:', error);
      setStageStatuses((prev) => ({ ...prev, execute: 'error' }));
      setStreamingStatus('Code execution failed');
    } finally {
      setLoading(false);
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

  if (!isInitialized || !user) {
    return (
      <div className="flex h-screen items-center justify-center bg-[#f1f3f6] text-sm text-slate-500">
        正在进入工作区...
      </div>
    );
  }

  return (
    <div ref={containerRef} className="flex h-screen overflow-hidden" style={{ backgroundColor: '#f1f3f6' }}>
      {/* Left Panel - Workspace */}
      <div
        className="shrink-0 overflow-hidden hidden md:block"
        style={{ width: `${sizes.left}%` }}
      >
        <WorkspacePanel
          files={files}
          selectedFilenames={selectedFilenames}
          onFilesChange={() => { loadFiles(); loadGenerated(); }}
          onSelectFile={handleWorkspaceSelectFile}
          onToggleTaskFile={handleToggleTaskFile}
          onUploadedFileSelected={handleUploadedFileSelected}
          onClearTaskFiles={handleClearTaskFiles}
          onSelectAllTaskFiles={handleSelectAllTaskFiles}
          onInvertTaskFiles={handleInvertTaskFiles}
        />
      </div>

      {/* Resize handle: left | center */}
      <div
        className={`resize-handle hidden md:block ${dragging === 'left-center' ? 'dragging' : ''}`}
        onMouseDown={(e) => onMouseDown('left-center', e)}
      />

      {/* Center Panel - Pipeline */}
      <div className="min-w-0 flex flex-col overflow-hidden flex-1">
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
        />
      </div>

      {/* Resize handle: center | right */}
      <div
        className={`resize-handle hidden lg:block ${dragging === 'center-right' ? 'dragging' : ''}`}
        onMouseDown={(e) => onMouseDown('center-right', e)}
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
    </div>
  );
}

function fullContentOrDefault(messages: ChatMessage[], assistantId: string, fallback: string) {
  return messages.find((msg) => msg.id === assistantId)?.content || fallback;
}
