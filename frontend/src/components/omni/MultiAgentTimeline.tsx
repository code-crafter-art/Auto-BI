"use client";

import React, { useState } from "react";
import { ChevronDown, ChevronRight, Lightbulb, Zap, Eye, FileCode, Globe, CheckCircle, BarChart3, ScrollText, HelpCircle } from "lucide-react";
import type { ReActTraceStep } from "./types";
import { getAgentRole, actionToStage } from "./AgentRoles";

interface MultiAgentTimelineProps {
  trace: ReActTraceStep[];
  thoughts?: string[];
  executionTime?: number;
}

const ACTION_ICONS: Record<string, React.ElementType> = {
  plan: ScrollText,
  search_web: Globe,
  generate_code: FileCode,
  review_code: CheckCircle,
  execute_code: Zap,
  analyze: BarChart3,
  finish: CheckCircle,
  unknown: HelpCircle,
};

function ObservationBadge({ status }: { status?: string }) {
  if (status === "success") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 border border-emerald-100">
        <CheckCircle size={10} /> 成功
      </span>
    );
  }
  if (status === "error") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2 py-0.5 text-[10px] font-semibold text-red-700 border border-red-100">
        ⚠️ 异常
      </span>
    );
  }
  return null;
}

function StepCard({ step, index, isLast }: { step: ReActTraceStep; index: number; isLast: boolean }) {
  const [expanded, setExpanded] = useState(false);
  const role = getAgentRole(step.action);
  const Icon = ACTION_ICONS[step.action] || HelpCircle;
  const stage = actionToStage(step.action);
  const hasObservation = step.observation && Object.keys(step.observation).length > 0;

  return (
    <div className="relative">
      {/* Timeline connector */}
      {!isLast && (
        <div className="absolute left-[19px] top-10 bottom-0 w-px bg-gradient-to-b from-slate-200 to-transparent" />
      )}

      <div className="flex gap-3">
        {/* Agent avatar circle */}
        <div className="relative flex flex-col items-center">
          <div
            className={`flex h-10 w-10 items-center justify-center rounded-xl border-2 shadow-sm transition-all ${role.bgColor} ${role.borderColor}`}
            title={role.description}
          >
            <Icon size={18} className={role.color} />
          </div>
          {stage && (
            <span
              className={`mt-1.5 rounded-full px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wider ${
                stage === "understand"
                  ? "bg-blue-50 text-blue-600"
                  : stage === "execute"
                  ? "bg-emerald-50 text-emerald-600"
                  : "bg-violet-50 text-violet-600"
              }`}
            >
              {stage === "understand" ? "理解" : stage === "execute" ? "执行" : "报告"}
            </span>
          )}
        </div>

        {/* Card content */}
        <div className="min-w-0 flex-1 pb-4">
          <div
            className={`rounded-xl border bg-white p-3 shadow-sm transition-all hover:shadow-md ${role.borderColor}`}
          >
            {/* Header */}
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-slate-100 text-[9px] font-bold text-slate-500">
                  {step.iteration}
                </span>
                <span className={`text-xs font-bold ${role.color}`}>{role.name}</span>
                <span className="text-[10px] text-slate-400 font-medium">{step.action}</span>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                {hasObservation && (
                  <ObservationBadge status={String(step.observation?.status || "")} />
                )}
                {hasObservation && (
                  <button
                    type="button"
                    onClick={() => setExpanded(!expanded)}
                    className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 transition-colors"
                    title={expanded ? "收起详情" : "展开详情"}
                  >
                    {expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                  </button>
                )}
              </div>
            </div>

            {/* Thought */}
            {step.thought && (
              <div className="mt-2 flex gap-2">
                <Lightbulb size={13} className="mt-0.5 shrink-0 text-amber-500" />
                <p className="text-[11px] leading-relaxed text-slate-600">{step.thought}</p>
              </div>
            )}

            {/* Expanded observation */}
            {expanded && hasObservation && (
              <div className="mt-2 rounded-lg border border-slate-100 bg-slate-50/80 p-2.5">
                <div className="flex items-center gap-1.5 mb-1.5">
                  <Eye size={11} className="text-slate-400" />
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">Observation</span>
                </div>
                <pre className="text-[10px] leading-relaxed text-slate-500 font-mono whitespace-pre-wrap overflow-x-auto"
                  style={{ maxHeight: "200px" }}
                >
                  {JSON.stringify(step.observation, null, 2)}
                </pre>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export default function MultiAgentTimeline({ trace, thoughts, executionTime }: MultiAgentTimelineProps) {
  if (!trace || trace.length === 0) {
    if (!thoughts || thoughts.length === 0) return null;
    // Fallback: show thoughts only
    return (
      <div className="space-y-2">
        {thoughts.map((thought, idx) => (
          <div key={idx} className="flex gap-2">
            <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#7c3aed] text-[10px] font-bold text-white">
              {idx + 1}
            </span>
            <p className="text-[11px] text-slate-600 leading-relaxed">{thought}</p>
          </div>
        ))}
      </div>
    );
  }

  // Agent usage summary
  const actionCounts = trace.reduce((acc, step) => {
    acc[step.action] = (acc[step.action] || 0) + 1;
    return acc;
  }, {} as Record<string, number>);

  const uniqueAgents = Object.entries(actionCounts)
    .filter(([action]) => action !== "unknown")
    .map(([action, count]) => ({ role: getAgentRole(action), count }));

  return (
    <div className="space-y-3">
      {/* Summary bar */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">
          协作智能体
        </span>
        {uniqueAgents.map(({ role, count }) => (
          <span
            key={role.id}
            className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium ${role.bgColor} ${role.color} ${role.borderColor}`}
          >
            <span>{role.icon}</span>
            <span>{role.name}</span>
            {count > 1 && <span className="text-[9px] opacity-70">×{count}</span>}
          </span>
        ))}
        {executionTime != null && (
          <span className="ml-auto text-[10px] text-slate-400 font-mono">
            ⏱️ {executionTime.toFixed(1)}s
          </span>
        )}
      </div>

      {/* Timeline */}
      <div className="py-1">
        {trace.map((step, idx) => (
          <StepCard
            key={`${step.iteration}-${step.action}-${idx}`}
            step={step}
            index={idx}
            isLast={idx === trace.length - 1}
          />
        ))}
      </div>
    </div>
  );
}
