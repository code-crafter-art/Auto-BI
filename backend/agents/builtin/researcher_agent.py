"""
Researcher Agent - 数据检索员（深度优化版 v2.1）

负责全网搜索相关数据文件，下载并验证，智能筛选高质量数据源
"""
import time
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
    - 评估数据源可信度
    - 下载并验证文件质量
    - 为后续分析准备好高质量数据
    """

    role = AgentRole.RESEARCHER
    description = "搜索并下载相关数据文件，评估数据源质量"
    timeout_seconds = 300
    default_temperature = 0.2
    prompt_template = "researcher_search_query"

    def _register_capabilities(self) -> None:
        self.add_capability(AgentCapability(
            name="web_search",
            description="全网搜索相关文件，多关键词多格式并行搜索",
            version="2.1.0"
        ))
        self.add_capability(AgentCapability(
            name="source_evaluation",
            description="评估数据源可信度和数据质量",
            version="2.1.0"
        ))
        self.add_capability(AgentCapability(
            name="file_validation",
            description="验证下载文件的质量和可用性",
            version="2.1.0"
        ))
        self.add_capability(AgentCapability(
            name="query_generation",
            description="智能生成多样的搜索关键词",
            version="2.1.0"
        ))

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行搜索和下载（优化版本，支持并行搜索和质量评估）

        Args:
            input_data: 包含：
                - query: 用户查询
                - plan: 规划结果（包含搜索关键词）
        """
        start_time = time.time()

        query = input_data.get("query", "")
        plan = input_data.get("plan", {})

        upload_dir = self.context.upload_dir
        searcher = get_web_file_searcher()

        # 生成并扩展搜索关键词
        base_keywords = plan.get("search_keywords", [query])
        if not base_keywords:
            base_keywords = [query]

        # 扩展搜索关键词
        search_queries = self._expand_search_queries(base_keywords, plan)

        # 优先的文件类型
        file_types = plan.get("preferred_file_types", ["csv", "xlsx", "pdf"])

        self.context.log_execution(
            self.role, "search", "running",
            f"正在搜索相关文件，关键词: {search_queries[:3]}"
        )

        # 执行搜索（多关键词 + 多文件类型）
        all_results = await self._parallel_search(
            searcher, search_queries[:3], file_types[:2]
        )

        # 去重并按相关性排序
        unique_files = self._deduplicate_and_rank(all_results)

        if not unique_files:
            return {
                "success": True,
                "summary": "未搜索到可下载的相关文件，请尝试手动上传或调整搜索关键词",
                "files_found": 0,
                "downloaded_count": 0,
                "downloaded_files": [],
                "search_attempted": len(search_queries) * len(file_types)
            }

        self.context.log_execution(
            self.role, "download", "running",
            f"找到 {len(unique_files)} 个相关文件，开始下载验证..."
        )

        # 下载并验证文件（最多下载前 3 个最相关的）
        downloaded = []
        download_tasks = []

        for file_info in unique_files[:3]:
            try:
                # 评估数据源质量
                quality_score = self._evaluate_source_quality(file_info)
                file_info["quality_score"] = quality_score

                if quality_score < 50:
                    self.context.log_execution(
                        self.role, "quality_skip", "info",
                        f"数据源质量评分过低 ({quality_score})，跳过: {file_info['title'][:30]}"
                    )
                    continue

                filename = searcher.download_file(file_info['url'], upload_dir)
                if filename:
                    downloaded.append({
                        "filename": filename,
                        "title": file_info['title'],
                        "url": file_info['url'],
                        "file_type": file_info.get('file_type', 'unknown'),
                        "quality_score": quality_score,
                        "source_domain": file_info.get('domain', 'unknown'),
                        "snippet": file_info.get('snippet', '')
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
                if f['filename'] not in current_files:
                    current_files.append(f['filename'])
            self.context.set_shared("selected_files", current_files)

        elapsed = time.time() - start_time

        # 生成搜索质量报告
        quality_report = self._generate_quality_report(downloaded, unique_files)

        return {
            "success": True,
            "summary": f"成功下载 {len(downloaded)} 个高质量数据文件" if downloaded else "文件下载失败，请尝试手动上传",
            "files_found": len(unique_files),
            "downloaded_count": len(downloaded),
            "downloaded_files": downloaded,
            "all_results": unique_files,
            "execution_time": round(elapsed, 2),
            "quality_report": quality_report,
            "search_queries_used": search_queries[:5]
        }

    async def _parallel_search(
        self,
        searcher,
        queries: List[str],
        file_types: List[str]
    ) -> List[Dict]:
        """并行执行搜索"""
        all_results = []

        # 简化版本：串行搜索（真正的并行需要 async 版本的 searcher）
        for query in queries:
            for file_type in file_types:
                try:
                    results = searcher.search_files(
                        query,
                        file_type=file_type,
                        max_results=5
                    )
                    # 添加搜索来源信息
                    for r in results:
                        r['search_query'] = query
                        r['search_type'] = file_type
                    all_results.extend(results)
                except Exception as e:
                    self.context.log_execution(
                        self.role, "search_warning", "warning",
                        f"搜索 '{query}' ({file_type}) 失败: {e}"
                    )

        return all_results

    def _deduplicate_and_rank(self, results: List[Dict]) -> List[Dict]:
        """去重并按相关性排序"""
        seen_urls = set()
        unique_files = []

        for f in results:
            url = f.get('url', '')
            if not url or url in seen_urls:
                continue

            seen_urls.add(url)

            # 计算相关性分数
            relevance_score = self._calculate_relevance(f)
            f['relevance_score'] = relevance_score

            unique_files.append(f)

        # 按相关性分数降序排序
        unique_files.sort(key=lambda x: x.get('relevance_score', 0), reverse=True)

        return unique_files

    def _calculate_relevance(self, file_info: Dict) -> int:
        """计算文件的相关性分数"""
        score = 50  # 基础分

        title = file_info.get('title', '').lower()
        snippet = file_info.get('snippet', '').lower()
        full_text = title + " " + snippet

        # 数据相关词汇加分
        data_keywords = ['数据', '统计', '报告', 'dataset', 'data', 'statistics', 'report', 'csv', 'xlsx', 'excel']
        for kw in data_keywords:
            if kw in full_text:
                score += 10

        # 权威域名加分
        domain = file_info.get('domain', '')
        trusted_domains = ['.gov', '.edu', '.org', 'gov.cn', 'stats.', 'data.']
        for t in trusted_domains:
            if t in domain:
                score += 20

        # 文件类型偏好
        file_type = file_info.get('file_type', '')
        type_preference = {'csv': 15, 'xlsx': 15, 'xls': 10, 'pdf': 5}
        score += type_preference.get(file_type.lower(), 0)

        return min(score, 100)

    def _evaluate_source_quality(self, file_info: Dict) -> int:
        """评估数据源质量"""
        score = 50  # 基础分

        # 域名可信度
        domain = file_info.get('domain', '')
        trusted_domains = ['.gov', '.edu', '.ac.uk', 'gov.cn', '.org']
        for t in trusted_domains:
            if t in domain:
                score += 25

        # 标题中包含的可信度信号
        title = file_info.get('title', '')
        trust_signals = ['官方', 'official', '统计局', '统计', 'government', 'national', 'report']
        for s in trust_signals:
            if s in title.lower():
                score += 10

        # 文件大小/类型信号
        file_type = file_info.get('file_type', '')
        if file_type in ['csv', 'xlsx']:
            score += 10  # 结构化数据更有价值

        return min(score, 100)

    def _expand_search_queries(self, base_queries: List[str], plan: Dict) -> List[str]:
        """扩展搜索关键词"""
        expanded = base_queries.copy()

        # 添加文件类型限定
        for query in base_queries:
            for fmt in ['csv', 'excel', 'xlsx', 'pdf 报告', 'dataset']:
                expanded.append(f"{query} {fmt}")

        # 添加常见数据限定词
        data_qualifiers = ['公开数据', '统计数据', '公开数据集', 'raw data', 'statistics']
        for query in base_queries:
            for q in data_qualifiers[:2]:
                expanded.append(f"{query} {q}")

        # 去重并限制数量
        seen = set()
        unique = []
        for q in expanded:
            if q not in seen and len(q) > 2:
                seen.add(q)
                unique.append(q)

        return unique[:10]

    def _generate_quality_report(self, downloaded: List[Dict], all_results: List[Dict]) -> Dict[str, Any]:
        """生成搜索质量报告"""
        avg_quality = 0
        if downloaded:
            avg_quality = sum(f.get('quality_score', 0) for f in downloaded) / len(downloaded)

        high_quality_count = sum(1 for f in downloaded if f.get('quality_score', 0) >= 70)

        return {
            "total_results_found": len(all_results),
            "files_downloaded": len(downloaded),
            "average_quality_score": round(avg_quality, 1),
            "high_quality_files": high_quality_count,
            "quality_assessment": "优秀" if avg_quality >= 80 else "良好" if avg_quality >= 60 else "一般" if avg_quality >= 40 else "较差"
        }
