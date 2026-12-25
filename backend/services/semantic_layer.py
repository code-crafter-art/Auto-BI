"""
YAML 语义层服务 (Semantic Layer & Dynamic Schema Linking)

借鉴 WrenAI / Cube 理念：
- 将业务指标口径、实体关联、字段说明与值域映射抽离为 Git 可版本控制的 YAML
- 提供基于查询语义的动态 Schema 剪枝（Schema Linking），避免裸塞全量 DDL
"""
from __future__ import annotations

import logging
import os
import re
from typing import Any, Dict, List, Optional

import yaml

from config import settings

logger = logging.getLogger(__name__)


class SemanticLayer:
    def __init__(self, yaml_path: Optional[str] = None):
        self.yaml_path = yaml_path or settings.semantic_model_file
        self.model: Dict[str, Any] = {}
        self.reload()

    def reload(self) -> None:
        if not os.path.exists(self.yaml_path):
            logger.warning(f"语义层文件不存在: {self.yaml_path}")
            self.model = {"tables": {}, "joins": [], "metrics": [], "playbooks": [], "value_mappings": {}}
            return
        with open(self.yaml_path, "r", encoding="utf-8") as f:
            self.model = yaml.safe_load(f) or {}
        logger.info(
            f"✅ 语义层已加载: {len(self.tables)} 张表/视图, "
            f"{len(self.metrics)} 个认证指标, {len(self.playbooks)} 个分析剧本"
        )

    @property
    def dataset_name(self) -> str:
        return self.model.get("dataset", "olist")

    @property
    def tables(self) -> Dict[str, Dict[str, Any]]:
        return self.model.get("tables") or {}

    @property
    def joins(self) -> List[str]:
        return self.model.get("joins") or []

    @property
    def metrics(self) -> List[Dict[str, Any]]:
        return self.model.get("metrics") or []

    @property
    def playbooks(self) -> List[Dict[str, Any]]:
        return self.model.get("playbooks") or []

    @property
    def value_mappings(self) -> Dict[str, Dict[str, str]]:
        return self.model.get("value_mappings") or {}

    def allowed_tables(self) -> List[str]:
        return list(self.tables.keys())

    def iter_knowledge_items(self):
        """供 Hybrid RAG 索引使用"""
        for m in self.metrics:
            mid = m.get("id") or m.get("name")
            name = m.get("name", mid)
            desc = m.get("description", "")
            tags = " ".join(m.get("tags") or [])
            yield {
                "id": f"metric::{mid}",
                "name": name,
                "kind": "business_metric",
                "document": f"指标名称: {name}\n说明: {desc}\n标签: {tags}",
                "description": desc,
                "logic": (m.get("sql_logic") or "").strip(),
                "related": ",".join(m.get("related_tables") or []),
            }
        for p in self.playbooks:
            pid = p.get("id") or p.get("name")
            name = p.get("name", pid)
            desc = p.get("description", "")
            tags = " ".join(p.get("tags") or [])
            yield {
                "id": f"playbook::{pid}",
                "name": name,
                "kind": "analysis_playbook",
                "document": f"分析剧本: {name}\n说明: {desc}\n标签: {tags}",
                "description": desc,
                "logic": (p.get("logic") or "").strip(),
                "related": "uploaded_dataset,olist",
            }

    def link_schema(
        self,
        query: str,
        *,
        available_tables: Optional[List[str]] = None,
        rag_tables: Optional[List[str]] = None,
        max_tables: int = 5,
    ) -> Dict[str, Any]:
        """
        动态 Schema Linking：只选出与用户提问最相关的表、关联关系与值域提示。
        """
        q_lower = (query or "").lower()
        q_tokens = set(re.findall(r"[a-z0-9_]+|[\u4e00-\u9fff]{2,}", q_lower))
        rag_set = {t.strip().lower() for t in (rag_tables or []) if t.strip()}
        avail_set = {t.lower() for t in available_tables} if available_tables else None

        scored: List[tuple[int, str]] = []
        for tname, tconf in self.tables.items():
            if avail_set is not None and tname.lower() not in avail_set:
                continue
            score = 0
            if tname.lower() in rag_set:
                score += 10
            if tname.lower() in q_lower:
                score += 8
            for kw in tconf.get("keywords") or []:
                kw_l = str(kw).lower()
                if kw_l and kw_l in q_lower:
                    score += 4
            col_blob = " ".join((tconf.get("columns") or {}).keys()).lower()
            for tok in q_tokens:
                if len(tok) >= 3 and tok in col_blob:
                    score += 2
            if score > 0:
                scored.append((score, tname))

        scored.sort(key=lambda x: x[0], reverse=True)
        selected = [t for _, t in scored[:max_tables]]

        # 保障核心订单链路可用：如果选到明细但没选订单主表，补齐 olist_orders
        if "olist_order_items" in selected and "olist_orders" not in selected and (avail_set is None or "olist_orders" in avail_set):
            selected.append("olist_orders")
        if "olist_products" in selected and "v_products_enriched" in self.tables and (avail_set is None or "v_products_enriched" in avail_set):
            if "v_products_enriched" not in selected:
                selected.append("v_products_enriched")

        # 兜底：完全没命中关键词时给核心 4 表/视图
        if not selected:
            defaults = ["olist_orders", "olist_customers", "olist_order_items", "v_products_enriched"]
            selected = [t for t in defaults if t in self.tables and (avail_set is None or t.lower() in avail_set)]

        selected_lower = {t.lower() for t in selected}
        relevant_joins = [
            j for j in self.joins
            if sum(1 for t in selected_lower if t in j.lower()) >= 2
        ]

        # 按需注入值域映射提示
        value_hints: List[str] = []
        if any(t in selected_lower for t in ("olist_customers", "olist_sellers")):
            states = self.value_mappings.get("customer_state", {})
            value_hints.append("州名缩写示例: " + ", ".join(f"{k}={v.split(' ')[0]}" for k, v in list(states.items())[:8]))
        if "olist_orders" in selected_lower:
            statuses = self.value_mappings.get("order_status", {})
            value_hints.append("订单状态枚举: " + ", ".join(f"'{k}'({v})" for k, v in statuses.items()))
        if "olist_order_payments" in selected_lower:
            pays = self.value_mappings.get("payment_type", {})
            value_hints.append("支付方式枚举: " + ", ".join(f"'{k}'({v})" for k, v in pays.items()))
        if any(t in selected_lower for t in ("v_products_enriched", "olist_products")):
            cats = self.value_mappings.get("category_hints_zh_to_en", {})
            value_hints.append(
                "品类中文→英文提示（优先查 v_products_enriched.category_en）: "
                + ", ".join(f"{k}→'{v}'" for k, v in list(cats.items())[:12])
            )

        return {
            "tables": selected,
            "joins": relevant_joins,
            "value_hints": value_hints,
            "prompt_text": self.format_schema_prompt(selected, relevant_joins, value_hints),
        }

    def format_schema_prompt(
        self,
        selected_tables: List[str],
        relevant_joins: List[str],
        value_hints: List[str],
    ) -> str:
        lines = ["### 语义层 Schema（已按问题动态剪枝）"]
        for tname in selected_tables:
            conf = self.tables.get(tname) or {}
            lines.append(f"\n**{tname}** — {conf.get('description', '')}")
            for col, desc in (conf.get("columns") or {}).items():
                lines.append(f"  - `{col}`: {desc}")
        if relevant_joins:
            lines.append("\n### 推荐关联关系")
            for j in relevant_joins:
                lines.append(f"  - {j}")
        if value_hints:
            lines.append("\n### 值域映射提示")
            for h in value_hints:
                lines.append(f"  - {h}")
        return "\n".join(lines)

    def get_full_overview(self) -> Dict[str, Any]:
        return {
            "dataset": self.dataset_name,
            "engine": self.model.get("engine", "duckdb"),
            "description": self.model.get("description", ""),
            "tables": [
                {
                    "name": tname,
                    "description": tconf.get("description", ""),
                    "columns": list((tconf.get("columns") or {}).keys()),
                }
                for tname, tconf in self.tables.items()
            ],
            "metrics": [
                {"id": m.get("id"), "name": m.get("name"), "description": m.get("description"), "related_tables": m.get("related_tables", [])}
                for m in self.metrics
            ],
        }


semantic_layer = SemanticLayer()
