# Orders Module Guidelines

**Scope**: Order placement, state management, payment processing, durability guarantees  
**Applies to**: `src/app/modules/orders/` directory and related files  
**Dependencies**: restaurants, payments, users, shared modules  
**Last Updated**: 2025-12-30

---

## Purpose & Responsibilities

### Core Responsibilities
- Handle order placement with validation and idempotency
- Manage order state machine transitions
- Process payments through mocked gateway
- Ensure order durability before async processing
- Coordinate with restaurants for availability checks
- Emit events for downstream processing

### Boundaries
- **Owns**: Order, OrderItem, PaymentAttempt entities and business logic
- **Collaborates with**: Restaurants (availability), Payments (processing), Users (authentication)
- **Does not handle**: Driver assignment, GPS tracking, real-time notifications

---

## Database Design

### Schema Structure

```sql
-- Orders table
CREATE TABLE orders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id UUID NOT NULL REFERENCES users(id),
    restaurant_id UUID NOT NULL REFERENCES restaurants(id),
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'CONFIRMED', 'PREPARING', 'READY', 'PICKED_UP', 'DELIVERED', 'CANCELLED')),
    total_amount DECIMAL(10,2) NOT NULL CHECK (total_amount > 0),
    delivery_address TEXT NOT NULL,
    special_instructions TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Order items table
CREATE TABLE order_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id UUID NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    menu_item_id UUID NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price DECIMAL(10,2) NOT NULL CHECK (unit_price > 0),
    special_instructions TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Payments table (idempotency tracking)
CREATE TABLE payments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id UUID NOT NULL REFERENCES orders(id),
    idempotency_key VARCHAR(255) NOT NULL UNIQUE,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'SUCCESS', 'FAILED')),
    amount DECIMAL(10,2) NOT NULL,
    transaction_id VARCHAR(255),
    gateway_response JSONB,
    attempt_count INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
```

### Performance Indexes

```sql
-- Customer order history queries
CREATE INDEX idx_orders_customer_created ON orders(customer_id, created_at DESC);

-- Order status filtering for operations dashboard
CREATE INDEX idx_orders_status_created ON orders(status, created_at DESC);

-- Restaurant order queries
CREATE INDEX idx_orders_restaurant_status ON orders(restaurant_id, status, created_at DESC);

-- Payment idempotency (unique constraint)
CREATE UNIQUE INDEX idx_payments_idempotency_key ON payments(idempotency_key);

-- Order items lookup
CREATE INDEX idx_order_items_order_id ON order_items(order_id);
```

---

## Business Logic Patterns

### Order State Machine

Enforce valid state transitions at application layer:

```python
# src/app/modules/orders/domain/order.py

from enum import Enum
from typing import Optional

class OrderStatus(Enum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    PREPARING = "PREPARING"
    READY = "READY"
    PICKED_UP = "PICKED_UP"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"

# Valid transitions mapping
VALID_TRANSITIONS = {
    OrderStatus.PENDING: [OrderStatus.CONFIRMED, OrderStatus.CANCELLED],
    OrderStatus.CONFIRMED: [OrderStatus.PREPARING, OrderStatus.CANCELLED],
    OrderStatus.PREPARING: [OrderStatus.READY],
    OrderStatus.READY: [OrderStatus.PICKED_UP],
    OrderStatus.PICKED_UP: [OrderStatus.DELIVERED],
    OrderStatus.DELIVERED: [],  # Terminal state
    OrderStatus.CANCELLED: [],  # Terminal state
}

class Order:
    def __init__(self, id: str, status: OrderStatus):
        self.id = id
        self.status = status
    
    def can_transition_to(self, new_status: OrderStatus) -> bool:
        """Check if transition is valid."""
        return new_status in VALID_TRANSITIONS[self.status]
    
    def transition_to(self, new_status: OrderStatus) -> None:
        """Transition to new status with validation."""
        if not self.can_transition_to(new_status):
            raise ValueError(f"Invalid transition: {self.status.value} → {new_status.value}")
        self.status = new_status
```

