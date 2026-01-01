"""Order-related Pydantic schemas (DTOs)."""

from typing import Optional, List
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class OrderItemCreate(BaseModel):
    """Schema for creating an order item."""

    menu_item_id: int = Field(..., gt=0, description="Menu item ID")
    quantity: int = Field(..., gt=0, description="Quantity ordered")
    special_instructions: Optional[str] = Field(
        None, max_length=500, description="Special instructions"
    )


class CreateOrderRequest(BaseModel):
    """Schema for creating a new order."""

    customer_id: int = Field(..., gt=0, description="Customer ID")
    restaurant_id: int = Field(..., gt=0, description="Restaurant ID")
    items: List[OrderItemCreate] = Field(
        ..., min_items=1, description="Order items"
    )
    delivery_address: str = Field(
        ..., max_length=500, description="Delivery address"
    )
    delivery_latitude: float = Field(
        ..., description="Delivery location latitude"
    )
    delivery_longitude: float = Field(
        ..., description="Delivery location longitude"
    )
    notes: Optional[str] = Field(None, max_length=500, description="Order notes")


class OrderItemResponse(BaseModel):
    """Schema for order item in response."""

    id: int
    menu_item_id: int
    quantity: int
    unit_price: Decimal
    total_price: Decimal
    special_instructions: Optional[str]

    class Config:
        from_attributes = True


class OrderResponse(BaseModel):
    """Schema for order response."""

    id: int
    customer_id: int
    restaurant_id: int
    driver_id: Optional[int]
    status: str
    total_amount: Decimal
    delivery_fee: Decimal
    tax: Decimal
    delivery_address: str
    estimated_delivery_time: Optional[str]
    is_paid: bool
    created_at: datetime
    updated_at: datetime
    items: List[OrderItemResponse]

    class Config:
        from_attributes = True


class OrderStatusUpdate(BaseModel):
    """Schema for updating order status."""

    new_status: str = Field(
        ...,
        description="New status (PENDING, CONFIRMED, PREPARING, READY, PICKED_UP, DELIVERED, CANCELLED)",
    )
    reason: Optional[str] = Field(None, max_length=500, description="Reason for status change")


class OrderListResponse(BaseModel):
    """Schema for paginated order list."""

    data: List[OrderResponse]
    cursor: Optional[str]
    has_more: bool
