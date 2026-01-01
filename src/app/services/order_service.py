"""Order business logic service."""

from typing import List, Optional
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from src.app.models import Order, OrderStatus, OutboxMessage, OutboxEventType
from src.app.observability.logging import logger
from src.app.state.order_state_machine import OrderStateMachine, InvalidTransitionError
import json


class OrderService:
    """Order business logic service."""

    def __init__(self, db_session: AsyncSession):
        """Initialize with database session."""
        self.db = db_session

    async def create_order(
        self,
        customer_id: int,
        restaurant_id: int,
        items: List[dict],  # [{menu_item_id, qty, instructions}, ...]
        delivery_address: str,
        delivery_lat: float,
        delivery_lng: float,
        idempotency_key: str,
        request_id: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Order:
        """
        Create a new order with items.

        Args:
            customer_id: Customer placing order
            restaurant_id: Restaurant
            items: Order items list
            delivery_address: Delivery location address
            delivery_lat: Delivery latitude
            delivery_lng: Delivery longitude
            idempotency_key: Idempotency key for deduplication
            request_id: Request ID for tracing
            notes: Order notes

        Returns:
            Created Order (in PENDING status)

        Raises:
            ValueError: If validation fails
        """
        logger.info(
            "order_creation_started",
            request_id=request_id,
            customer_id=customer_id,
            restaurant_id=restaurant_id,
            item_count=len(items),
        )

        try:
            # TODO: Validate restaurant is open (check users.is_available = true)
            # TODO: Validate items exist and are available (query menu_items)
            # TODO: Calculate total amount from menu item prices

            # Create Order (PENDING status)
            order = Order(
                customer_id=customer_id,
                restaurant_id=restaurant_id,
                status=OrderStatus.PENDING,
                total_amount=Decimal("0.00"),  # Placeholder, calculate from items
                delivery_fee=Decimal("0.00"),  # Placeholder
                tax=Decimal("0.00"),  # Placeholder
                delivery_address=delivery_address,
                delivery_latitude=delivery_lat,
                delivery_longitude=delivery_lng,
                notes=notes,
            )

            # TODO: Create OrderItems from items list

            # Add to session (not yet committed)
            self.db.add(order)

            # Create OutboxMessage (same transaction)
            outbox_msg = OutboxMessage(
                event_type=OutboxEventType.ORDER_CREATED,
                aggregate_id=order.id or 0,  # Will be assigned on flush
                aggregate_type="Order",
                payload=json.dumps(
                    {
                        "order_id": order.id,
                        "customer_id": customer_id,
                        "restaurant_id": restaurant_id,
                        "status": OrderStatus.PENDING.value,
                        "items": items,
                    }
                ),
            )
            self.db.add(outbox_msg)

            # Flush to assign IDs
            await self.db.flush()

            logger.info(
                "order_created",
                request_id=request_id,
                order_id=order.id,
                status=OrderStatus.PENDING.value,
            )

            return order

        except Exception as e:
            logger.error(
                "order_creation_failed",
                error=str(e),
                request_id=request_id,
                customer_id=customer_id,
            )
            raise

    async def update_status(
        self,
        order_id: int,
        new_status: OrderStatus,
        request_id: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> Order:
        """
        Update order status with state machine validation.

        Args:
            order_id: Order ID
            new_status: New status
            request_id: Request ID for tracing
            reason: Reason for status change

        Returns:
            Updated Order

        Raises:
            InvalidTransitionError: If transition not allowed
            ValueError: If order not found
        """
        logger.info(
            "order_status_update_started",
            request_id=request_id,
            order_id=order_id,
            new_status=new_status.value,
        )

        try:
            # TODO: Fetch order from DB
            # order = await self.db.query(Order).filter_by(id=order_id).first()
            # if not order:
            #     raise ValueError(f"Order {order_id} not found")

            # Validate state machine transition
            OrderStateMachine.validate_transition(
                current_status=OrderStatus.PENDING,  # Placeholder
                new_status=new_status,
                request_id=request_id,
                reason=reason,
            )

            # TODO: Update order status
            # order.status = new_status

            # TODO: Create OutboxMessage for status change
            # outbox = OutboxMessage(...)

            # TODO: commit transaction

            logger.info(
                "order_status_updated",
                request_id=request_id,
                order_id=order_id,
                new_status=new_status.value,
            )

            # return order
            return None  # Placeholder

        except InvalidTransitionError:
            raise
        except Exception as e:
            logger.error(
                "order_status_update_failed",
                error=str(e),
                request_id=request_id,
                order_id=order_id,
            )
            raise

    async def get_order(self, order_id: int) -> Optional[Order]:
        """
        Fetch order by ID.

        Args:
            order_id: Order ID

        Returns:
            Order or None if not found
        """
        # TODO: Query and return from DB
        logger.info("order_fetched", order_id=order_id)
        return None  # Placeholder
