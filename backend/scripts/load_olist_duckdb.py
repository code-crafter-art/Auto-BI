"""
幂等导入脚本：将全量 9 张 Olist CSV 导入 DuckDB，并创建规范化分析视图。
用法:
  python scripts/load_olist_duckdb.py --data-dir /path/to/olist_csvs --out backend/data/auto_bi.duckdb
"""
from __future__ import annotations

import argparse
import os
import sys

import duckdb

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import settings

TABLE_FILES = {
    "olist_customers": "olist_customers_dataset.csv",
    "olist_products": "olist_products_dataset.csv",
    "olist_orders": "olist_orders_dataset.csv",
    "olist_order_items": "olist_order_items_dataset.csv",
    "olist_order_payments": "olist_order_payments_dataset.csv",
    "olist_order_reviews": "olist_order_reviews_dataset.csv",
    "olist_sellers": "olist_sellers_dataset.csv",
    "olist_geolocation": "olist_geolocation_dataset.csv",
    "product_category_name_translation": "product_category_name_translation.csv",
}


def build_duckdb(data_dir: str, out_path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    tmp_path = out_path + ".tmp"
    if os.path.exists(tmp_path):
        os.remove(tmp_path)

    con = duckdb.connect(tmp_path)
    try:
        loaded = []
        for table, filename in TABLE_FILES.items():
            csv_path = os.path.join(data_dir, filename)
            if not os.path.exists(csv_path):
                print(f"[SKIP] 未找到 {csv_path}")
                continue
            print(f"[LOAD] {table} <- {filename}")
            con.execute(
                f'CREATE OR REPLACE TABLE "{table}" AS '
                f"SELECT * FROM read_csv_auto(?, header=true, ignore_errors=true)",
                [csv_path],
            )
            cnt = con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            print(f"       -> {cnt:,} 行")
            loaded.append(table)

        if "olist_products" in loaded and "product_category_name_translation" in loaded:
            con.execute(
                """
                CREATE OR REPLACE VIEW v_products_enriched AS
                SELECT
                    p.*,
                    t.product_category_name_english,
                    COALESCE(
                        NULLIF(TRIM(t.product_category_name_english), ''),
                        NULLIF(TRIM(p.product_category_name), ''),
                        'unknown'
                    ) AS category_en
                FROM olist_products p
                LEFT JOIN product_category_name_translation t
                  ON p.product_category_name = t.product_category_name
                """
            )
            print("[VIEW] v_products_enriched created")

        con.execute("CHECKPOINT")
    finally:
        con.close()

    os.replace(tmp_path, out_path)
    size_mb = os.path.getsize(out_path) / (1024 * 1024)
    print(f"\n✅ DuckDB 数仓构建完成: {out_path} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", required=True, help="包含 9 张 Olist CSV 的目录")
    parser.add_argument("--out", default=settings.duckdb_file, help="输出 DuckDB 文件路径")
    args = parser.parse_args()
    build_duckdb(args.data_dir, args.out)
