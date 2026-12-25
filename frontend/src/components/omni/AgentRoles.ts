/**
 * 多智能体角色定义 — 与后端 MultiAgentReAct 的 Action 一一对应
 */
import type { AgentRole, AgentAction } from "./types";

export const AGENT_ROLES: Record<AgentAction, AgentRole> = {
  plan: {
    id: "plan",
    name: "任务规划师",
    icon: "📋",
    color: "text-blue-700",
    bgColor: "bg-blue-50",
    borderColor: "border-blue-200",
    description: "分解任务并制定执行策略",
  },
  search_web: {
    id: "search_web",
    name: "网络研究员",
    icon: "🔍",
    color: "text-amber-700",
    bgColor: "bg-amber-50",
    borderColor: "border-amber-200",
    description: "搜索并获取外部数据",
  },
  generate_code: {
    id: "generate_code",
    name: "代码工程师",
    icon: "💻",
    color: "text-purple-700",
    bgColor: "bg-purple-50",
    borderColor: "border-purple-200",
    description: "生成 Python 数据分析代码",
  },
  review_code: {
    id: "review_code",
    name: "代码审查员",
    icon: "✅",
    color: "text-indigo-700",
    bgColor: "bg-indigo-50",
    borderColor: "border-indigo-200",
    description: "审查代码安全性与正确性",
  },
  execute_code: {
    id: "execute_code",
    name: "执行引擎",
    icon: "⚡",
    color: "text-emerald-700",
    bgColor: "bg-emerald-50",
    borderColor: "border-emerald-200",
    description: "在沙箱中执行分析代码",
  },
  analyze: {
    id: "analyze",
    name: "洞察分析师",
    icon: "📊",
    color: "text-violet-700",
    bgColor: "bg-violet-50",
    borderColor: "border-violet-200",
    description: "从结果中提取业务洞察",
  },
  finish: {
    id: "finish",
    name: "报告撰写员",
    icon: "📝",
    color: "text-slate-700",
    bgColor: "bg-slate-50",
    borderColor: "border-slate-200",
    description: "生成最终分析报告",
  },
  unknown: {
    id: "unknown",
    name: "未知智能体",
    icon: "❓",
    color: "text-gray-700",
    bgColor: "bg-gray-50",
    borderColor: "border-gray-200",
    description: "无法识别的操作",
  },
};

export function getAgentRole(action: string): AgentRole {
  const key = action as AgentAction;
  return AGENT_ROLES[key] || AGENT_ROLES.unknown;
}

/** 将 ReAct action 映射到 Pipeline 阶段（用于顶部进度条） */
export function actionToStage(action: string): "understand" | "execute" | "report" | null {
  switch (action) {
    case "plan":
    case "search_web":
      return "understand";
    case "generate_code":
    case "review_code":
    case "execute_code":
      return "execute";
    case "analyze":
    case "finish":
      return "report";
    default:
      return null;
  }
}
