from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from database import Base

class OlistCustomer(Base):
    """客户表 (Customers)"""
    __tablename__ = "olist_customers"

    customer_id = Column(String(50), primary_key=True, index=True, comment="每次订单对应生成的系统级ID")
    customer_unique_id = Column(String(50), index=True, comment="用户真实唯一的ID")
    customer_zip_code_prefix = Column(String(20), comment="用户邮编前缀")
    customer_city = Column(String(100), comment="用户所在城市")
    customer_state = Column(String(20), comment="用户所在州")

    # 关联 (一个特定订单对应的customer只能有一条记录)
    orders = relationship("OlistOrder", back_populates="customer")


class OlistProduct(Base):
    """商品表 (Products)"""
    __tablename__ = "olist_products"

    product_id = Column(String(50), primary_key=True, index=True, comment="商品唯一ID")
    product_category_name = Column(String(100), index=True, comment="商品分类名称")
    product_name_lenght = Column(Integer, comment="商品名长度")
    product_description_lenght = Column(Integer, comment="商品描述长度")
    product_photos_qty = Column(Integer, comment="商品图片数量")
    product_weight_g = Column(Float, comment="商品重量(g)")
    product_length_cm = Column(Float, comment="商品长度(cm)")
    product_height_cm = Column(Float, comment="商品高度(cm)")
    product_width_cm = Column(Float, comment="商品宽度(cm)")

    # 关联
    order_items = relationship("OlistOrderItem", back_populates="product")


class OlistOrder(Base):
    """订单表 (Orders)"""
    __tablename__ = "olist_orders"

    order_id = Column(String(50), primary_key=True, index=True, comment="订单唯一ID")
    customer_id = Column(String(50), ForeignKey("olist_customers.customer_id"), nullable=False, comment="对应的系统级客户ID")
    order_status = Column(String(20), index=True, comment="订单状态: delivered/shipped/canceled等")
    order_purchase_timestamp = Column(DateTime, comment="下单时间")
    order_approved_at = Column(DateTime, comment="支付批准时间")
    order_delivered_carrier_date = Column(DateTime, comment="发货时间")
    order_delivered_customer_date = Column(DateTime, comment="真实送达时间")
    order_estimated_delivery_date = Column(DateTime, comment="预估送达时间")

    # 关联
    customer = relationship("OlistCustomer", back_populates="orders")
    items = relationship("OlistOrderItem", back_populates="order")


class OlistOrderItem(Base):
    """订单明细表 (Order Items)"""
    __tablename__ = "olist_order_items"

    # 在原始的 olist 数据中，联合主键通常是由 order_id 和 order_item_id 构成的，这里增加自增主键用以 SQLAlchemy 更好操作
    id = Column(Integer, primary_key=True, autoincrement=True, comment="内部自增ID")
    order_id = Column(String(50), ForeignKey("olist_orders.order_id"), nullable=False, index=True, comment="订单ID")
    order_item_id = Column(Integer, comment="同一个订单下的明细排序ID")
    product_id = Column(String(50), ForeignKey("olist_products.product_id"), nullable=False, comment="商品ID")
    seller_id = Column(String(50), comment="商家ID")
    shipping_limit_date = Column(DateTime, comment="发货期限")
    price = Column(Float, nullable=False, comment="商品单价")
    freight_value = Column(Float, comment="运费")

    # 关联
    order = relationship("OlistOrder", back_populates="items")
    product = relationship("OlistProduct", back_populates="order_items")
