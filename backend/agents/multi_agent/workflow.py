"""
多智能体工作流协调器
负责智能体的调度、执行流程控制、异常处理
"""
import asyncio
import logging
import time
from typing import Dict, List, Optional, Any, Callable

from .base import (
    AgentRole, AgentContext, Message, MessageType
)
from .agents import create_agent
from services.code_sandbox import execute_code

logger = logging.getLogger(__name__)


class WorkflowStatus:
    """工作流状态"""
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"


class MultiAgentWorkflow:
    """多智能体协作工作流"""

    def __init__(
        self,
        user_id: int,
        upload_dir: str,
        generated_dir: str,
        status_callback: Optional[Callable] = None
    ):
        self.user_id = user_id
        self.context = AgentContext()
        self.context.user_upload_dir = upload_dir
        self.context.user_generated_dir = generated_dir
        self.context.user_id = user_id

        self.status = WorkflowStatus.PENDING
        self.status_callback = status_callback or self._default_status_callback
        self.execution_trace: List[Dict] = []
        self.start_time: Optional[float] = None
        self.end_time: Optional[float] = None

        # 创建所有智能体实例
        self.agents = {
            role: create_agent(role, self.context)
            for role in AgentRole
        }

    def _default_status_callback(self, status: Dict):
        """默认状态回调"""
        logger.info(f"📊 [{status.get('stage', '')}] {status.get('message', '')}")

    async def run(
        self,
        query: str,
        selected_files: List[str],
        file_block: str,
        mode: str = "analysis",
        output_type: str = "auto"
    ) -> Dict[str, Any]:
        """
        执行完整的多智能体工作流

        Args:
            query: 用户查询
            selected_files: 用户已上传的文件列表
            file_block: 文件上下文描述
            mode: 执行模式
            output_type: 输出类型

        Returns:
            最终分析结果
        """
        self.start_time = time.time()
        self.status = WorkflowStatus.RUNNING
        self.context.original_query = query

        result = {
            "success": False,
            "query": query,
            "selected_files": selected_files,
            "execution_trace": [],
            "final_report": "",
            "generated_files": [],
            "downloaded_files": [],
            "error": None
        }

        try:
            # =================================================================
            # Step 1: 📋 Planner - 任务规划
            # =================================================================
            self._update_status("planning", "🤖 【规划师】正在分析需求，制定执行计划...")
            planner = self.agents[AgentRole.PLANNER]
            planner_result = await planner.run({
                "query": query,
                "selected_files": selected_files,
                "mode": mode,
                "output_type": output_type
            })

            self.execution_trace.append({
                "role": "planner",
                "step": 1,
                "result": planner_result,
                "timestamp": time.time()
            })

            next_role = planner_result.get("next_role", AgentRole.RESEARCHER)
            plan = planner_result.get("planner_decision", {})

            # =================================================================
            # Step 2: 🔍 Researcher - 数据检索（如果需要）
            # =================================================================
            downloaded_files = []
            if next_role == AgentRole.RESEARCHER or plan.get("requires_online_search"):
                self._update_status("researching", "🔍 【检索员】正在全网搜索相关数据文件...")

                researcher = self.agents[AgentRole.RESEARCHER]
                researcher_result = await researcher.run({
                    "query": query,
                    "preferred_types": plan.get("preferred_file_types", [])
                })

                downloaded_files = researcher_result.get("downloaded_files", [])
                if downloaded_files:
                    filenames = [f["filename"] for f in downloaded_files]
                    selected_files.extend(filenames)
                    file_block += f"\n\n自动下载的文件：{filenames}"
                    self._update_status(
                        "researching",
                        f"✅ 【检索员】成功下载 {len(downloaded_files)} 个文件: {', '.join(filenames[:2])}"
                    )
                else:
                    self._update_status("researching", "⚠️ 【检索员】未找到可下载的相关文件，将基于已有数据继续分析")

                self.execution_trace.append({
                    "role": "researcher",
                    "step": 2,
                    "result": researcher_result,
                    "timestamp": time.time()
                })

            # =================================================================
            # Step 3: 💻 Coder - 代码生成
            # =================================================================
            self._update_status("coding", "💻 【工程师】正在编写数据分析代码...")

            coder = self.agents[AgentRole.CODER]
            coder_result = await coder.run({
                "query": query,
                "file_block": file_block,
                "selected_files": selected_files,
                "mode": mode,
                "output_type": output_type
            })

            code = coder_result.get("code", "")

            self.execution_trace.append({
                "role": "coder",
                "step": 3,
                "result": {"code_length": len(code)},
                "timestamp": time.time()
            })

            # =================================================================
            # Step 4: ✅ Reviewer - 代码审查与修复
            # =================================================================
            self._update_status("reviewing", "✅ 【审查员】正在检查代码质量...")

            reviewer = self.agents[AgentRole.REVIEWER]
            reviewer_result = await reviewer.run({"code": code})

            review_passed = reviewer_result.get("review_passed", False)
            final_code = reviewer_result.get("final_code", code)

            if reviewer_result.get("code_modified"):
                self._update_status("reviewing", "🔧 【审查员】发现并修复了代码问题，正在重新验证...")

            self.execution_trace.append({
                "role": "reviewer",
                "step": 4,
                "result": {
                    "review_passed": review_passed,
                    "issues_found": reviewer_result.get("issues_found", [])
                },
                "timestamp": time.time()
            })

            # =================================================================
            # Step 5: ⚡ 执行代码
            # =================================================================
            self._update_status("executing", "⚡ 正在执行分析代码...")

            execution_result = execute_code(final_code, user_id=self.user_id)

            if execution_result.get("success"):
                self._update_status("executing", "✅ 代码执行成功")
            else:
                error_msg = execution_result.get("stderr", "")[:200]
                self._update_status("executing", f"⚠️ 代码执行出现问题: {error_msg}")

            self.execution_trace.append({
                "role": "code_execution",
                "step": 5,
                "result": {
                    "success": execution_result.get("success"),
                    "stdout_length": len(execution_result.get("stdout", "")),
                    "stderr_length": len(execution_result.get("stderr", ""))
                },
                "timestamp": time.time()
            })

            # =================================================================
            # Step 6: 📊 Analyst - 深度分析
            # =================================================================
            self._update_status("analyzing", "📊 【分析师】正在提取深度业务洞察...")

            analyst = self.agents[AgentRole.ANALYST]
            analyst_result = await analyst.run({
                "query": query,
                "code": final_code,
                "execution_result": execution_result
            })

            self.execution_trace.append({
                "role": "analyst",
                "step": 6,
                "result": {"insights_count": len(analyst_result.get("insights", {}))},
                "timestamp": time.time()
            })

            # =================================================================
            # Step 7: 📈 Visualizer - 可视化优化
            # =================================================================
            self._update_status("visualizing", "📈 【可视化专家】正在优化图表展示...")

            visualizer = self.agents[AgentRole.VISUALIZER]
            visualizer_result = await visualizer.run({
                "insights": analyst_result.get("insights", {}),
                "generated_files": execution_result.get("generated_files", [])
            })

            self.execution_trace.append({
                "role": "visualizer",
                "step": 7,
                "result": {"plot_count": visualizer_result.get("plot_count", 0)},
                "timestamp": time.time()
            })

            # =================================================================
            # Step 8: 📝 Reporter - 报告生成
            # =================================================================
            self._update_status("reporting", "📝 【报告官】正在整合生成最终分析报告...")

            reporter = self.agents[AgentRole.REPORTER]
            reporter_result = await reporter.run({
                "query": query,
                "execution_result": execution_result,
                "generated_files": execution_result.get("generated_files", []),
                "downloaded_files": downloaded_files
            })

            self.execution_trace.append({
                "role": "reporter",
                "step": 8,
                "result": {"report_length": len(reporter_result.get("report", ""))},
                "timestamp": time.time()
            })

            # =================================================================
            # 完成！
            # =================================================================
            self.status = WorkflowStatus.COMPLETED
            self.end_time = time.time()

            result.update({
                "success": True,
                "final_report": reporter_result.get("report", ""),
                "generated_files": execution_result.get("generated_files", []),
                "downloaded_files": downloaded_files,
                "final_code": final_code,
                "code_reviewed": reviewer_result.get("code_modified", False),
                "execution_plan": plan,
                "insights": analyst_result.get("insights", {}),
                "execution_time": round(self.end_time - self.start_time, 2)
            })

            self._update_status("complete", f"🎉 分析完成！耗时 {result['execution_time']} 秒")

        except Exception as e:
            self.status = WorkflowStatus.FAILED
            self.end_time = time.time()
            logger.error(f"多智能体工作流执行失败: {e}", exc_info=True)

            result.update({
                "success": False,
                "error": str(e),
                "execution_time": round(self.end_time - self.start_time, 2)
            })

            self._update_status("failed", f"❌ 分析失败: {str(e)[:100]}")

        result["execution_trace"] = self.execution_trace
        return result

    def _update_status(self, stage: str, message: str):
        """更新状态并触发回调"""
        status_data = {
            "stage": stage,
            "message": message,
            "timestamp": time.time()
        }
        self.status_callback(status_data)

    def get_execution_summary(self) -> Dict:
        """获取执行摘要"""
        return {
            "status": self.status,
            "execution_time": round((self.end_time or time.time()) - (self.start_time or time.time()), 2),
            "steps_completed": len(self.execution_trace),
            "trace": self.execution_trace
        }


