"use client";

import React, { useState } from "react";
import { ChevronDown, ChevronRight, Clock, Cpu, ShieldCheck } from "lucide-react";
import type { ReActTraceStep } from "./types";
import { getAgentRole } from "./AgentRoles";

interface MultiAgentTimelineProps {
  trace: ReActTraceStep[];
  thoughts?: string[];
  executionTime?: number;
  totalTokens?: number;
  sandboxMode?: string | null;
}

function dotClass(status?: string) {
  if (status === "ok" || status === "success") return "bg-emerald-500";
  if (status === "blocked") return "bg-amber-500";
  if (status === "error") return "bg-rose-500";
  return "bg-zinc-300";
}

function StepRow({ step, isLast }: { step: ReActTraceStep; isLast: boolean }) {
  const [open, setOpen] = useState(false);
  const role = getAgentRole(step.action);
  const st = step.status || String(step.observation?.status || "");
  const hasObs = Boolean(step.observation && Object.keys(step.observation).length > 0);

  return (
    <div className="relative flex gap-3">
      {!isLast && <span className="absolute bottom-0 left-[5px] top-4 w-px bg-zinc-200" />}
      <span className={`relative z-10 mt-1.5 h-[11px] w-[11px] shrink-0 rounded-full ring-2 ring-white ${dotClass(st)}`} />

      <div className="min-w-0 flex-1 pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            <span className="text-[12px] font-medium text-zinc-900">{step.role || role.name}</span>
            <code className="font-mono text-[10.5px] text-zinc-400">{step.action}</code>
            {st === "blocked" && (
              <span className="rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-700">
                已拦截
              </span>
            )}
          </div>
          <div className="flex shrink-0 items-center gap-2.5 font-mono text-[10.5px] tabular-nums text-zinc-400">
            {typeof step.duration_ms === "number" && step.duration_ms > 0 && <span>{step.duration_ms}ms</span>}
            {typeof step.tokens === "number" && step.tokens > 0 && <span>{step.tokens} tok</span>}
            {hasObs && (
              <button
                type="button"
                onClick={() => setOpen((v) => !v)}
                className="inline-flex items-center gap-0.5 text-zinc-400 hover:text-zinc-800"
              >
                {open ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
              </button>
            )}
          </div>
        </div>
        {step.thought && (
          <p className="mt-0.5 text-[12px] leading-relaxed text-zinc-500">{step.thought}</p>
        )}
        {open && hasObs && (
          <pre className="mt-2 max-h-44 overflow-auto rounded-lg border border-zinc-200 bg-zinc-50 p-2.5 font-mono text-[10.5px] leading-relaxed text-zinc-600">
            {JSON.stringify(step.observation, null, 2)}
          </pre>
        )}
      </div>
    </div>
  );
}

export default function MultiAgentTimeline({
  trace,
  thoughts,
  executionTime,
  totalTokens,
  sandboxMode,
}: MultiAgentTimelineProps) {
  if (!trace?.length) {
    if (!thoughts?.length) return null;
    return (
      <div className="space-y-1.5">
        {thoughts.map((t, i) => (
          <p key={i} className="text-[12px] leading-relaxed text-zinc-500">
            <span className="mr-2 font-mono text-zinc-400">{i + 1}.</span>
            {t}
          </p>
        ))}
      </div>
    );
  }

  const computedTokens = totalTokens || trace.reduce((sum, s) => sum + (s.tokens || 0), 0);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3 border-b border-zinc-100 pb-2 text-[11px] text-zinc-500">
        <span className="font-medium text-zinc-700">{trace.length} 个执行步骤</span>
        {sandboxMode && (
          <span className="inline-flex items-center gap-1 font-mono text-[10.5px] text-zinc-500">
            <ShieldCheck size={11} className="text-emerald-600" /> {sandboxMode}
          </span>
        )}
        {computedTokens > 0 && (
          <span className="inline-flex items-center gap-1 font-mono text-[10.5px] tabular-nums text-zinc-500">
            <Cpu size={11} /> {computedTokens} tok
          </span>
        )}
        {executionTime != null && (
          <span className="ml-auto inline-flex items-center gap-1 font-mono text-[10.5px] tabular-nums text-zinc-500">
            <Clock size={11} /> {executionTime.toFixed(2)}s
          </span>
        )}
      </div>

      <div>
        {trace.map((step, idx) => (
          <StepRow
            key={`${step.step || step.action}-${step.iteration}-${idx}`}
            step={step}
            isLast={idx === trace.length - 1}
          />
        ))}
      </div>
    </div>
  );
}