### Idempotency Implementation

```python
# src/app/modules/orders/services/order_service.py

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional

class OrderService:
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def check_idempotency(self, idempotency_key: str) -> Optional[dict]:
        """Check if request was already processed."""
        result = await self.session.execute(
            select(Payment).where(Payment.idempotency_key == idempotency_key)
        )
        payment = result.scalar_one_or_none()
        
        if payment and payment.status == "SUCCESS":
            # Return cached successful response
            return {
                "order_id": payment.order_id,
                "status": "CONFIRMED",
                "transaction_id": payment.transaction_id
            }
        elif payment and payment.status == "FAILED":
            # Allow retry for failed payments
            return None
        
        return None  # New request
    
    async def create_order(self, order_data: dict) -> str:
        """Create order with durability guarantee."""
        # Validate restaurant availability
        restaurant = await self._validate_restaurant(order_data["restaurant_id"])
        if not restaurant["is_open"]:
            raise ValueError("Restaurant is currently closed")
        
        # Calculate total amount
        total_amount = await self._calculate_total(order_data["items"], restaurant)
        
        # Create order record
        order = Order(
            customer_id=order_data["customer_id"],
            restaurant_id=order_data["restaurant_id"],
            status=OrderStatus.PENDING,
            total_amount=total_amount,
            delivery_address=order_data["delivery_address"],
            special_instructions=order_data.get("special_instructions")
        )
        
        self.session.add(order)
        await self.session.commit()  # Durability checkpoint
        await self.session.refresh(order)
        
        return order.id
    
    async def _validate_restaurant(self, restaurant_id: str) -> dict:
        """Validate restaurant exists and is open."""
        # Implementation calls restaurants module
        pass
    
    async def _calculate_total(self, items: list, restaurant: dict) -> float:
        """Calculate order total from menu items."""
        # Implementation validates menu items and calculates total
        pass
```

### Durability Pattern

Always follow: Write to DB → Commit → Enqueue async work

```python
# src/app/modules/orders/api/routes.py

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter()

@router.post("/orders")
async def place_order(
    payload: OrderCreateRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    session: AsyncSession = Depends(get_db_session)
):
    """Place new order with idempotency guarantee."""
    
    service = OrderService(session)
    
    # Check idempotency
    cached_result = await service.check_idempotency(idempotency_key)
    if cached_result:
        return cached_result
    
    # Create order (durability checkpoint)
    order_id = await service.create_order(payload.dict())
    
    # Enqueue async processing (only after commit)
    from ..tasks import process_payment_and_confirm
    process_payment_and_confirm.delay(
        order_id=order_id,
        idempotency_key=idempotency_key
    )
    
    return {"order_id": order_id, "status": "PENDING"}
```

---

## Asynchronous Processing

### Celery Task Configuration

