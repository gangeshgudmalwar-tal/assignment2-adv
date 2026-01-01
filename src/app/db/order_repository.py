"""Order repository with transaction support."""

from typing import List, Optional
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from sqlalchemy.orm import selectinload

from src.app.models import Order, OrderItem, OrderStatus
from src.app.db.repository import BaseRepository


class OrderRepository(BaseRepository[Order]):
    """Repository for Order operations."""
    
    def __init__(self, session: AsyncSession):
        """Initialize with Order model."""
        super().__init__(session, Order)
    
    async def create_with_items(
        self,
        customer_id: int,
        restaurant_id: int,
        items: List[dict],  # [{menu_item_id, quantity, unit_price, total_price, special_instructions}, ...]
        delivery_address: str,
        delivery_latitude: float,
        delivery_longitude: float,
        notes: Optional[str] = None,
        total_amount: Decimal = Decimal("0.00"),
        delivery_fee: Decimal = Decimal("0.00"),
        tax: Decimal = Decimal("0.00"),
    ) -> Order:
        """
        Create order with items in a single transaction.
        
        Args:
            customer_id: Customer ID
            restaurant_id: Restaurant ID
            items: List of order items with menu_item_id, quantity, prices
            delivery_address: Delivery address
            delivery_latitude: Delivery latitude
            delivery_longitude: Delivery longitude
            notes: Order notes
            total_amount: Total order amount
            delivery_fee: Delivery fee
            tax: Tax amount
            
        Returns:
            Created Order with items loaded
        """
        # Create Order
        order = Order(
            customer_id=customer_id,
            restaurant_id=restaurant_id,
            status=OrderStatus.PENDING.value,
            total_amount=total_amount,
            delivery_fee=delivery_fee,
            tax=tax,
            delivery_address=delivery_address,
            delivery_latitude=delivery_latitude,
            delivery_longitude=delivery_longitude,
            notes=notes,
            is_paid=False,
        )
        self.db.add(order)
        await self.db.flush()  # Assign ID
        
        # Create OrderItems
        for item in items:
            order_item = OrderItem(
                order_id=order.id,
                menu_item_id=item["menu_item_id"],
                quantity=item["quantity"],
                unit_price=item["unit_price"],
                total_price=item["total_price"],
                special_instructions=item.get("special_instructions"),
            )
            self.db.add(order_item)
        
        await self.db.flush()
        
        # Reload with relationships
        await self.db.refresh(order, ["items"])
        return order
    
    async def get_by_id(self, order_id: int) -> Optional[Order]:
        """
        Get order by ID with items loaded.
        
        Args:
            order_id: Order ID
            
        Returns:
            Order with items or None
        """
        stmt = (
            select(Order)
            .where(Order.id == order_id)
            .options(selectinload(Order.items))
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def update_status(
        self,
        order_id: int,
        new_status: OrderStatus,
    ) -> Optional[Order]:
        """
        Update order status.
        
        Args:
            order_id: Order ID
            new_status: New status
            
        Returns:
            Updated Order or None if not found
        """
        order = await self.get(order_id)
        if order:
            order.status = new_status.value
            await self.db.flush()
        return order
    
    async def list_by_customer(
        self,
        customer_id: int,
        skip: int = 0,
        limit: int = 20,
    ) -> List[Order]:
        """
        List orders by customer, sorted by created_at DESC.
        
        Args:
            customer_id: Customer ID
            skip: Offset
            limit: Limit
            
        Returns:
            List of orders
        """
        stmt = (
            select(Order)
            .where(Order.customer_id == customer_id)
            .order_by(Order.created_at.desc())
            .offset(skip)
            .limit(limit)
            .options(selectinload(Order.items))
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()
    
    async def list_by_restaurant(
        self,
        restaurant_id: int,
        status: Optional[OrderStatus] = None,
        skip: int = 0,
        limit: int = 20,
    ) -> List[Order]:
        """
        List orders by restaurant, optionally filtered by status.
        
        Args:
            restaurant_id: Restaurant ID
            status: Optional status filter
            skip: Offset
            limit: Limit
            
        Returns:
            List of orders
        """
        conditions = [Order.restaurant_id == restaurant_id]
        if status:
            conditions.append(Order.status == status.value)
        
        stmt = (
            select(Order)
            .where(and_(*conditions))
            .order_by(Order.created_at.desc())
            .offset(skip)
            .limit(limit)
            .options(selectinload(Order.items))
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()
