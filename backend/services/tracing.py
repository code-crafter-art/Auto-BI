"""
结构化 Trace 与可观测性服务
- 默认落盘 SQLite (backend/data/traces.db)，支撑 /api/metrics/summary 与 /api/metrics/traces
- 可选对接 Langfuse（配置 LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY 时自动启用）
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from config import settings

logger = logging.getLogger(__name__)


@dataclass
class SpanRecord:
    name: str
    kind: str = "node"  # node | tool | llm | guardrail | rag
    status: str = "ok"  # ok | error | blocked | skipped
    started_at: float = field(default_factory=time.time)
    duration_ms: int = 0
    tokens: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class TraceRun:
    trace_id: str
    session_id: Optional[str]
    user_id: Optional[int]
    mode: str
    query: str
    intent: Optional[str] = None
    status: str = "running"  # ok | error | interrupted
    sandbox_mode: Optional[str] = None
    guardrail_blocked: bool = False
    rag_hits: int = 0
    total_tokens: int = 0
    total_ms: int = 0
    error: Optional[str] = None
    spans: List[SpanRecord] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    _start_perf: float = field(default_factory=time.perf_counter, repr=False)

    def add_span(
        self,
        name: str,
        *,
        kind: str = "node",
        status: str = "ok",
        duration_ms: int = 0,
        tokens: int = 0,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SpanRecord:
        span = SpanRecord(
            name=name,
            kind=kind,
            status=status,
            duration_ms=int(duration_ms),
            tokens=int(tokens),
            metadata=metadata or {},
        )
        self.spans.append(span)
        self.total_tokens += int(tokens)
        return span

    @contextmanager
    def span(self, name: str, *, kind: str = "node", metadata: Optional[Dict[str, Any]] = None):
        t0 = time.perf_counter()
        meta = dict(metadata or {})
        status = "ok"
        try:
            yield meta
        except Exception as exc:
            status = "error"
            meta["error"] = str(exc)[:300]
            raise
        finally:
            self.add_span(
                name,
                kind=kind,
                status=status,
                duration_ms=int((time.perf_counter() - t0) * 1000),
                metadata=meta,
            )

    def finish(self, status: str = "ok", error: Optional[str] = None) -> None:
        self.status = status
        self.error = error
        self.total_ms = int((time.perf_counter() - self._start_perf) * 1000)


class TraceStore:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or settings.trace_db_file
        self._lock = threading.Lock()
        self._langfuse = None
        self._init_db()
        self._init_langfuse()

    def _init_db(self) -> None:
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS traces (
                    trace_id TEXT PRIMARY KEY,
                    session_id TEXT,
                    user_id INTEGER,
                    mode TEXT,
                    query TEXT,
                    intent TEXT,
                    status TEXT,
                    sandbox_mode TEXT,
                    guardrail_blocked INTEGER DEFAULT 0,
                    rag_hits INTEGER DEFAULT 0,
                    total_tokens INTEGER DEFAULT 0,
                    total_ms INTEGER DEFAULT 0,
                    error TEXT,
                    spans_json TEXT,
                    created_at TEXT
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_traces_created ON traces(created_at DESC)")
            conn.commit()

    def _init_langfuse(self) -> None:
        pk = (settings.LANGFUSE_PUBLIC_KEY or "").strip()
        sk = (settings.LANGFUSE_SECRET_KEY or "").strip()
        if not pk or not sk:
            return
        try:
            from langfuse import Langfuse  # type: ignore

            self._langfuse = Langfuse(
                public_key=pk,
                secret_key=sk,
                host=settings.LANGFUSE_HOST or "https://cloud.langfuse.com",
            )
            logger.info("✅ Langfuse 外部追踪已启用")
        except Exception as exc:
            logger.warning(f"⚠️ Langfuse 未启用（仅保留本地 Trace 库）: {exc}")

    def start_trace(
        self,
        *,
        query: str,
        mode: str = "unified",
        session_id: Optional[str] = None,
        user_id: Optional[int] = None,
    ) -> TraceRun:
        return TraceRun(
            trace_id=f"tr_{uuid.uuid4().hex[:16]}",
            session_id=session_id,
            user_id=user_id,
            mode=mode,
            query=query[:500],
        )

    def save_trace(self, run: TraceRun) -> None:
        if run.total_ms == 0:
            run.total_ms = int((time.perf_counter() - run._start_perf) * 1000)

        spans_payload = json.dumps([asdict(s) for s in run.spans], ensure_ascii=False, default=str)
        with self._lock:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO traces (
                        trace_id, session_id, user_id, mode, query, intent, status,
                        sandbox_mode, guardrail_blocked, rag_hits, total_tokens,
                        total_ms, error, spans_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run.trace_id,
                        run.session_id,
                        run.user_id,
                        run.mode,
                        run.query,
                        run.intent,
                        run.status,
                        run.sandbox_mode,
                        1 if run.guardrail_blocked else 0,
                        run.rag_hits,
                        run.total_tokens,
                        run.total_ms,
                        run.error,
                        spans_payload,
                        run.created_at,
                    ),
                )
                conn.commit()

        # 可选同步上报 Langfuse
        if self._langfuse is not None:
            try:
                lf_trace = self._langfuse.trace(
                    id=run.trace_id,
                    name=f"auto-bi:{run.mode}",
                    session_id=run.session_id,
                    user_id=str(run.user_id) if run.user_id is not None else None,
                    input={"query": run.query},
                    metadata={"intent": run.intent, "status": run.status, "sandbox_mode": run.sandbox_mode},
                )
                for sp in run.spans:
                    lf_trace.span(name=sp.name, metadata={**sp.metadata, "status": sp.status, "kind": sp.kind})
                self._langfuse.flush()
            except Exception as exc:
                logger.debug(f"Langfuse 上报失败（忽略）: {exc}")

    def list_traces(self, limit: int = 30) -> List[Dict[str, Any]]:
        limit = max(1, min(int(limit), 200))
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM traces ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        items = []
        for row in rows:
            d = dict(row)
            d["guardrail_blocked"] = bool(d.get("guardrail_blocked"))
            try:
                d["spans"] = json.loads(d.pop("spans_json") or "[]")
            except Exception:
                d["spans"] = []
            items.append(d)
        return items

    def get_summary(self) -> Dict[str, Any]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT status, intent, total_ms, total_tokens, guardrail_blocked, rag_hits FROM traces").fetchall()

        total = len(rows)
        if total == 0:
            return {
                "total_runs": 0,
                "success_rate": 0.0,
                "p50_ms": 0,
                "p95_ms": 0,
                "avg_ms": 0,
                "total_tokens": 0,
                "guardrail_blocks": 0,
                "rag_hit_rate": 0.0,
                "intents": {},
                "langfuse_enabled": self._langfuse is not None,
            }

        latencies = sorted(int(r["total_ms"] or 0) for r in rows)
        success_count = sum(1 for r in rows if r["status"] == "ok")
        blocks = sum(1 for r in rows if r["guardrail_blocked"])
        rag_used = sum(1 for r in rows if (r["rag_hits"] or 0) > 0)
        tokens = sum(int(r["total_tokens"] or 0) for r in rows)
        intents: Dict[str, int] = {}
        for r in rows:
            k = r["intent"] or "unknown"
            intents[k] = intents.get(k, 0) + 1

        def pct(p: float) -> int:
            idx = min(len(latencies) - 1, max(0, int(round((len(latencies) - 1) * p))))
            return latencies[idx]

        return {
            "total_runs": total,
            "success_rate": round(success_count * 100.0 / total, 1),
            "p50_ms": pct(0.50),
            "p95_ms": pct(0.95),
            "avg_ms": int(sum(latencies) / total),
            "total_tokens": tokens,
            "guardrail_blocks": blocks,
            "rag_hit_rate": round(rag_used * 100.0 / total, 1),
            "intents": intents,
            "langfuse_enabled": self._langfuse is not None,
        }


trace_store = TraceStore()
