"""Orders API router."""

from typing import Optional
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.db.session import get_db
from src.app.db.order_repository import OrderRepository
from src.app.db.payment_repository import PaymentRepository
from src.app.db.idempotency_repository import IdempotencyRepository
from src.app.services.order_service import OrderService
from src.app.services.payment_service import MockPaymentService
from src.app.schemas.order_schemas import CreateOrderRequest, OrderResponse, OrderStatusUpdate
from src.app.state.order_state_machine import OrderStateMachine, InvalidTransitionError
from src.app.observability.logging import logger

router = APIRouter(prefix="/orders", tags=["orders"])
payment_service = MockPaymentService(success_rate=0.9, latency_ms=1500)


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    request: CreateOrderRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    request_id: Optional[str] = Header(None, alias="X-Request-Id"),
    db: AsyncSession = Depends(get_db),
) -> OrderResponse:
    """
    Create a new order (idempotent).

    Args:
        request: CreateOrderRequest body
        idempotency_key: Idempotency-Key header (required)
        request_id: X-Request-Id header (optional, auto-generated)
        db: Database session

    Returns:
        Created Order

    Raises:
        HTTPException: On validation or processing error
    """
    request_id = request_id or str(uuid.uuid4())

    try:
        logger.info(
            "order_creation_request",
            request_id=request_id,
            customer_id=request.customer_id,
            restaurant_id=request.restaurant_id,
        )

        # Check idempotency
        idempotency_repo = IdempotencyRepository(db)
        cached = await idempotency_repo.get_cached_response(idempotency_key)
        if cached:
            logger.info(
                "order_idempotency_hit",
                request_id=request_id,
                idempotency_key=idempotency_key,
            )
            return cached  # Return cached response

        # Create order
        order_service = OrderService(db)
        items_data = [
            {
                "menu_item_id": item.menu_item_id,
                "quantity": item.quantity,
                "unit_price": 100,  # TODO: Fetch actual price from menu
                "total_price": 100 * item.quantity,
                "special_instructions": item.special_instructions,
            }
            for item in request.items
        ]

        order = await order_service.create_order(
            customer_id=request.customer_id,
            restaurant_id=request.restaurant_id,
            items=items_data,
            delivery_address=request.delivery_address,
            delivery_lat=request.delivery_latitude,
            delivery_lng=request.delivery_longitude,
            idempotency_key=idempotency_key,
            request_id=request_id,
            notes=request.notes,
        )

        # Commit transaction
        await db.commit()

        logger.info(
            "order_created_success",
            request_id=request_id,
            order_id=order.id,
            status=order.status.value,
        )

        response = OrderResponse.from_orm(order)
        return response

    except ValueError as e:
        logger.error(
            "order_creation_validation_error",
            error=str(e),
            request_id=request_id,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        await db.rollback()
        logger.error(
            "order_creation_error",
            error=str(e),
            request_id=request_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create order",
        )


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: int,
    request_id: Optional[str] = Header(None, alias="X-Request-Id"),
    db: AsyncSession = Depends(get_db),
) -> OrderResponse:
    """
    Get order by ID.

    Args:
        order_id: Order ID
        request_id: X-Request-Id header
        db: Database session

    Returns:
        Order details

    Raises:
        HTTPException: If order not found
    """
    request_id = request_id or str(uuid.uuid4())

    try:
        order_repo = OrderRepository(db)
        order = await order_repo.get_by_id_with_items(order_id)

        if not order:
            logger.warning(
                "order_not_found",
                request_id=request_id,
                order_id=order_id,
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Order {order_id} not found",
            )

        logger.info(
            "order_retrieved",
            request_id=request_id,
            order_id=order_id,
        )

        return OrderResponse.from_orm(order)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "order_get_error",
            error=str(e),
            request_id=request_id,
            order_id=order_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve order",
        )


@router.patch("/{order_id}/status", response_model=OrderResponse)
async def update_order_status(
    order_id: int,
    request: OrderStatusUpdate,
    request_id: Optional[str] = Header(None, alias="X-Request-Id"),
    db: AsyncSession = Depends(get_db),
) -> OrderResponse:
    """
    Update order status with state machine validation.

    Args:
        order_id: Order ID
        request: OrderStatusUpdate body
        request_id: X-Request-Id header
        db: Database session

    Returns:
        Updated Order

    Raises:
        HTTPException: On validation or processing error
    """
    request_id = request_id or str(uuid.uuid4())

    try:
        logger.info(
            "order_status_update_request",
            request_id=request_id,
            order_id=order_id,
            new_status=request.new_status,
        )

        order_repo = OrderRepository(db)
        order = await order_repo.get_by_id_with_items(order_id)

        if not order:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Order {order_id} not found",
            )

        # Parse new status
        from src.app.models import OrderStatus

        try:
            new_status = OrderStatus(request.new_status)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status: {request.new_status}",
            )

        # Validate state machine transition
        try:
            OrderStateMachine.validate_transition(
                current_status=order.status,
                new_status=new_status,
                request_id=request_id,
                reason=request.reason,
            )
        except InvalidTransitionError as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(e),
            )

        # Update status
        updated_order = await order_repo.update_status(order_id, new_status)
        await db.commit()

        logger.info(
            "order_status_updated",
            request_id=request_id,
            order_id=order_id,
            new_status=new_status.value,
        )

        return OrderResponse.from_orm(updated_order)

    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        logger.error(
            "order_status_update_error",
            error=str(e),
            request_id=request_id,
            order_id=order_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update order status",
        )
