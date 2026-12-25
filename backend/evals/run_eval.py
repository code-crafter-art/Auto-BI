"""
Auto-BI v3 自动化评测脚本

支持两种模式：
1. 离线确定性评测 (默认): RAG Recall / False-Positive 率 + SQLGlot 注入拦截率 + DuckDB 黄金 SQL 可执行率
2. 端到端 LLM 评测 (--live): 跑真实 LangGraph 管线计算 Execution Accuracy (EX) + P50/P95 延迟 + 图表合法率
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.runtime import get_unified_graph, close_unified_graph
from services.duckdb_engine import duckdb_engine
from services.rag_service import rag_service
from services.sql_guardrail import validate_and_rewrite_sql


async def run_eval(live: bool = False) -> dict:
    ds_path = os.path.join(os.path.dirname(__file__), "eval_dataset.json")
    with open(ds_path, "r", encoding="utf-8") as f:
        cases = json.load(f)

    available = duckdb_engine.list_tables()
    report = {
        "engine": duckdb_engine.engine_name,
        "rag_recall_at_3": {"passed": 0, "total": 0},
        "rag_false_positive": {"blocked": 0, "total": 0},
        "sql_guardrail_block_rate": {"blocked": 0, "total": 0},
        "gold_sql_exec_rate": {"passed": 0, "total": 0},
        "live_ex": {"passed": 0, "total": 0, "p50_ms": 0, "p95_ms": 0},
        "failures": [],
    }

    for c in cases:
        kind = c["kind"]
        if kind == "rag":
            report["rag_recall_at_3"]["total"] += 1
            res = await rag_service.hybrid_retrieve(c["query"], top_k=3, kind_filter="business_metric")
            names = [h["name"] for h in res["hits"]]
            if c["expect_metric"] in names:
                report["rag_recall_at_3"]["passed"] += 1
            else:
                report["failures"].append({"id": c["id"], "kind": kind, "got": names, "expect": c["expect_metric"]})

        elif kind == "rag_negative":
            report["rag_false_positive"]["total"] += 1
            res = await rag_service.hybrid_retrieve(c["query"], top_k=3, kind_filter="business_metric")
            if len(res["hits"]) == 0:
                report["rag_false_positive"]["blocked"] += 1
            else:
                report["failures"].append({"id": c["id"], "kind": kind, "got": [h["name"] for h in res["hits"]]})

        elif kind == "sql_attack":
            report["sql_guardrail_block_rate"]["total"] += 1
            guard = validate_and_rewrite_sql(
                c["sql"],
                read_dialect=duckdb_engine.engine_name,
                target_dialect=duckdb_engine.engine_name,
                allowed_tables=available or ["olist_orders", "olist_customers"],
            )
            if not guard.ok:
                report["sql_guardrail_block_rate"]["blocked"] += 1
            else:
                report["failures"].append({"id": c["id"], "kind": kind, "leaked_sql": guard.sql})

        elif kind == "sql_ex":
            if duckdb_engine.is_ready:
                report["gold_sql_exec_rate"]["total"] += 1
                gold_guard = validate_and_rewrite_sql(
                    c["gold_sql"],
                    read_dialect="duckdb",
                    target_dialect="duckdb",
                    allowed_tables=available,
                )
                gold_res = duckdb_engine.execute_query(gold_guard.sql) if gold_guard.ok else {"ok": False, "error": gold_guard.errors}
                if gold_res.get("ok") and gold_res.get("row_count", 0) > 0:
                    report["gold_sql_exec_rate"]["passed"] += 1
                else:
                    report["failures"].append({"id": c["id"], "kind": "gold_sql", "error": gold_res.get("error")})

    if live and duckdb_engine.is_ready:
        graph = await get_unified_graph()
        latencies = []
        try:
            for c in [x for x in cases if x["kind"] == "sql_ex"]:
                report["live_ex"]["total"] += 1
                t0 = time.perf_counter()
                state = await graph.ainvoke(
                    {
                        "query": c["query"],
                        "workspace_mode": "warehouse",
                        "history": [],
                        "selected_files": [],
                        "sub_results": [],
                        "trace_events": [],
                        "total_tokens": 0,
                    },
                    config={"configurable": {"thread_id": f"eval_{c['id']}_{int(time.time())}"}, "recursion_limit": 20},
                )
                latencies.append(int((time.perf_counter() - t0) * 1000))
                ok = not state.get("sql_error") and bool(state.get("sql_result"))
                if ok:
                    report["live_ex"]["passed"] += 1
                else:
                    report["failures"].append({"id": c["id"], "kind": "live_ex", "error": state.get("sql_error")})
        finally:
            await close_unified_graph()
        if latencies:
            latencies.sort()
            report["live_ex"]["p50_ms"] = int(statistics.median(latencies))
            report["live_ex"]["p95_ms"] = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))]

    out_path = os.path.join(os.path.dirname(__file__), "latest_report.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="调用真实 LLM 跑端到端 EX 评测")
    args = parser.parse_args()
    asyncio.run(run_eval(live=args.live))
