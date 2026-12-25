"""
Hybrid RAG + Rerank + Golden SQL 记忆服务

升级点：
1. 解耦 EMBEDDING_* / RERANK_* 配置，避免切换主 LLM 时 Embedding 404
2. 混合检索：Dense 向量 (ChromaDB) + Sparse BM25 (rank_bm25 中文双字/词切分) → RRF 融合
3. 可选 Reranker (SiliconFlow /v1/rerank) 精排
4. 相关性阈值截断：无关查询返回空列表，彻底杜绝强行注入脏指标
5. Golden SQL 飞轮：存储经用户确认的高质量问答 SQL 对，动态 Few-Shot 注入
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import chromadb
import httpx
from rank_bm25 import BM25Okapi

from config import settings
from services.semantic_layer import semantic_layer

logger = logging.getLogger(__name__)

CHROMA_DB_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "chroma_data")


def _tokenize_zh_en(text: str) -> List[str]:
    """轻量中英混合分词（英文小写词 + 中文单字/双字/三字 n-gram）"""
    text = (text or "").lower()
    tokens: List[str] = []
    for seg in re.findall(r"[a-z0-9_]+|[\u4e00-\u9fff]+", text):
        if re.fullmatch(r"[\u4e00-\u9fff]+", seg):
            if len(seg) == 1:
                tokens.append(seg)
            else:
                for n in (2, 3):
                    if len(seg) >= n:
                        tokens.extend(seg[i : i + n] for i in range(len(seg) - n + 1))
                tokens.append(seg)
        else:
            tokens.append(seg)
    return tokens


def _rrf_merge(rankings: List[List[str]], k: int = 60) -> Dict[str, float]:
    scores: Dict[str, float] = {}
    for ranking in rankings:
        for rank_idx, item_id in enumerate(ranking):
            scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (k + rank_idx + 1)
    return scores


class RAGService:
    def __init__(self):
        self._lock = threading.Lock()
        self._dense_ready = False
        self.client = None
        self.collection = None
        self._items: List[Dict[str, Any]] = []
        self._items_by_id: Dict[str, Dict[str, Any]] = {}
        self._bm25: Optional[BM25Okapi] = None
        self._golden_path = settings.golden_sql_file
        self._reload_local_index()
        self._init_chromadb()

    def _reload_local_index(self) -> None:
        self._items = list(semantic_layer.iter_knowledge_items())
        self._items_by_id = {it["id"]: it for it in self._items}
        corpus = [_tokenize_zh_en(f"{it['name']} {it['description']} {it['document']}") for it in self._items]
        self._bm25 = BM25Okapi(corpus) if corpus else None

    def _init_chromadb(self) -> None:
        api_key, base_url, model = settings.effective_embedding_config
        if not api_key or not base_url:
            logger.info("📚 RAG 运行于纯本地 BM25 混合模式（未配置独立 Embedding 端点）")
            return
        try:
            from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction

            os.makedirs(CHROMA_DB_DIR, exist_ok=True)
            self.client = chromadb.PersistentClient(path=CHROMA_DB_DIR)
            ef = OpenAIEmbeddingFunction(api_key=api_key, api_base=base_url, model_name=model)
            self.collection = self.client.get_or_create_collection(
                name="semantic_metrics_v3",
                embedding_function=ef,
                metadata={"hnsw:space": "cosine"},
            )
            self._dense_ready = True
            logger.info(f"✅ ChromaDB Hybrid RAG 就绪 (model={model})")
        except Exception as exc:
            logger.warning(f"⚠️ ChromaDB 初始化失败，降级为本地 BM25: {exc}")
            self._dense_ready = False

    def reload_embedding_client(self) -> bool:
        """管理后台更新 API Key / Embedding 配置后热重载 Chroma 客户端，无需重启进程。"""
        with self._lock:
            self._dense_ready = False
            self.collection = None
            self.client = None
            self._init_chromadb()
            if self._dense_ready and self.collection is not None:
                try:
                    self.init_knowledge_base()
                except Exception as exc:
                    logger.warning(f"热重载向量库同步失败，保持 BM25: {exc}")
                    self._dense_ready = False
            return self._dense_ready

    def init_knowledge_base(self) -> int:
        semantic_layer.reload()
        self._reload_local_index()
        if not self._dense_ready or self.collection is None:
            logger.info(f"📚 BM25 知识库就绪，共 {len(self._items)} 条语义条目")
            return len(self._items)

        ids, docs, metas = [], [], []
        for it in self._items:
            ids.append(it["id"])
            docs.append(it["document"])
            metas.append({
                "name": it["name"],
                "kind": it["kind"],
                "sql_logic": it["logic"],
                "related_tables": it["related"],
                "content_hash": hashlib.sha1((it["document"] + it["logic"]).encode("utf-8")).hexdigest(),
            })

        try:
            existing = self.collection.get()
            existing_ids = set(existing.get("ids") or [])
            stale = sorted(existing_ids - set(ids))
            if stale:
                self.collection.delete(ids=stale)
            if ids:
                self.collection.upsert(ids=ids, documents=docs, metadatas=metas)
            logger.info(f"📚 Hybrid RAG 向量库同步完成: {len(ids)} 条")
            return len(ids)
        except Exception as exc:
            logger.warning(f"⚠️ 向量同步失败，自动降级为 BM25: {exc}")
            self._dense_ready = False
            return len(self._items)

    def _bm25_search(self, query: str, top_k: int = 6) -> List[tuple[str, float]]:
        if not self._bm25 or not self._items:
            return []
        tokens = _tokenize_zh_en(query)
        if not tokens:
            return []
        scores = self._bm25.get_scores(tokens)
        ranked = sorted(
            [(self._items[i]["id"], float(scores[i])) for i in range(len(self._items))],
            key=lambda x: x[1],
            reverse=True,
        )
        return [(item_id, s) for item_id, s in ranked[:top_k] if s > 0.0]

    def _dense_search(self, query: str, top_k: int = 6) -> List[tuple[str, float]]:
        if not self._dense_ready or self.collection is None:
            return []
        try:
            res = self.collection.query(query_texts=[query], n_results=min(top_k, max(1, len(self._items))))
            ids = (res.get("ids") or [[]])[0]
            dists = (res.get("distances") or [[]])[0]
            out = []
            for item_id, dist in zip(ids, dists):
                sim = max(0.0, 1.0 - float(dist))  # cosine distance → similarity
                if sim >= settings.RAG_MIN_SCORE:
                    out.append((item_id, sim))
            return out
        except Exception as exc:
            err_s = str(exc)
            if "401" in err_s or "404" in err_s or "Invalid" in err_s or "invalid" in err_s:
                self._dense_ready = False
                logger.warning(f"Dense 向量检索鉴权/端点不可用，本进程切换纯 BM25 模式: {exc}")
            else:
                logger.warning(f"Dense 向量检索失败，回退 BM25: {exc}")
            return []

    async def _rerank(self, query: str, candidate_ids: List[str], top_n: int) -> Optional[List[tuple[str, float]]]:
        api_key, base_url, model = settings.effective_rerank_config
        if not api_key or not base_url or len(candidate_ids) <= 1:
            return None
        docs = [self._items_by_id[cid]["document"] for cid in candidate_ids if cid in self._items_by_id]
        if not docs:
            return None
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(
                    f"{base_url}/rerank",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={"model": model, "query": query, "documents": docs, "top_n": min(top_n, len(docs))},
                )
                resp.raise_for_status()
                data = resp.json()
            results = data.get("results") or []
            ranked = []
            for r in results:
                idx = r.get("index")
                score = float(r.get("relevance_score", 0.0))
                if idx is not None and 0 <= idx < len(candidate_ids) and score >= settings.RAG_MIN_SCORE:
                    ranked.append((candidate_ids[idx], score))
            return ranked
        except Exception as exc:
            logger.debug(f"Rerank 调用跳过: {exc}")
            return None

    async def hybrid_retrieve(
        self,
        query: str,
        *,
        top_k: int = 3,
        kind_filter: Optional[str] = None,
    ) -> Dict[str, Any]:
        """执行 BM25 + Dense + RRF + 可选 Rerank + 阈值过滤"""
        bm25_hits = self._bm25_search(query, top_k=8)
        dense_hits = self._dense_search(query, top_k=8)

        bm25_ids = [i for i, _ in bm25_hits]
        dense_ids = [i for i, _ in dense_hits]
        bm25_score_map = dict(bm25_hits)
        dense_score_map = dict(dense_hits)

        if not bm25_ids and not dense_ids:
            return {"hits": [], "retrieval_mode": "dense+bm25" if self._dense_ready else "bm25_only", "reranked": False}

        rrf_scores = _rrf_merge([x for x in (dense_ids, bm25_ids) if x])
        merged_ids = sorted(rrf_scores.keys(), key=lambda i: rrf_scores[i], reverse=True)
        if kind_filter:
            merged_ids = [i for i in merged_ids if self._items_by_id.get(i, {}).get("kind") == kind_filter]
        candidates = merged_ids[:6]

        reranked_pairs = await self._rerank(query, candidates, top_n=top_k)
        used_rerank = reranked_pairs is not None

        hits = []
        if reranked_pairs is not None:
            for item_id, score in reranked_pairs[:top_k]:
                it = self._items_by_id.get(item_id)
                if it:
                    hits.append({**it, "score": round(score, 4), "source": "rerank"})
        else:
            # 无 rerank 时：BM25 需达到基本词法相关性阈值（短词如 "GMV"/"复购" 放宽阈值防误杀）
            min_bm25 = 0.6 if len((query or "").strip()) <= 4 else 1.1
            for item_id in candidates[:top_k]:
                it = self._items_by_id.get(item_id)
                if not it:
                    continue
                d_sim = dense_score_map.get(item_id, 0.0)
                b_sc = bm25_score_map.get(item_id, 0.0)
                if d_sim == 0.0 and b_sc < min_bm25:
                    continue
                hits.append({
                    **it,
                    "score": round(d_sim if d_sim > 0 else min(0.99, b_sc / 10.0), 4),
                    "source": "hybrid_rrf" if (d_sim > 0 and b_sc > 0) else ("dense" if d_sim > 0 else "bm25"),
                })

        return {
            "hits": hits,
            "retrieval_mode": "dense+bm25" if self._dense_ready else "bm25_only",
            "reranked": used_rerank,
        }

    def format_hits(self, hits: List[Dict[str, Any]], max_chars: int = 2400) -> tuple[str, List[str]]:
        if not hits:
            return "", []
        blocks = []
        related_tables: List[str] = []
        for h in hits:
            label = "认证指标" if h.get("kind") == "business_metric" else "分析剧本"
            blocks.append(
                f"[{label}] {h['name']} (score={h.get('score', 0)}, {h.get('source', '')})\n"
                f"口径说明: {h.get('description', '')}\n"
                f"关联对象: {h.get('related', '')}\n"
                f"参考逻辑:\n{h.get('logic', '')}"
            )
            for t in (h.get("related") or "").split(","):
                if t.strip() and t.strip() not in related_tables:
                    related_tables.append(t.strip())
        text = "### 语义知识库命中（严格遵守指标口径）\n\n" + "\n\n---\n\n".join(blocks)
        if len(text) > max_chars:
            text = text[:max_chars].rstrip() + "\n...（已截断）"
        return text, related_tables

    # ── Golden SQL 记忆飞轮 ──
    def _load_golden(self) -> List[Dict[str, Any]]:
        if not os.path.exists(self._golden_path):
            return []
        try:
            with open(self._golden_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def add_golden_sql(self, *, question: str, sql: str, dataset: str = "olist", notes: str = "") -> Dict[str, Any]:
        os.makedirs(os.path.dirname(self._golden_path), exist_ok=True)
        entry = {
            "id": hashlib.sha1(f"{dataset}:{question}:{sql}".encode("utf-8")).hexdigest()[:12],
            "question": question.strip(),
            "sql": sql.strip(),
            "dataset": dataset,
            "notes": notes.strip(),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            items = self._load_golden()
            items = [x for x in items if x.get("id") != entry["id"]]
            items.append(entry)
            with open(self._golden_path, "w", encoding="utf-8") as f:
                json.dump(items[-200:], f, ensure_ascii=False, indent=2)
        return entry

    def search_golden_sql(self, query: str, *, dataset: str = "olist", top_k: int = 2) -> List[Dict[str, Any]]:
        items = [x for x in self._load_golden() if x.get("dataset") == dataset]
        if not items:
            return []
        corpus = [_tokenize_zh_en(x.get("question", "")) for x in items]
        bm25 = BM25Okapi(corpus)
        q_tokens = _tokenize_zh_en(query)
        if not q_tokens:
            return []
        scores = bm25.get_scores(q_tokens)
        ranked = sorted(
            [(items[i], float(scores[i])) for i in range(len(items))],
            key=lambda pair: pair[1],
            reverse=True,
        )
        return [item for item, sc in ranked[:top_k] if sc >= 1.0]

    def list_golden_sql(self) -> List[Dict[str, Any]]:
        return list(reversed(self._load_golden()))

    # ── 兼容旧接口 ──
    def query_with_expansion(self, query_text: str, n_results: int = 3):
        bm25_hits = self._bm25_search(query_text, top_k=n_results)
        selected = [self._items_by_id[i] for i, sc in bm25_hits if sc >= 1.0 and i in self._items_by_id]
        if not selected:
            return {"ids": [[]], "metadatas": [[]], "documents": [[]]}
        return {
            "ids": [[it["id"] for it in selected]],
            "metadatas": [[{"name": it["name"], "kind": it["kind"], "sql_logic": it["logic"], "related_tables": it["related"]} for it in selected]],
            "documents": [[it["document"] for it in selected]],
        }

    def format_results(self, results: Optional[dict[str, Any]], title: str = "【知识库检索命中】", max_chars: int = 2400) -> str:
        if not results or not results.get("ids") or not results["ids"][0]:
            return ""
        hits = []
        for item_id, meta, doc in zip(results["ids"][0], results["metadatas"][0], results["documents"][0]):
            hits.append({
                "id": item_id,
                "name": meta.get("name", item_id),
                "kind": meta.get("kind", "business_metric"),
                "description": doc,
                "related": meta.get("related_tables", ""),
                "logic": meta.get("sql_logic", ""),
                "score": 1.0,
                "source": "bm25",
            })
        text, _ = self.format_hits(hits, max_chars=max_chars)
        return text


rag_service = RAGService()
