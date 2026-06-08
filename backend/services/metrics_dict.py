from typing import Dict, Any

# ==============================================================
# Olist E-Commerce 业务指标字典 — 供 RAG 向量检索使用
# 每个指标包含：自然语言描述、核心 SQL 逻辑、关联表
# ==============================================================

BUSINESS_METRICS_DICT: Dict[str, Any] = {
    # === 物流与配送 ===
    "准时送达率": {
        "description": "在预估送达时间(order_estimated_delivery_date)之前成功送到客户手中的 delivered 订单数量占所有 delivered 订单数量的比例，衡量物流时效质量。",
        "sql_logic": "COUNT(CASE WHEN order_delivered_customer_date <= order_estimated_delivery_date THEN 1 END) * 100.0 / COUNT(*) AS on_time_delivery_rate",
        "related_tables": ["olist_orders"]
    },
    "平均配送天数": {
        "description": "从下单到实际送达的平均天数，计算 date_diff(order_delivered_customer_date, order_purchase_timestamp) 的平均值。",
        "sql_logic": "AVG(julianday(order_delivered_customer_date) - julianday(order_purchase_timestamp)) AS avg_delivery_days",
        "related_tables": ["olist_orders"]
    },
    "州级平均配送时长": {
        "description": "按客户所在州(customer_state)分组，计算每个州的平均配送天数。",
        "sql_logic": "SELECT c.customer_state, AVG(julianday(o.order_delivered_customer_date) - julianday(o.order_purchase_timestamp)) AS avg_delivery_days FROM olist_orders o JOIN olist_customers c ON o.customer_id = c.customer_id WHERE o.order_status = 'delivered' GROUP BY c.customer_state ORDER BY avg_delivery_days",
        "related_tables": ["olist_orders", "olist_customers"]
    },
    "延迟订单占比": {
        "description": "实际送达日期超过预估送达日期的订单占所有 delivered 订单的比例。",
        "sql_logic": "COUNT(CASE WHEN order_delivered_customer_date > order_estimated_delivery_date THEN 1 END) * 100.0 / COUNT(*) AS late_delivery_rate",
        "related_tables": ["olist_orders"]
    },

    # === 客户价值 ===
    "平均客单价 (AOV)": {
        "description": "每笔订单的平均总金额，包括商品价格(price)和运费(freight_value)。计算方式为 SUM(price + freight_value) / COUNT(DISTINCT order_id)。",
        "sql_logic": "SUM(price + freight_value) / COUNT(DISTINCT order_id) AS average_order_value",
        "related_tables": ["olist_order_items"]
    },
    "复购老客户占比": {
        "description": "购买过两次及以上的客户(customer_unique_id)数量占所有下过单客户数量的比例。",
        "sql_logic": "SELECT SUM(CASE WHEN order_count > 1 THEN 1 ELSE 0 END) * 100.0 / COUNT(*) as return_customer_rate FROM (SELECT c.customer_unique_id, COUNT(distinct o.order_id) as order_count FROM olist_customers c JOIN olist_orders o ON c.customer_id = o.customer_id GROUP BY c.customer_unique_id) as customer_orders",
        "related_tables": ["olist_customers", "olist_orders"]
    },
    "客户地域分布": {
        "description": "按客户所在州(customer_state)或城市(customer_city)统计客户数量分布，用于分析市场覆盖。州名使用两位大写字母缩写（SP=圣保罗, RJ=里约热内卢, MG=米纳斯吉拉斯, RS=南里奥格兰德, PR=巴拉那）。",
        "sql_logic": "SELECT c.customer_state, COUNT(DISTINCT c.customer_id) as customer_count FROM olist_customers c JOIN olist_orders o ON c.customer_id = o.customer_id GROUP BY c.customer_state ORDER BY customer_count DESC",
        "related_tables": ["olist_customers", "olist_orders"]
    },
    "新客户 vs 老客户订单量": {
        "description": "比较首次下单客户与复购客户的订单量。首次下单定义为该客户唯一ID下只有一笔订单。",
        "sql_logic": "SELECT CASE WHEN order_count = 1 THEN '新客户' ELSE '老客户' END as customer_type, COUNT(*) as customer_count FROM (SELECT c.customer_unique_id, COUNT(DISTINCT o.order_id) as order_count FROM olist_customers c JOIN olist_orders o ON c.customer_id = o.customer_id GROUP BY c.customer_unique_id) GROUP BY customer_type",
        "related_tables": ["olist_customers", "olist_orders"]
    },
    "高价值客户城市排名": {
        "description": "按城市统计客户平均消费金额排名，识别高价值客户聚集的城市。",
        "sql_logic": "SELECT c.customer_city, SUM(oi.price + oi.freight_value) / COUNT(DISTINCT o.order_id) as avg_city_aov, COUNT(DISTINCT o.order_id) as order_count FROM olist_customers c JOIN olist_orders o ON c.customer_id = o.customer_id JOIN olist_order_items oi ON o.order_id = oi.order_id GROUP BY c.customer_city HAVING order_count > 10 ORDER BY avg_city_aov DESC LIMIT 10",
        "related_tables": ["olist_customers", "olist_orders", "olist_order_items"]
    },

    # === 销售与商品 ===
    "热销产品分类 Top 10": {
        "description": "按被购买数量排序的商品分类(product_category_name)排名。",
        "sql_logic": "SELECT p.product_category_name, COUNT(oi.id) as total_sales FROM olist_products p JOIN olist_order_items oi ON p.product_id = oi.product_id GROUP BY p.product_category_name ORDER BY total_sales DESC LIMIT 10",
        "related_tables": ["olist_products", "olist_order_items"]
    },
    "营收最高产品分类 Top 10": {
        "description": "按商品分类汇总总营收(SUM of price)，排名前 10 的分类。",
        "sql_logic": "SELECT p.product_category_name, SUM(oi.price) as total_revenue FROM olist_products p JOIN olist_order_items oi ON p.product_id = oi.product_id GROUP BY p.product_category_name ORDER BY total_revenue DESC LIMIT 10",
        "related_tables": ["olist_products", "olist_order_items"]
    },
    "月度销售额趋势": {
        "description": "按月份统计总销售额(SUM of price)的时间序列趋势。",
        "sql_logic": "SELECT strftime('%Y-%m', o.order_purchase_timestamp) as year_month, SUM(oi.price) as monthly_revenue FROM olist_orders o JOIN olist_order_items oi ON o.order_id = oi.order_id WHERE o.order_status = 'delivered' GROUP BY year_month ORDER BY year_month",
        "related_tables": ["olist_orders", "olist_order_items"]
    },
    "产品分类利润率排名": {
        "description": "按商品分类计算平均利润（价格减运费比率），排名展示。",
        "sql_logic": "SELECT p.product_category_name, AVG(oi.price / NULLIF(oi.price + oi.freight_value, 0)) * 100 as avg_margin_pct FROM olist_products p JOIN olist_order_items oi ON p.product_id = oi.product_id GROUP BY p.product_category_name ORDER BY avg_margin_pct DESC",
        "related_tables": ["olist_products", "olist_order_items"]
    },
    "运费占比最高的商品分类": {
        "description": "运费(freight_value)占订单总金额比例最高的商品分类排名。",
        "sql_logic": "SELECT p.product_category_name, AVG(oi.freight_value / NULLIF(oi.price + oi.freight_value, 0)) * 100 as avg_freight_pct FROM olist_products p JOIN olist_order_items oi ON p.product_id = oi.product_id GROUP BY p.product_category_name ORDER BY avg_freight_pct DESC",
        "related_tables": ["olist_products", "olist_order_items"]
    },
    "商品单价分布区间": {
        "description": "将商品价格划分为几个区间（如 0-50, 50-100, 100-200, 200+），统计每个区间的订单量。",
        "sql_logic": "SELECT CASE WHEN oi.price < 50 THEN '0-50' WHEN oi.price < 100 THEN '50-100' WHEN oi.price < 200 THEN '100-200' ELSE '200+' END as price_range, COUNT(DISTINCT oi.order_id) as order_count, SUM(oi.price) as revenue FROM olist_order_items oi GROUP BY price_range ORDER BY price_range",
        "related_tables": ["olist_order_items"]
    },

    # === 区域分析 ===
    "各州订单量排名": {
        "description": "按客户所在州(customer_state)统计订单数量，从高到低排序。注意：州名为两位大写字母缩写。",
        "sql_logic": "SELECT c.customer_state, COUNT(o.order_id) as total_orders FROM olist_customers c JOIN olist_orders o ON c.customer_id = o.customer_id GROUP BY c.customer_state ORDER BY total_orders DESC",
        "related_tables": ["olist_customers", "olist_orders"]
    },
    "各州客单价排名": {
        "description": "按客户所在州统计平均客单价(AOV)，识别高消费力区域。",
        "sql_logic": "SELECT c.customer_state, SUM(oi.price + oi.freight_value) / COUNT(DISTINCT o.order_id) as state_avg_order_value FROM olist_customers c JOIN olist_orders o ON c.customer_id = o.customer_id JOIN olist_order_items oi ON o.order_id = oi.order_id GROUP BY c.customer_state ORDER BY state_avg_order_value DESC",
        "related_tables": ["olist_customers", "olist_orders", "olist_order_items"]
    },
    "城市维度订单密度": {
        "description": "按城市统计订单数量和客户数，用于识别高密度市场城市。",
        "sql_logic": "SELECT c.customer_city, c.customer_state, COUNT(DISTINCT o.order_id) as order_count, COUNT(DISTINCT c.customer_id) as customer_count FROM olist_customers c JOIN olist_orders o ON c.customer_id = o.customer_id GROUP BY c.customer_city ORDER BY order_count DESC LIMIT 20",
        "related_tables": ["olist_customers", "olist_orders"]
    },

    # === 订单状态 ===
    "订单状态分布": {
        "description": "按订单状态(order_status)统计各类状态的订单数量和占比。常见状态包括：delivered(已送达), processing(处理中), shipped(已发货), cancelled(已取消), unavailable(无货), invoiced(已开票)。",
        "sql_logic": "SELECT order_status, COUNT(*) as order_count, COUNT(*) * 100.0 / (SELECT COUNT(*) FROM olist_orders) as pct FROM olist_orders GROUP BY order_status ORDER BY order_count DESC",
        "related_tables": ["olist_orders"]
    },
    "取消订单分析": {
        "description": "分析已取消(cancelled)订单的占比及特征，按月统计取消率趋势。",
        "sql_logic": "SELECT strftime('%Y-%m', order_purchase_timestamp) as year_month, COUNT(*) as total_orders, SUM(CASE WHEN order_status = 'cancelled' THEN 1 ELSE 0 END) as cancelled_orders, SUM(CASE WHEN order_status = 'cancelled' THEN 1 ELSE 0 END) * 100.0 / COUNT(*) as cancel_rate FROM olist_orders GROUP BY year_month ORDER BY year_month",
        "related_tables": ["olist_orders"]
    },

    # === 时间分析 ===
    "季节性销售对比": {
        "description": "按季度统计销售额和订单量，分析季节性销售模式。",
        "sql_logic": "SELECT strftime('%Y', o.order_purchase_timestamp) as year, CASE WHEN CAST(strftime('%m', o.order_purchase_timestamp) AS INTEGER) BETWEEN 1 AND 3 THEN 'Q1' WHEN CAST(strftime('%m', o.order_purchase_timestamp) AS INTEGER) BETWEEN 4 AND 6 THEN 'Q2' WHEN CAST(strftime('%m', o.order_purchase_timestamp) AS INTEGER) BETWEEN 7 AND 9 THEN 'Q3' ELSE 'Q4' END as quarter, SUM(oi.price) as revenue, COUNT(DISTINCT o.order_id) as order_count FROM olist_orders o JOIN olist_order_items oi ON o.order_id = oi.order_id WHERE o.order_status = 'delivered' GROUP BY year, quarter ORDER BY year, quarter",
        "related_tables": ["olist_orders", "olist_order_items"]
    },
    "一周中各日订单量": {
        "description": "按星期几统计订单量分布，识别一周中的下单高峰日。",
        "sql_logic": "SELECT CASE CAST(strftime('%w', order_purchase_timestamp) AS INTEGER) WHEN 0 THEN '周日' WHEN 1 THEN '周一' WHEN 2 THEN '周二' WHEN 3 THEN '周三' WHEN 4 THEN '周四' WHEN 5 THEN '周五' WHEN 6 THEN '周六' END as weekday, COUNT(*) as order_count FROM olist_orders GROUP BY weekday ORDER BY order_count DESC",
        "related_tables": ["olist_orders"]
    },
    "每小时下单量分布": {
        "description": "按小时统计下单量分布，了解用户活跃时间段，用于确定最佳营销推送时间。",
        "sql_logic": "SELECT CAST(strftime('%H', order_purchase_timestamp) AS INTEGER) as hour, COUNT(*) as order_count FROM olist_orders GROUP BY hour ORDER BY hour",
        "related_tables": ["olist_orders"]
    },

    # === 综合 ===
    "客户生命周期价值 (LTV) 排名": {
        "description": "按客户唯一ID计算总消费金额并排名，识别最高价值客户。",
        "sql_logic": "SELECT c.customer_unique_id, c.customer_city, c.customer_state, COUNT(DISTINCT o.order_id) as order_count, SUM(oi.price + oi.freight_value) as total_spent FROM olist_customers c JOIN olist_orders o ON c.customer_id = o.customer_id JOIN olist_order_items oi ON o.order_id = oi.order_id WHERE o.order_status = 'delivered' GROUP BY c.customer_unique_id ORDER BY total_spent DESC LIMIT 20",
        "related_tables": ["olist_customers", "olist_orders", "olist_order_items"]
    },
    "畅销商品 + 高评价关联": {
        "description": "商品分类的畅销度与配送准时率的交叉分析，找出既畅销又配送可靠的明星品类。",
        "sql_logic": "SELECT p.product_category_name, COUNT(DISTINCT oi.order_id) as sales_count, AVG(CASE WHEN o.order_delivered_customer_date <= o.order_estimated_delivery_date THEN 1.0 ELSE 0.0 END) * 100 as on_time_rate FROM olist_products p JOIN olist_order_items oi ON p.product_id = oi.product_id JOIN olist_orders o ON oi.order_id = o.order_id WHERE o.order_status = 'delivered' GROUP BY p.product_category_name HAVING sales_count > 5 ORDER BY sales_count DESC",
        "related_tables": ["olist_products", "olist_order_items", "olist_orders"]
    },
    "运费总额 vs 商品总额月度对比": {
        "description": "按月对比总运费(freight_value)和总商品金额(price)，分析物流成本占比趋势。",
        "sql_logic": "SELECT strftime('%Y-%m', o.order_purchase_timestamp) as year_month, SUM(oi.price) as total_price, SUM(oi.freight_value) as total_freight, SUM(oi.freight_value) / NULLIF(SUM(oi.price), 0) * 100 as freight_pct FROM olist_orders o JOIN olist_order_items oi ON o.order_id = oi.order_id WHERE o.order_status = 'delivered' GROUP BY year_month ORDER BY year_month",
        "related_tables": ["olist_orders", "olist_order_items"]
    },
}

