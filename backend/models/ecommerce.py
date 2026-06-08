from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from database import Base

class OldUser(Base):
    """用户表"""
    __tablename__ = "old_users"

    id = Column(Integer, primary_key=True, index=True, comment="用户ID")
    username = Column(String(50), nullable=False, index=True, comment="用户名")
    email = Column(String(100), unique=True, index=True, comment="邮箱")
    created_at = Column(DateTime, server_default=func.now(), comment="注册时间")

    # 关联
    orders = relationship("Order", back_populates="user")


class Product(Base):
    """商品表"""
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True, comment="商品ID")
    name = Column(String(100), nullable=False, index=True, comment="商品名称")
    category = Column(String(50), index=True, comment="商品分类")
    price = Column(Float, nullable=False, comment="单价")
    stock = Column(Integer, default=0, comment="库存数量")
    created_at = Column(DateTime, server_default=func.now(), comment="上架时间")

    # 关联
    order_items = relationship("OrderItem", back_populates="product")


class Order(Base):
    """订单表"""
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True, comment="订单ID")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, comment="用户ID")
    total_amount = Column(Float, nullable=False, comment="订单总金额")
    status = Column(String(20), default="pending", comment="订单状态: pending/paid/shipped/completed/cancelled")
    created_at = Column(DateTime, server_default=func.now(), comment="下单时间")
    paid_at = Column(DateTime, nullable=True, comment="支付时间")

    # 关联
    user = relationship("User", back_populates="orders")
    items = relationship("OrderItem", back_populates="order")


class OrderItem(Base):
    """订单明细表"""
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True, comment="明细ID")
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False, comment="订单ID")
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False, comment="商品ID")
    quantity = Column(Integer, nullable=False, comment="购买数量")
    unit_price = Column(Float, nullable=False, comment="购买时单价")

    # 关联
    order = relationship("Order", back_populates="items")
    product = relationship("Product", back_populates="order_items")
