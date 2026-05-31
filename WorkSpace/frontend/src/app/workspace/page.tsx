'use client';

import { useEffect, useRef, useState } from 'react';
import PipelinePanel from '@/components/omni/PipelinePanel';
import WorkspacePanel from '@/components/omni/WorkspacePanel';
import InspectorPanel from '@/components/omni/InspectorPanel';
import GeneratedResultsPanel from '@/components/omni/GeneratedResultsPanel';
import { useAuth } from '@/lib/contexts/AuthContext';

export default function OmniPage() {
  const { user, isInitialized, token } = useAuth();
  const authHeaders = () => {
    if (!token) return {};
    return { Authorization: `Bearer ${token}` };
  };
  const containerRef = useRef<HTMLDivElement>(null);

  const [files, setFiles] = useState<any[]>([]);
  const [generatedFiles, setGeneratedFiles] = useState<any[]>([]);
  const [selectedFile, setSelectedFile] = useState<any>(null);
  const [preview, setPreview] = useState<any>(null);
  const [executableCode, setExecutableCode] = useState('');
  const [techDetails, setTechDetails] = useState<{analysis?: string; code?: string; stdout?: string; stderr?: string}>({});
  const [showTechDetails, setShowTechDetails] = useState(false);
  const [messages, setMessages] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [streamingStatus, setStreamingStatus] = useState('');
  const [stageStatuses, setStageStatuses] = useState<any>({});
  const [sizes, setSizes] = useState({ left: 18, center: 57, right: 25 });
  const [dragging, setDragging] = useState<string | null>(null);
  useEffect(() => {
    if (!isInitialized) return;
    if (!user) {
      if (typeof window !== 'undefined') {
        window.location.href = '/';
      }
      return;
    }
    loadFiles();
    loadGenerated();
  }, [isInitialized, user]);

  const loadFiles = async () => {
    try {
      const resp = await fetch('/api/omni/files', { headers: authHeaders() });
      if (resp.ok) {
        const data = await resp.json();
        setFiles(data.files || []);
      }
    } catch (error) {
      console.error('Failed to load files:', error);
    }
  };

  const loadGenerated = async () => {
    try {
      const resp = await fetch('/api/omni/generated', { headers: authHeaders() });
      if (resp.ok) {
        const data = await resp.json();
        setGeneratedFiles(data.files || []);
      }
    } catch (error) {
      console.error('Failed to load generated files:', error);
    }
  };

  const handleSelectFile = (file: any) => {
    setSelectedFile(file);
    handlePreviewFile(file.filename);
  };

  const handlePreviewFile = async (filename: string) => {
    try {
      const resp = await fetch(`/api/omni/preview/${filename}`, { headers: authHeaders() });
      if (resp.ok) {
        const data = await resp.json();
        setPreview(data);
      }
    } catch (error) {
      console.error('Failed to preview file:', error);
    }
  };

  const handleSendMessage = async (message: string, mode?: string) => {
    const newMessage = { id: Date.now(), role: 'user', content: message };
    setMessages((prev) => [...prev, newMessage]);
    setLoading(true);
    setStreamingStatus('📖 正在理解数据...');
    setStageStatuses({ understand: 'active' });
    setTechDetails({});
    setShowTechDetails(false);
    setExecutableCode('');

    try {
      const response = await fetch('/api/omni/analyze/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders() },
        body: JSON.stringify({
          query: mode ? `${message} [mode:${mode}]` : message,
          files: files.map((f) => f.filename),
        }),
      });

      if (!response.ok || !response.body) {
        throw new Error(`HTTP ${response.status}`);
      }

      let fullContent = '';
      let executedCode = '';

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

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

            if (data.type === 'status') {
              setStreamingStatus(data.message || '');
              if (data.stage) {
                setStageStatuses((prev: any) => ({
                  ...prev,
                  [data.stage]: 'active',
                }));
              }
            }

            if (data.type === 'token') {
              if (data.text) {
                fullContent += data.text;
                setMessages((prev) => [
                  ...prev.slice(0, -1),
                  { id: newMessage.id, role: 'assistant', content: fullContent },
                ]);
              }
            }

            if (data.type === 'stage') {
              if (data.stage) {
                setStageStatuses((prev: any) => ({
                  ...prev,
                  [data.stage]: 'done',
                }));
              }
              if (data.executable_code) {
                executedCode = data.executable_code;
                setExecutableCode(executedCode);
                setTechDetails((prev: any) => ({ ...prev, code: executedCode }));
              }
              if (data.content) {
                setTechDetails((prev: any) => ({
                  ...prev,
                  analysis: (prev.analysis || '') + data.content + '\n',
                }));
                fullContent += '\n\n' + data.content;
                setMessages((prev) => [
                  ...prev.slice(0, -1),
                  { id: newMessage.id, role: 'assistant', content: fullContent },
                ]);
              }
              // Display generated plot images
              if (data.plots && Array.isArray(data.plots)) {
                data.plots.forEach((b64: string, idx: number) => {
                  if (b64) {
                    setMessages((prev) => [
                      ...prev,
                      { id: `plot-${Date.now()}-${idx}`, role: 'assistant', type: 'image', imageData: `data:image/png;base64,${b64}` },
                    ]);
                  }
                });
              }
            }

            if (data.type === 'done') {
              break;
            }

            if (data.type === 'error') {
              console.error('SSE error:', data.message);
              fullContent += '\n\n❌ ' + (data.message || '分析出错');
              setMessages((prev) => [
                ...prev.slice(0, -1),
                { id: newMessage.id, role: 'assistant', content: fullContent, type: 'error' },
              ]);
            }
          } catch { /* ignore parse errors */ }
        }
      }

      setLoading(false);
      setStreamingStatus('Complete');
      loadGenerated();
    } catch (error) {
      console.error('Request failed:', error);
      setLoading(false);
      setStreamingStatus('Error');
    }
  };

  const handleCancel = () => {
    setLoading(false);
    setStreamingStatus('Cancelled');
  };

  const handleRunCode = async () => {
    try {
      const resp = await fetch('/api/omni/execute', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders() },
        body: JSON.stringify({ code: executableCode }),
      });
      if (resp.ok) {
        const data = await resp.json();
        setStreamingStatus('Code executed: ' + data.message);
        await loadGenerated();
      }
    } catch (error) {
      console.error('Failed to run code:', error);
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

  return (
    <div ref={containerRef} className="flex h-screen overflow-hidden" style={{backgroundColor: '#f1f3f6'}}>
      {/* Left Panel - Workspace */}
      <div
        className="shrink-0 overflow-hidden hidden md:block"
        style={{ width: `${sizes.left}%` }}
      >
        <WorkspacePanel
          files={files}
          onFilesChange={() => { loadFiles(); loadGenerated(); }}
          onSelectFile={handleSelectFile}
        />
      </div>

      {/* Resize handle: left | center */}
      <div
        className={`resize-handle hidden md:block ${dragging === "left-center" ? "dragging" : ""}`}
        onMouseDown={(e) => onMouseDown("left-center", e)}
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
        />
      </div>

      {/* Resize handle: center | right */}
      <div
        className={`resize-handle hidden lg:block ${dragging === "center-right" ? "dragging" : ""}`}
        onMouseDown={(e) => onMouseDown("center-right", e)}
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
            onSelectGenerated={(f) => {
              setSelectedFile({ filename: f.filename });
              handlePreviewFile(f.filename);
            }}
          />
        </div>

        {/* Bottom: Generated Results (charts & tables) */}
        <div className="h-1/3 min-h-[200px] flex flex-col border-t-2 border-emerald-200">
          <GeneratedResultsPanel
            files={generatedFiles}
            onSelectFile={(f) => {
              setSelectedFile({ filename: f.filename });
              handlePreviewFile(f.filename);
            }}
          />
        </div>
      </div>
    </div>
  );
}