# ==============================================================
# 通用数据分析方法知识库 — 供上传数据工作区和经典分析共同检索
# 不绑定固定表结构，避免把任意上传数据行级向量化。
# 每个条目包含：适用场景、分析方法/代码生成要点、适用数据形态
# ==============================================================

ANALYSIS_PLAYBOOKS_DICT: Dict[str, Any] = {
    "数据质量体检": {
        "description": "适用于任何新上传数据集。先检查行列规模、字段类型、缺失值、重复行、异常值、唯一值数量和日期范围，帮助判断数据是否适合继续分析。",
        "sql_logic": "使用 pandas 输出 df.shape、df.dtypes、df.isna().mean()、df.duplicated().sum()、数值列 describe()、分类列 value_counts().head(10)。",
        "related_tables": ["uploaded_dataset", "csv", "excel", "json", "sqlite"]
    },
    "探索性数据分析 EDA": {
        "description": "适用于用户希望了解数据整体特征、关键分布、异常和初步业务洞察的场景。",
        "sql_logic": "按字段类型分层：数值列做分布/箱线图/相关性，分类列做 Top N 频数，时间列做趋势聚合，最后输出 3-5 条可验证洞察。",
        "related_tables": ["uploaded_dataset"]
    },
    "时间序列趋势分析": {
        "description": "适用于包含日期/时间字段的数据，例如销售额、订单量、活跃用户、库存等随时间变化的指标。",
        "sql_logic": "识别 datetime 字段，按日/周/月聚合目标指标，绘制趋势线，补充环比/同比/移动平均，并标注峰值、低谷和异常波动。",
        "related_tables": ["date_column", "metric_column"]
    },
    "分类占比与 TopN 分析": {
        "description": "适用于品类、地区、渠道、用户类型等分类字段，帮助找出贡献最高的类别和长尾结构。",
        "sql_logic": "对分类字段 groupby 聚合计数或金额，展示 Top 10/Top 15；类别过多时合并为“其他”，避免图表过密。",
        "related_tables": ["category_column", "metric_column"]
    },
    "相关性与驱动因素分析": {
        "description": "适用于多个数值字段之间关系探索，例如价格、销量、折扣、评分、时长等指标之间的相关性。",
        "sql_logic": "选择数值列，计算 Pearson/Spearman 相关系数矩阵，绘制热力图；避免把 ID 类字段误当连续变量。",
        "related_tables": ["numeric_columns"]
    },
    "异常值识别与处理": {
        "description": "适用于用户要求清洗异常值、识别离群点或解释极端记录的场景。",
        "sql_logic": "对数值列使用 IQR 或 z-score 标记异常；输出异常比例、示例记录和处理建议。编辑模式下新增异常标记列而不是直接删除原始数据。",
        "related_tables": ["numeric_columns"]
    },
    "缺失值处理策略": {
        "description": "适用于数据清洗/编辑任务。根据字段类型和缺失率选择删除、填充、保留标记或业务默认值。",
        "sql_logic": "先计算缺失率；缺失率低可删除行，数值列可用中位数/分组中位数填充，分类列可填“未知”，时间列谨慎插补；输出处理前后对比。",
        "related_tables": ["uploaded_dataset"]
    },
    "用户分群分析": {
        "description": "适用于有用户、客户、会员、账号等实体字段的数据，用于按消费、活跃、频次或行为特征划分群体。",
        "sql_logic": "按用户 ID 聚合频次、金额、最近时间等特征；可用 RFM 分层或简单分位数分组，输出各群体规模与价值差异。",
        "related_tables": ["user_id", "amount", "event_time"]
    },
    "漏斗转化分析": {
        "description": "适用于包含事件步骤的数据，例如访问-注册-下单-支付-复购等路径。",
        "sql_logic": "按用户统计各步骤是否完成，计算每一步转化率和流失率，输出最大流失环节和优化建议。",
        "related_tables": ["user_id", "event_name", "event_time"]
    },
    "生成可交付分析报告": {
        "description": "适用于用户希望获得可汇报结果时。报告应先结论、后证据，并列出图表/表格文件。",
        "sql_logic": "报告结构：结论摘要、数据说明、关键发现、图表解释、业务建议、风险与下一步；图表命名清晰并保存到 GENERATED_DIR。",
        "related_tables": ["report", "chart", "table"]
    },
}
