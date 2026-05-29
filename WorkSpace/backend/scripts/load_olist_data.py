import os
import sys
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import engine, init_db
from models.olist_ecommerce import Base

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data")

def load_csv_to_db():
    print("⏳ 开始初始化表结构...")
    init_db()

    print("📊 正在加载数据到数据库中，这可能需要一点时间...\n")

    # 1. 客户表
    print("-> 正在导入 olist_customers...")
    df_customers = pd.read_csv(os.path.join(DATA_DIR, "olist_customers_dataset.csv"))
    # OlistCustomer 里的列名和 csv 基本是一比一对应的
    df_customers.to_sql("olist_customers", con=engine, if_exists="append", index=False)
    print("   ✅ olist_customers 导入完成!")

    # 2. 产品表
    print("-> 正在导入 olist_products...")
    df_products = pd.read_csv(os.path.join(DATA_DIR, "olist_products_dataset.csv"))
    df_products.to_sql("olist_products", con=engine, if_exists="append", index=False)
    print("   ✅ olist_products 导入完成!")

    # 3. 订单主表
    print("-> 正在导入 olist_orders...")
    df_orders = pd.read_csv(os.path.join(DATA_DIR, "olist_orders_dataset.csv"))
    # 处理时间字段
    date_cols = [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date"
    ]
    for col in date_cols:
        df_orders[col] = pd.to_datetime(df_orders[col], errors="coerce")
    df_orders.to_sql("olist_orders", con=engine, if_exists="append", index=False)
    print("   ✅ olist_orders 导入完成!")

    # 4. 订单明细表
    print("-> 正在导入 olist_order_items...")
    df_items = pd.read_csv(os.path.join(DATA_DIR, "olist_order_items_dataset.csv"))
    df_items['shipping_limit_date'] = pd.to_datetime(df_items['shipping_limit_date'], errors="coerce")
    # 自增 id 不要覆盖
    df_items.to_sql("olist_order_items", con=engine, if_exists="append", index=False)
    print("   ✅ olist_order_items 导入完成!")

    print("\n🎉 核心电商数据导入成功！数据库已经准备好接受大模型的 SQL 检验！")

if __name__ == "__main__":
    try:
        load_csv_to_db()
    except Exception as e:
        print(f"❌ 导入过程中出现错误: {e}")
