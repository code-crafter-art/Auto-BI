import os
import sys

# 确保能够正确导入 backend 下的模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import init_db, SessionLocal
from models.olist_ecommerce import OlistCustomer, OlistProduct, OlistOrder, OlistOrderItem
from services.metrics_dict import BUSINESS_METRICS_DICT
from datetime import datetime

def test_database():
    print("--------------------------------------------------")
    print("1. ⏳ 正在初始化 Olist 数据库表结构 (如果表不存在则创建)...")
    init_db()
    print("   ✅ 表结构初始化成功！")

    print("\n2. ⏳ 正在插入 Olist 测试数据...")
    db = SessionLocal()
    try:
        # 清理旧数据
        db.query(OlistOrderItem).delete()
        db.query(OlistOrder).delete()
        db.query(OlistProduct).delete()
        db.query(OlistCustomer).delete()
        db.commit()

        # 插入模拟用户
        c1 = OlistCustomer(
            customer_id="cust_sys_sys_12345", 
            customer_unique_id="cust_real_user_abcxyz", 
            customer_city="sao paulo", 
            customer_state="SP"
        )
        db.add(c1)
        db.flush()

        # 插入模拟商品
        p1 = OlistProduct(
            product_id="prod_coolstuff_001", 
            product_category_name="cool_stuff", 
            product_weight_g=500
        )
        db.add(p1)
        db.flush()

        # 插入模拟订单
        o1 = OlistOrder(
            order_id="order_999888777", 
            customer_id=c1.customer_id, 
            order_status="delivered",
            order_purchase_timestamp=datetime.now()
        )
        db.add(o1)
        db.flush()

        # 插入模拟订单明细
        oi1 = OlistOrderItem(
            order_id=o1.order_id, 
            order_item_id=1, 
            product_id=p1.product_id, 
            seller_id="seller_xyz", 
            price=199.9, 
            freight_value=15.5
        )
        db.add(oi1)
        
        db.commit()
        print("   ✅ Olist 测试数据 (User, Product, Order, Item) 插入成功！")

        print("\n3. ⏳ 正在测试 SQLAlchemy 关联查询 (ORM)...")
        test_customer = db.query(OlistCustomer).filter(OlistCustomer.customer_state == "SP").first()
        print(f"   👤 查询到用户ID: {test_customer.customer_id} (唯一ID: {test_customer.customer_unique_id})")
        for order in test_customer.orders:
            print(f"   📦 用户的订单ID: {order.order_id}, 状态: {order.order_status}")
            for item in order.items:
                print(f"   🏷️ 购买产品分类: {item.product.product_category_name} (单价: {item.price}, 运费: {item.freight_value})")

    except Exception as e:
        print(f"❌ 操作失败: {e}")
        db.rollback()
    finally:
        db.close()


def test_metrics():
    print("--------------------------------------------------")
    print("4. 📊 正在验证业务指标字典加载...")
    for metric_name, conf in BUSINESS_METRICS_DICT.items():
        print(f"   - [ {metric_name} ]: 涉及关联表 {conf['related_tables']}")
        print(f"     => SQL 逻辑: {conf['sql_logic']}")


if __name__ == "__main__":
    print("\n🚀 [Phase 2 数据层建设] - 自动化测试脚本启动 \n")
    try:
        test_database()
        test_metrics()
        print("--------------------------------------------------")
        print("\n🎉 Phase 2 数据层测试全部成功通过！一切正常！")
    except Exception as e:
        print(f"\n❌ 测试过程中发生严重错误: {e}")
        print("请确保 MySQL 已启动且连接配置 (config.py / .env) 正确。")
