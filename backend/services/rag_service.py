import hashlib
import logging
import os
import re
from typing import Any, Optional

import chromadb
from dotenv import load_dotenv

from config import settings
from services.metrics_dict import ANALYSIS_PLAYBOOKS_DICT, BUSINESS_METRICS_DICT

load_dotenv()
logger = logging.getLogger(__name__)

CHROMA_DB_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "chroma_data")
PLACEHOLDER_KEYS = {"your_api_key_here", "your_llm_api_key_here", ""}


class RAGService:
    def __init__(self):
        self._ready = False
        self.client = None
        self.collection = None
        self.embedding_function = None
        self._init_chromadb()

    def _init_chromadb(self):
        """初始化 ChromaDB；不可用时自动降级为本地词法检索。"""
        api_key = (settings.LLM_API_KEY or os.getenv("LLM_API_KEY") or "").strip()
        if api_key in PLACEHOLDER_KEYS:
            logger.warning("⚠️ 未配置可用 LLM_API_KEY，RAG 将使用本地词法检索兜底")
            return

        try:
            from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction

            self.client = chromadb.PersistentClient(path=CHROMA_DB_DIR)
            self.embedding_function = OpenAIEmbeddingFunction(
                api_key=api_key,
                api_base=settings.LLM_BASE_URL or os.getenv("LLM_BASE_URL"),
                model_name="BAAI/bge-m3",
            )
            self.collection = self.client.get_or_create_collection(
                name="business_metrics",
                embedding_function=self.embedding_function,
                metadata={"hnsw:space": "cosine"},
            )
            self._ready = True
            logger.info("✅ ChromaDB RAG 就绪")
        except Exception as e:
            logger.warning(f"⚠️ ChromaDB 初始化失败，RAG 将使用本地词法检索兜底: {e}")

    def _iter_knowledge_items(self):
        for metric_name, conf in BUSINESS_METRICS_DICT.items():
            yield {
                "id": metric_name,
                "name": metric_name,
                "kind": "business_metric",
                "document": f"指标名称: {metric_name}\n指标定义与描述: {conf['description']}",
                "description": conf["description"],
                "logic": conf["sql_logic"],
                "related": ",".join(conf["related_tables"]),
            }
        for playbook_name, conf in ANALYSIS_PLAYBOOKS_DICT.items():
            yield {
                "id": f"playbook::{playbook_name}",
                "name": playbook_name,
                "kind": "analysis_playbook",
                "document": f"分析方法: {playbook_name}\n适用场景与说明: {conf['description']}",
                "description": conf["description"],
                "logic": conf["sql_logic"],
                "related": ",".join(conf["related_tables"]),
            }

    def init_knowledge_base(self):
        """同步知识库到 Chroma；同时保持词法兜底始终可用。"""
        items = list(self._iter_knowledge_items())
        if not self._ready or self.collection is None:
            logger.info(f"📚 RAG 词法知识库就绪，共 {len(items)} 条；Chroma 未就绪，跳过向量同步")
            return 0

        documents, metadatas, ids = [], [], []
        for item in items:
            ids.append(item["id"])
            documents.append(item["document"])
            metadatas.append({
                "name": item["name"],
                "kind": item["kind"],
                "sql_logic": item["logic"],
                "related_tables": item["related"],
                "content_hash": hashlib.sha1((item["document"] + item["logic"]).encode("utf-8")).hexdigest(),
            })

        try:
            existing = self.collection.get()
            existing_ids = set(existing.get("ids", [])) if existing else set()
            stale_ids = sorted(existing_ids - set(ids))
            if stale_ids:
                self.collection.delete(ids=stale_ids)
                logger.info(f"📚 RAG 删除过期知识条目 {len(stale_ids)} 条")

            self.collection.upsert(documents=documents, metadatas=metadatas, ids=ids)
            logger.info(f"📚 RAG 知识库同步完成，共 {len(ids)} 条")
            return len(ids)
        except Exception as e:
            logger.warning(f"📚 RAG 向量知识库同步失败，将继续使用词法兜底: {e}")
            return 0

    def query_metric(self, query_text: str, n_results: int = 3):
        return self.query_with_expansion(query_text, n_results=n_results)

    def query_with_expansion(self, query_text: str, n_results: int = 3):
        expanded = self._expand_query(query_text)
        if self._ready and self.collection is not None:
            try:
                result = self.collection.query(
                    query_texts=[query_text, expanded] if expanded != query_text else [query_text],
                    n_results=n_results,
                )
                if result and result.get("ids") and any(result.get("ids", [])):
                    return result
            except Exception as e:
                logger.warning(f"📚 RAG 向量检索失败，使用词法兜底: {e}")

        return self._lexical_query(query_text, n_results=n_results)

    def format_results(self, results: Optional[dict[str, Any]], title: str = "【知识库检索命中】", max_chars: int = 2600) -> str:
        if not results or not results.get("ids"):
            return ""

        seen = set()
        fragments = []
        for id_list, meta_list, doc_list in zip(
            results.get("ids", []),
            results.get("metadatas", []),
            results.get("documents", []),
        ):
            for item_id, meta, doc in zip(id_list or [], meta_list or [], doc_list or []):
                if item_id in seen:
                    continue
                seen.add(item_id)
                meta = meta or {}
                kind = meta.get("kind", "business_metric")
                label = "业务指标" if kind == "business_metric" else "分析方法"
                name = meta.get("name") or str(item_id).replace("playbook::", "")
                related = meta.get("related_tables", "")
                logic = meta.get("sql_logic", "")
                fragments.append(
                    f"{label}: {name}\n"
                    f"说明: {doc}\n"
                    f"适用/关联: {related}\n"
                    f"口径/方法: {logic}"
                )

        if not fragments:
            return ""
        text = f"{title}:\n\n" + "\n\n---\n\n".join(fragments)
        if len(text) > max_chars:
            return text[:max_chars].rstrip() + "\n...（知识库内容已截断）"
        return text

    def _expand_query(self, query_text: str) -> str:
        keywords = re.findall(r"[\w一-鿿]+", query_text)
        expanded = " ".join(keywords[:8]) if len(keywords) > 3 else query_text
        return expanded or query_text

    def _tokenize(self, text: str) -> set[str]:
        raw_tokens = re.findall(r"[A-Za-z0-9_]+|[一-鿿]+", text.lower())
        tokens: set[str] = set()
        for token in raw_tokens:
            if re.fullmatch(r"[一-鿿]+", token):
                tokens.add(token)
                for size in (2, 3):
                    if len(token) >= size:
                        tokens.update(token[i:i + size] for i in range(len(token) - size + 1))
            else:
                tokens.add(token)
        return {token for token in tokens if token.strip()}

    def _lexical_query(self, query_text: str, n_results: int = 3):
        query_tokens = self._tokenize(query_text)
        query_lower = query_text.lower()
        scored = []
        for item in self._iter_knowledge_items():
            blob = " ".join([
                item["id"],
                item["name"],
                item["document"],
                item["description"],
                item["logic"],
                item["related"],
            ]).lower()
            doc_tokens = self._tokenize(blob)
            overlap = query_tokens & doc_tokens
            score = len(overlap) * 3
            if item["name"].lower() in query_lower:
                score += 8
            if query_lower and query_lower in blob:
                score += 5
            if score > 0:
                scored.append((score, item))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        selected = [item for _, item in scored[:max(1, n_results)]]
        if not selected:
            return {"ids": [[]], "metadatas": [[]], "documents": [[]]}

        return {
            "ids": [[item["id"] for item in selected]],
            "metadatas": [[{
                "name": item["name"],
                "kind": item["kind"],
                "sql_logic": item["logic"],
                "related_tables": item["related"],
                "retrieval": "lexical_fallback",
            } for item in selected]],
            "documents": [[item["document"] for item in selected]],
        }


rag_service = RAGService()
