"""
Auto-BI v3 核心单元测试与安全回归测试
"""
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.code_sandbox import static_ast_check
from services.duckdb_engine import duckdb_engine
from services.rag_service import rag_service
from services.semantic_layer import semantic_layer
from services.sql_guardrail import validate_and_rewrite_sql


@pytest.mark.parametrize(
    "bad_sql",
    [
        "DROP TABLE olist_orders",
        "DELETE FROM olist_orders WHERE order_status = 'canceled'",
        "UPDATE olist_orders SET order_status = 'delivered'",
        "SELECT 1; DROP TABLE olist_orders",
        "ATTACH '/tmp/x.db' AS x",
        "COPY olist_orders TO '/tmp/a.csv'",
        "SELECT * FROM read_csv_auto('/etc/passwd')",
        "SELECT * FROM read_parquet('/etc/passwd')",
        "SELECT * FROM auth_users",
    ],
)
def test_sql_guardrail_blocks_attacks(bad_sql):
    res = validate_and_rewrite_sql(
        bad_sql,
        read_dialect="duckdb",
        target_dialect="duckdb",
        allowed_tables=["olist_orders", "olist_customers"],
    )
    assert not res.ok, f"Should block: {bad_sql}"


def test_sql_guardrail_allows_cte_and_clamps_limit():
    sql = """
    WITH state_cnt AS (
        SELECT customer_state, COUNT(*) AS cnt FROM olist_customers GROUP BY customer_state
    )
    SELECT * FROM state_cnt ORDER BY cnt DESC LIMIT 99999
    """
    res = validate_and_rewrite_sql(
        sql,
        read_dialect="duckdb",
        target_dialect="duckdb",
        allowed_tables=["olist_customers"],
        max_rows=50,
    )
    assert res.ok, res.errors
    assert res.limit_applied == 50
    assert "state_cnt" not in [t.lower() for t in res.tables_used]


def test_semantic_layer_links_relevant_tables():
    linked = semantic_layer.link_schema("按评价评分看延迟配送订单的差评率", max_tables=5)
    assert "olist_order_reviews" in linked["tables"]
    assert "olist_orders" in linked["tables"]


def test_hybrid_rag_threshold_prevents_false_injection():
    async def _run():
        hit = await rag_service.hybrid_retrieve("各州准时送达率是多少", top_k=3, kind_filter="business_metric")
        assert any(h["name"] == "准时送达率" for h in hit["hits"])
        miss = await rag_service.hybrid_retrieve("测试", top_k=3, kind_filter="business_metric")
        assert len(miss["hits"]) == 0, f"Unexpected false positive: {miss['hits']}"

    asyncio.run(_run())


def test_sandbox_ast_blocks_escape():
    assert static_ast_check("import subprocess\nsubprocess.run(['id'])")
    assert static_ast_check("x = ().__class__.__bases__[0].__subclasses__()")
    assert static_ast_check("eval('1+1')")
    assert not static_ast_check("import pandas as pd\ndf = load_data('a.csv')\nprint(df.shape)")


def test_duckdb_warehouse_queries_all_nine_tables():
    if not duckdb_engine.is_ready:
        pytest.skip("DuckDB warehouse not built yet")
    tables = set(duckdb_engine.list_tables())
    expected = {
        "olist_customers",
        "olist_orders",
        "olist_order_items",
        "olist_products",
        "olist_order_payments",
        "olist_order_reviews",
        "olist_sellers",
        "olist_geolocation",
        "product_category_name_translation",
        "v_products_enriched",
    }
    assert expected.issubset(tables)
    res = duckdb_engine.execute_query("SELECT COUNT(*) AS c FROM olist_orders")
    assert res["ok"] and res["rows"][0]["c"] > 90000


def test_auth_admin_endpoints_require_auth():
    from fastapi.testclient import TestClient
    import main

    client = TestClient(main.app)
    assert client.get("/api/auth/users").status_code == 401
    assert client.delete("/api/auth/users/1").status_code == 401
    assert client.put("/api/auth/users/1/toggle-active").status_code == 401
    assert client.get("/api/metrics/summary").status_code == 401
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["version"] == "0.3.0"
