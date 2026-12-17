# models.py — копия из вашего import_csv.py
from sqlalchemy import (
    Column, Integer, String, Numeric, Boolean,
    ForeignKey, UniqueConstraint
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class Category(Base):
    __tablename__ = 'categories'
    id          = Column(Integer, primary_key=True)
    name        = Column(String(50), nullable=False, unique=True)
    description = Column(String(255))


class Customer(Base):
    __tablename__ = 'customers'
    id               = Column(Integer, primary_key=True)
    name             = Column(String(100), nullable=False)
    phone            = Column(String(20), unique=True, nullable=False)


class Product(Base):
    __tablename__ = 'products'
    id          = Column(Integer, primary_key=True)
    name        = Column(String(150), nullable=False)
    category_id = Column(ForeignKey('categories.id'), nullable=False)
    price       = Column(Numeric(14, 2), nullable=False)
    stock_qty   = Column(Integer, default=0)
    is_active   = Column(Boolean, default=True)
    category    = relationship('Category')


class Order(Base):
    __tablename__ = 'orders'
    id               = Column(Integer, primary_key=True)
    customer_id      = Column(ForeignKey('customers.id'), nullable=False)
    shipping_address = Column(String(255), nullable=False)
    total_amount     = Column(Numeric(16, 2), default=0)
    customer = relationship('Customer')
    items    = relationship('OrderItem', back_populates='order',
                            cascade='all, delete-orphan')


class OrderItem(Base):
    __tablename__ = 'order_items'
    id         = Column(Integer, primary_key=True)
    order_id   = Column(ForeignKey('orders.id'), nullable=False, index=True)
    product_id = Column(ForeignKey('products.id'), nullable=False, index=True)
    unit_price = Column(Numeric(14, 2), nullable=False)
    quantity   = Column(Integer, nullable=False)
    order   = relationship('Order', back_populates='items')
    product = relationship('Product')
    __table_args__ = (
        UniqueConstraint('order_id', 'product_id', name='uq_order_product'),
    )