```python
# src/app/modules/orders/tasks.py

from celery import Celery
from sqlalchemy.orm import sessionmaker
from typing import Optional
import logging

logger = logging.getLogger(__name__)

celery_app = Celery("orders")
celery_app.conf.update(
    task_acks_late=True,  # Ack after completion
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,  # One task per worker
    task_time_limit=600,  # 10 minutes hard limit
    task_soft_time_limit=540,  # 9 minutes soft limit
)

@celery_app.task(bind=True, max_retries=3, default_retry_delay=4)
def process_payment_and_confirm(self, order_id: str, idempotency_key: str):
    """
    Process payment and confirm order.
    
    Retry policy: 3 attempts with exponential backoff (4s, 16s, 64s)
    Idempotency: Safe to retry multiple times
    """
    logger.info("Processing payment", extra={
        "task_id": self.request.id,
        "order_id": order_id,
        "idempotency_key": idempotency_key,
        "retry_count": self.request.retries
    })
    
    session = get_db_session()
    
    try:
        # Check idempotency guard
        payment = session.query(Payment).filter_by(idempotency_key=idempotency_key).first()
        if payment and payment.status == "SUCCESS":
            logger.info("Payment already processed", extra={"order_id": order_id})
            return
        
        # Get order
        order = session.query(Order).get(order_id)
        if not order:
            logger.error("Order not found", extra={"order_id": order_id})
            return
        
        # Process payment
        result = process_payment(
            amount=order.total_amount,
            idempotency_key=idempotency_key
        )
        
        # Record successful payment
        payment = Payment(
            order_id=order_id,
            idempotency_key=idempotency_key,
            status="SUCCESS",
            amount=order.total_amount,
            transaction_id=result["transaction_id"],
            attempt_count=self.request.retries + 1
        )
        session.add(payment)
        
        # Update order status
        order.status = OrderStatus.CONFIRMED
        order.updated_at = datetime.utcnow()
        
        session.commit()
        
        # Enqueue downstream tasks
        notify_restaurant.delay(order_id)
        
        logger.info("Payment processed successfully", extra={
            "order_id": order_id,
            "transaction_id": result["transaction_id"]
        })
        
    except PaymentError as e:
        logger.warning("Payment failed", extra={
            "order_id": order_id,
            "error": str(e),
            "retry_count": self.request.retries
        })
        
        # Record failed attempt
        payment = Payment(
            order_id=order_id,
            idempotency_key=idempotency_key,
            status="FAILED",
            amount=order.total_amount,
            attempt_count=self.request.retries + 1,
            gateway_response={"error": str(e)}
        )
        session.add(payment)
        session.commit()
        
        # Retry with exponential backoff
        raise self.retry(exc=e, countdown=2 ** self.request.retries)
    
    except Exception as e:
        logger.error("Unexpected error in payment processing", extra={
            "order_id": order_id,
            "error": str(e),
            "retry_count": self.request.retries
        })
        raise

@celery_app.task(bind=True, max_retries=2)
def notify_restaurant(self, order_id: str):
    """Notify restaurant of new order (best-effort delivery)."""
    logger.info("Notifying restaurant", extra={
        "task_id": self.request.id,
        "order_id": order_id
    })
    
    try:
        # Implementation calls notification service
        send_restaurant_notification(order_id)
        logger.info("Restaurant notified successfully", extra={"order_id": order_id})
        
    except Exception as e:
        logger.error("Restaurant notification failed", extra={
            "order_id": order_id,
            "error": str(e),
            "retry_count": self.request.retries
        })
        
        if self.request.retries < self.max_retries:
            raise self.retry(exc=e, countdown=10)
```

---

## Error Handling

### Custom Exceptions

```python
# src/app/modules/orders/exceptions.py

class OrderError(Exception):
    """Base exception for order-related errors."""
    pass

class InvalidOrderStateError(OrderError):
    """Raised when attempting invalid state transition."""
    pass

class RestaurantClosedError(OrderError):
    """Raised when restaurant is not accepting orders."""
    pass

class PaymentError(OrderError):
    """Raised when payment processing fails."""
    pass

class IdempotencyViolationError(OrderError):
    """Raised when idempotency check fails."""
    pass
```

### Error Response Format

```python
# src/app/modules/orders/api/handlers.py

from fastapi import HTTPException
from .exceptions import OrderError, RestaurantClosedError

def handle_order_error(error: Exception) -> None:
    """Convert domain exceptions to HTTP responses."""
    if isinstance(error, RestaurantClosedError):
        raise HTTPException(
            status_code=400,
            detail={
                "error": {
                    "code": "RESTAURANT_CLOSED",
                    "message": "Restaurant is currently closed",
                    "details": {"restaurant_id": str(error.restaurant_id)}
                }
            }
        )
    elif isinstance(error, InvalidOrderStateError):
        raise HTTPException(
            status_code=400,
            detail={
                "error": {
                    "code": "INVALID_ORDER_STATUS",
                    "message": "Invalid order status transition",
                    "details": {
                        "current_status": error.current_status,
                        "requested_status": error.requested_status
                    }
                }
            }
        )
    else:
        raise HTTPException(status_code=500, detail="Internal server error")
```

