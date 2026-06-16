"""
Researcher Agent - 数据检索员
负责全网搜索相关数据文件，下载并验证
"""
from typing import Dict, Any, List

from agents.core import (
    BaseAgent,
    AgentRole,
    AgentCapability,
    register_agent
)
from services.web_file_searcher import get_web_file_searcher


@register_agent(AgentRole.RESEARCHER)
class ResearcherAgent(BaseAgent):
    """
    数据检索员

    职责：
    - 根据分析需求，智能生成搜索关键词
    - 全网搜索相关数据文件
    - 下载并验证文件质量
    - 为后续分析准备好数据
    """

    role = AgentRole.RESEARCHER
    description = "搜索并下载相关数据文件"
    timeout_seconds = 300

    def _register_capabilities(self) -> None:
        self.add_capability(AgentCapability(
            name="web_search",
            description="全网搜索相关文件"
        ))
        self.add_capability(AgentCapability(
            name="file_validation",
            description="验证下载文件的质量和可用性"
        ))

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行搜索和下载

        Args:
            input_data: 包含：
                - query: 用户查询
                - plan: 规划结果（包含搜索关键词）

        Returns:
            下载结果
        """
        query = input_data.get("query", "")
        plan = input_data.get("plan", {})

        upload_dir = self.context.upload_dir
        searcher = get_web_file_searcher()

        # 生成搜索关键词
        keywords = plan.get("search_keywords", [query])
        if not keywords:
            keywords = [query]

        file_types = plan.get("preferred_file_types", ["csv", "pdf", "xlsx"])

        # 执行搜索
        self.context.log_execution(
            self.role, "search", "running",
            f"正在搜索相关文件，关键词: {keywords}"
        )

        all_results = []
        for keyword in keywords[:3]:  # 最多用 3 个关键词搜索
            for file_type in file_types[:2]:  # 最多 2 种类型
                try:
                    results = searcher.search_files(
                        keyword,
                        file_type=file_type,
                        max_results=3
                    )
                    all_results.extend(results)
                except Exception as e:
                    self.context.log_execution(
                        self.role, "search_warning", "warning",
                        f"搜索 '{keyword}' 失败: {e}"
                    )

        # 去重
        seen_urls = set()
        unique_files = []
        for f in all_results:
            if f['url'] not in seen_urls:
                seen_urls.add(f['url'])
                unique_files.append(f)

        if not unique_files:
            return {
                "success": True,  # 检索任务完成，只是没有找到文件
                "summary": "未搜索到可下载的相关文件，请尝试手动上传",
                "files_found": 0,
                "downloaded_count": 0,
                "downloaded_files": []
            }

        # 下载文件（最多 3 个）
        self.context.log_execution(
            self.role, "download", "running",
            f"找到 {len(unique_files)} 个相关文件，开始下载..."
        )

        downloaded = []
        for file_info in unique_files[:3]:
            try:
                filename = searcher.download_file(file_info['url'], upload_dir)
                if filename:
                    downloaded.append({
                        "filename": filename,
                        "title": file_info['title'],
                        "url": file_info['url'],
                        "file_type": file_info.get('file_type', 'unknown')
                    })
            except Exception as e:
                self.context.log_execution(
                    self.role, "download_error", "warning",
                    f"下载 '{file_info['title'][:30]}' 失败: {e}"
                )

        # 更新上下文中的文件列表
        if downloaded:
            current_files = self.context.get_shared("selected_files", [])
            for f in downloaded:
                current_files.append(f['filename'])
            self.context.set_shared("selected_files", current_files)

        return {
            "success": True,
            "summary": f"成功下载 {len(downloaded)} 个文件" if downloaded else "文件下载失败",
            "files_found": len(unique_files),
            "downloaded_count": len(downloaded),
            "downloaded_files": downloaded,
            "all_results": unique_files
        }