class MultiAgentWorkflowLite:
    """轻量级多智能体工作流 - 适用于简单场景"""

    def __init__(
        self,
        user_id: int,
        upload_dir: str,
        generated_dir: str,
        status_callback: Optional[Callable] = None
    ):
        self.user_id = user_id
        self.upload_dir = upload_dir
        self.generated_dir = generated_dir
        self.status_callback = status_callback or (lambda x: None)

    async def run_simple(
        self,
        query: str,
        selected_files: List[str],
        file_block: str
    ) -> Dict[str, Any]:
        """简化的三阶段工作流：Coder → Review → Execute"""
        start_time = time.time()

        # 1. 代码生成
        context = AgentContext()
        coder = create_agent(AgentRole.CODER, context)
        self.status_callback({"stage": "coding", "message": "💻 正在生成分析代码..."})

        coder_result = await coder.execute({
            "query": query,
            "file_block": file_block,
            "selected_files": selected_files,
            "mode": "analysis",
            "output_type": "auto"
        })
        code = coder_result.get("code", "")

        # 2. 代码审查与执行
        self.status_callback({"stage": "reviewing", "message": "✅ 正在审查并执行代码..."})

        reviewer = create_agent(AgentRole.REVIEWER, context)
        review_result = await reviewer.execute({"code": code})

        final_code = review_result.get("final_code", code)
        execution_result = execute_code(final_code, user_id=self.user_id)

        # 3. 生成报告
        self.status_callback({"stage": "reporting", "message": "📝 正在生成分析报告..."})

        reporter = create_agent(AgentRole.REPORTER, context)
        reporter_result = await reporter.execute({
            "query": query,
            "execution_result": execution_result,
            "generated_files": execution_result.get("generated_files", []),
            "downloaded_files": []
        })

        return {
            "success": execution_result.get("success", False),
            "final_report": reporter_result.get("report", ""),
            "generated_files": execution_result.get("generated_files", []),
            "final_code": final_code,
            "stdout": execution_result.get("stdout", ""),
            "stderr": execution_result.get("stderr", ""),
            "execution_time": round(time.time() - start_time, 2)
        }