---

## Testing Requirements

### Unit Tests

```python
# tests/unit/test_orders_service.py

import pytest
from unittest.mock import AsyncMock, MagicMock
from modules.orders.services import OrderService
from modules.orders.domain import OrderStatus

@pytest.mark.asyncio
async def test_create_order_validates_restaurant():
    """Test order creation validates restaurant availability."""
    mock_session = AsyncMock()
    service = OrderService(mock_session)
    
    # Mock restaurant service
    service._validate_restaurant = AsyncMock(return_value={"is_open": False})
    
    with pytest.raises(ValueError, match="Restaurant is currently closed"):
        await service.create_order({
            "customer_id": "cust_1",
            "restaurant_id": "rest_1",
            "items": [],
            "delivery_address": "123 Main St"
        })

@pytest.mark.asyncio
async def test_idempotency_check_returns_cached_success():
    """Test idempotency returns cached successful response."""
    mock_session = AsyncMock()
    mock_payment = MagicMock()
    mock_payment.status = "SUCCESS"
    mock_payment.order_id = "order_123"
    mock_payment.transaction_id = "txn_456"
    
    mock_session.execute.return_value.scalar_one_or_none.return_value = mock_payment
    
    service = OrderService(mock_session)
    result = await service.check_idempotency("idempotency_123")
    
    assert result == {
        "order_id": "order_123",
        "status": "CONFIRMED",
        "transaction_id": "txn_456"
    }

def test_order_state_machine_valid_transitions():
    """Test order state machine allows valid transitions."""
    order = Order(id="order_1", status=OrderStatus.PENDING)
    
    assert order.can_transition_to(OrderStatus.CONFIRMED)
    assert not order.can_transition_to(OrderStatus.DELIVERED)
    
    order.transition_to(OrderStatus.CONFIRMED)
    assert order.status == OrderStatus.CONFIRMED

def test_order_state_machine_invalid_transitions():
    """Test order state machine rejects invalid transitions."""
    order = Order(id="order_1", status=OrderStatus.READY)
    
    assert not order.can_transition_to(OrderStatus.PENDING)
    
    with pytest.raises(ValueError, match="Invalid transition"):
        order.transition_to(OrderStatus.PENDING)
```

### Integration Tests

```python
# tests/integration/test_orders_flow.py

import pytest
import asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

@pytest.mark.integration
async def test_order_placement_end_to_end(
    client: AsyncClient,
    async_session: AsyncSession
):
    """Test complete order placement flow."""
    
    # Place order
    response = await client.post(
        "/api/v1/orders",
        json={
            "customer_id": "cust_1",
            "restaurant_id": "rest_1",
            "items": [
                {"menu_item_id": "item_1", "quantity": 2}
            ],
            "delivery_address": "123 Main St, Mumbai"
        },
        headers={"Idempotency-Key": "order_123"}
    )
    
    assert response.status_code == 201
    order_data = response.json()
    assert "order_id" in order_data
    assert order_data["status"] == "PENDING"
    
    # Wait for async processing
    await asyncio.sleep(3)
    
    # Verify order confirmed
    order = await async_session.get(Order, order_data["order_id"])
    assert order.status == OrderStatus.CONFIRMED
    
    # Verify payment recorded
    payment = (await async_session.execute(
        select(Payment).where(Payment.order_id == order_data["order_id"])
    )).scalar_one()
    
    assert payment.status == "SUCCESS"
    assert payment.idempotency_key == "order_123"

@pytest.mark.integration
async def test_order_idempotency(client: AsyncClient):
    """Test order placement idempotency."""
    
    order_payload = {
        "customer_id": "cust_1",
        "restaurant_id": "rest_1",
        "items": [{"menu_item_id": "item_1", "quantity": 1}],
        "delivery_address": "123 Main St"
    }
    
    headers = {"Idempotency-Key": "idempotency_456"}
    
    # First request
    response1 = await client.post("/api/v1/orders", json=order_payload, headers=headers)
    assert response1.status_code == 201
    order_id_1 = response1.json()["order_id"]
    
    # Duplicate request
    response2 = await client.post("/api/v1/orders", json=order_payload, headers=headers)
    assert response2.status_code == 200  # Idempotent success
    order_id_2 = response2.json()["order_id"]
    
    # Should return same order
    assert order_id_1 == order_id_2
```

