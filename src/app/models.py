"""SQLAlchemy database models for SwiftEats."""

from enum import Enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, Numeric,
    ForeignKey, Text, Index, func, UniqueConstraint, text
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


# ============================================================================
# Enums
# ============================================================================

class UserRole(str, Enum):
    """User role enumeration."""
    CUSTOMER = "CUSTOMER"
    RESTAURANT = "RESTAURANT"
    DRIVER = "DRIVER"


class OrderStatus(str, Enum):
    """Order status enumeration."""
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    PREPARING = "PREPARING"
    READY = "READY"
    PICKED_UP = "PICKED_UP"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class PaymentStatus(str, Enum):
    """Payment status enumeration."""
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"


class OutboxEventType(str, Enum):
    """Outbox event types for saga pattern."""
    ORDER_CREATED = "ORDER_CREATED"
    ORDER_CONFIRMED = "ORDER_CONFIRMED"
    ORDER_CANCELLED = "ORDER_CANCELLED"
    PAYMENT_PROCESSED = "PAYMENT_PROCESSED"
    DRIVER_ASSIGNED = "DRIVER_ASSIGNED"


# ============================================================================
# User & Authentication
# ============================================================================

class User(Base):
    """User model (Customer, Restaurant, Driver)."""
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), nullable=False)  # CUSTOMER, RESTAURANT, DRIVER
    is_active = Column(Boolean, default=True, nullable=False)
    is_available = Column(Boolean, default=True, nullable=False)  # For restaurants/drivers
    
    # Location (for drivers and delivery)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    
    # Audit fields
    created_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        onupdate=func.now(),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )
    
    # Relationships
    orders = relationship("Order", foreign_keys="Order.customer_id", back_populates="customer")
    restaurant = relationship("Restaurant", uselist=False, back_populates="user")
    orders_as_driver = relationship("Order", foreign_keys="Order.driver_id", back_populates="driver")


# ============================================================================
# Restaurant & Menu
# ============================================================================

class Restaurant(Base):
    """Restaurant model."""
    __tablename__ = "restaurants"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, unique=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    is_open = Column(Boolean, default=True, nullable=False)
    
    # Business hours (simplified)
    opens_at = Column(String(5), default="09:00", nullable=False)  # HH:MM format
    closes_at = Column(String(5), default="21:00", nullable=False)
    
    # Audit fields
    created_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        onupdate=func.now(),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )
    
    # Relationships
    user = relationship("User", back_populates="restaurant")
    menus = relationship("MenuItem", back_populates="restaurant", cascade="all, delete-orphan")
    orders = relationship("Order", back_populates="restaurant")
    
    __table_args__ = (
        Index("ix_restaurants_is_open", "is_open"),
    )


class MenuItem(Base):
    """Menu item model."""
    __tablename__ = "menu_items"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    price = Column(Numeric(10, 2), nullable=False)
    is_available = Column(Boolean, default=True, nullable=False)
    
    # Audit fields
    created_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        onupdate=func.now(),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )
    
    # Relationships
    restaurant = relationship("Restaurant", back_populates="menus")
    order_items = relationship("OrderItem", back_populates="menu_item")
    
    __table_args__ = (
        Index("ix_menu_items_restaurant_id", "restaurant_id"),
        Index("ix_menu_items_is_available", "is_available"),
    )


# ============================================================================
# Orders
# ============================================================================

class Order(Base):
    """Order model."""
    __tablename__ = "orders"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    customer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    driver_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    
    status = Column(String(50), default=OrderStatus.PENDING.value, nullable=False)
    total_amount = Column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    delivery_fee = Column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    tax = Column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    
    delivery_address = Column(String(500), nullable=False)
    delivery_latitude = Column(Float, nullable=False)
    delivery_longitude = Column(Float, nullable=False)
    
    notes = Column(Text, nullable=True)
    is_paid = Column(Boolean, default=False, nullable=False)
    estimated_delivery_time = Column(String(100), nullable=True)  # e.g., "30-40 minutes"
    
    # Audit fields
    created_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        onupdate=func.now(),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )
    
    # Relationships
    customer = relationship("User", foreign_keys=[customer_id], back_populates="orders")
    restaurant = relationship("Restaurant", back_populates="orders")
    driver = relationship("User", foreign_keys=[driver_id], back_populates="orders_as_driver")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    payment = relationship("Payment", uselist=False, back_populates="order")
    
    __table_args__ = (
        Index("ix_orders_customer_id_created_at", "customer_id", "created_at"),
        Index("ix_orders_status_created_at", "status", "created_at"),
        Index("ix_orders_restaurant_id", "restaurant_id"),
    )


class OrderItem(Base):
    """Order item model (line item in order)."""
    __tablename__ = "order_items"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    menu_item_id = Column(Integer, ForeignKey("menu_items.id"), nullable=False)
    
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Numeric(10, 2), nullable=False)  # Price at order time
    total_price = Column(Numeric(10, 2), nullable=False)  # quantity * unit_price
    special_instructions = Column(Text, nullable=True)
    
    # Audit fields
    created_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )
    
    # Relationships
    order = relationship("Order", back_populates="items")
    menu_item = relationship("MenuItem", back_populates="order_items")


# ============================================================================
# Payments
# ============================================================================

class Payment(Base):
    """Payment model."""
    __tablename__ = "payments"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False, unique=True)
    
    amount = Column(Numeric(10, 2), nullable=False)
    method = Column(String(50), default="CARD", nullable=False)  # CARD, UPI, WALLET
    status = Column(String(50), default=PaymentStatus.PENDING.value, nullable=False)
    
    # Idempotency key for deduplication
    idempotency_key = Column(String(255), unique=True, nullable=False, index=True)
    
    # Payment gateway response
    transaction_id = Column(String(255), nullable=True)
    error_message = Column(Text, nullable=True)
    
    # Audit fields
    created_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        onupdate=func.now(),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )
    
    # Relationships
    order = relationship("Order", back_populates="payment")
    
    __table_args__ = (
        Index("ix_payments_idempotency_key", "idempotency_key"),
    )


# ============================================================================
# Idempotency Keys (for API deduplication)
# ============================================================================

class IdempotencyKey(Base):
    """Idempotency key model for API deduplication."""
    __tablename__ = "idempotency_keys"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(255), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    request_method = Column(String(10), nullable=False)  # GET, POST, PATCH, etc.
    request_path = Column(String(500), nullable=False)
    
    # Cached response
    response_status = Column(Integer, nullable=False)
    response_body = Column(Text, nullable=False)  # JSON
    response_headers = Column(Text, nullable=True)  # JSON
    
    # Audit fields
    created_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )
    expires_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: func.now() + text("INTERVAL '24 hours'")
    )


# ============================================================================
# Outbox Pattern (for reliable event publishing)
# ============================================================================

class OutboxMessage(Base):
    """Outbox message for saga pattern and event sourcing."""
    __tablename__ = "outbox_messages"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    event_type = Column(String(100), nullable=False)  # ORDER_CREATED, etc.
    aggregate_id = Column(Integer, nullable=False)  # Order ID, etc.
    aggregate_type = Column(String(100), nullable=False)  # Order, Payment, etc.
    
    payload = Column(Text, nullable=False)  # JSON event payload
    
    is_published = Column(Boolean, default=False, nullable=False)
    published_at = Column(DateTime(timezone=True), nullable=True)
    
    # Audit fields
    created_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )
    
    __table_args__ = (
        Index("ix_outbox_is_published_created_at", "is_published", "created_at"),
    )
