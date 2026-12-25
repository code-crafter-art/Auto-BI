import type { AgentAction, AgentRole } from "./types";

const BASE_MONO: Pick<AgentRole, "color" | "bgColor" | "borderColor"> = {
  color: "text-zinc-700",
  bgColor: "bg-zinc-50",
  borderColor: "border-zinc-200",
};

const BASE_OK: Pick<AgentRole, "color" | "bgColor" | "borderColor"> = {
  color: "text-emerald-700",
  bgColor: "bg-emerald-50",
  borderColor: "border-emerald-200",
};

const BASE_WARN: Pick<AgentRole, "color" | "bgColor" | "borderColor"> = {
  color: "text-amber-700",
  bgColor: "bg-amber-50",
  borderColor: "border-amber-200",
};

const BASE_ERR: Pick<AgentRole, "color" | "bgColor" | "borderColor"> = {
  color: "text-rose-700",
  bgColor: "bg-rose-50",
  borderColor: "border-rose-200",
};

export const AGENT_ROLES: Record<AgentAction, AgentRole> = {
  plan: { id: "plan", name: "规划路由", ...BASE_MONO, description: "识别意图、判断是否澄清或并行拆题" },
  search_metrics: { id: "search_metrics", name: "语义检索", ...BASE_MONO, description: "Hybrid RAG + 动态 Schema Linking" },
  profile: { id: "profile", name: "语义画像", ...BASE_MONO, description: "读取数仓表结构与指标字典" },
  profile_dataset: { id: "profile_dataset", name: "数据画像", ...BASE_MONO, description: "查看字段类型、空值率与样本" },
  generate_sql: { id: "generate_sql", name: "SQL 架构师", ...BASE_MONO, description: "结构化生成只读分析 SQL" },
  review_sql: { id: "review_sql", name: "AST 护栏", ...BASE_WARN, description: "SQLGlot 只读白名单与方言校验" },
  execute_sql: { id: "execute_sql", name: "DuckDB 引擎", ...BASE_OK, description: "只读 OLAP 高速执行查询" },
  query_uploaded_duckdb: { id: "query_uploaded_duckdb", name: "会话 DuckDB", ...BASE_OK, description: "对上传文件执行只读 SQL 聚合" },
  run_python_analysis: { id: "run_python_analysis", name: "安全沙箱", ...BASE_OK, description: "执行受限 Python 分析与绘图代码" },
  read_pdf_document: { id: "read_pdf_document", name: "PDF 解析", ...BASE_MONO, description: "提取 PDF 文本与表格" },
  web_search_info: { id: "web_search_info", name: "联网检索", ...BASE_WARN, description: "按用户授权搜索外部公开资料" },
  search_web: { id: "search_web", name: "联网检索", ...BASE_WARN, description: "搜索外部公开资料" },
  generate_code: { id: "generate_code", name: "代码生成", ...BASE_MONO, description: "生成 Python 分析脚本" },
  review_code: { id: "review_code", name: "代码检查", ...BASE_WARN, description: "AST 静态安全审查" },
  execute_code: { id: "execute_code", name: "安全沙箱", ...BASE_OK, description: "执行 Python 代码" },
  analyze: { id: "analyze", name: "洞察分析师", ...BASE_MONO, description: "汇总数据生成报告与 ECharts" },
  finish: { id: "finish", name: "报告撰写", ...BASE_MONO, description: "输出最终分析结论" },
  error: { id: "error", name: "异常", ...BASE_ERR, description: "步骤执行异常" },
  unknown: { id: "unknown", name: "节点", ...BASE_MONO, description: "工作流步骤" },
};

export function getAgentRole(action: string): AgentRole {
  return AGENT_ROLES[action as AgentAction] || AGENT_ROLES.unknown;
}

export function actionToStage(action: string): "understand" | "execute" | "report" | null {
  switch (action) {
    case "plan":
    case "search_metrics":
    case "profile":
    case "profile_dataset":
    case "search_web":
    case "web_search_info":
    case "read_pdf_document":
      return "understand";
    case "generate_sql":
    case "review_sql":
    case "execute_sql":
    case "query_uploaded_duckdb":
    case "generate_code":
    case "review_code":
    case "execute_code":
    case "run_python_analysis":
      return "execute";
    case "analyze":
    case "finish":
      return "report";
    default:
      return null;
  }
}