---

## Code Review Checklist

- [ ] **State Machine**: Are all state transitions validated at application layer?
- [ ] **Durability**: Is order committed to database before enqueuing async tasks?
- [ ] **Idempotency**: Does service check payment idempotency key before processing?
- [ ] **Error Handling**: Are domain exceptions properly converted to HTTP responses?
- [ ] **Async Processing**: Do Celery tasks have proper retry policies and timeouts?
- [ ] **Logging**: Are all operations logged with relevant context (order_id, task_id)?
- [ ] **Testing**: Are unit tests >80% coverage? Are critical flows integration tested?
- [ ] **Database**: Are all queries using appropriate indexes?
- [ ] **Performance**: Do operations meet <3s end-to-end target?

---

## Performance Targets

- Order placement API: <3s end-to-end (P99)
- Payment processing: <2s (mocked gateway)
- Order status queries: <200ms (indexed)
- Restaurant notification: <5s (async, best-effort)

---

## Monitoring & Observability

### Key Metrics

```python
# src/app/modules/orders/metrics.py

from prometheus_client import Counter, Histogram, Gauge

# Business metrics
orders_created = Counter("orders_created_total", "Total orders created")
orders_confirmed = Counter("orders_confirmed_total", "Total orders confirmed")
orders_cancelled = Counter("orders_cancelled_total", "Total orders cancelled")

# Performance metrics
order_creation_duration = Histogram(
    "order_creation_duration_seconds",
    "Time to create order",
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0]
)

payment_processing_duration = Histogram(
    "payment_processing_duration_seconds", 
    "Time to process payment",
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0]
)

# Error metrics
order_creation_errors = Counter(
    "order_creation_errors_total",
    "Order creation errors",
    ["error_type"]
)

payment_processing_errors = Counter(
    "payment_processing_errors_total",
    "Payment processing errors",
    ["error_type"]
)
```

### Structured Logging

```json
{
  "timestamp": "2025-12-30T10:15:30Z",
  "level": "info",
  "module": "orders",
  "event": "order_placed",
  "request_id": "req_xyz789",
  "order_id": "order_456",
  "customer_id": "cust_123",
  "restaurant_id": "rest_789",
  "total_amount": 450.50,
  "duration_ms": 245
}
```

---

## File Structure

```
src/app/modules/orders/
├── __init__.py
├── api/
│   ├── __init__.py
│   ├── routes.py          # FastAPI routes
│   ├── schemas.py         # Pydantic schemas
│   └── handlers.py        # Error handlers
├── domain/
│   ├── __init__.py
│   ├── order.py           # Order entity and state machine
│   └── payment.py         # Payment entity
├── services/
│   ├── __init__.py
│   └── order_service.py   # Business logic service
├── tasks.py               # Celery tasks
├── exceptions.py          # Custom exceptions
├── metrics.py             # Prometheus metrics
└── migrations/
    └── versions/          # Alembic migrations
```

---

**Dependencies**: restaurants, payments, users, shared  
**Performance Target**: <3s end-to-end order placement  
**Testing Coverage**: >80% unit tests, integration tests for critical flows