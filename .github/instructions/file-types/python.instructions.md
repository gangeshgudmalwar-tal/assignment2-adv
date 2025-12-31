# Python Code Guidelines

**Scope**: Python 3.12+ modules, API handlers, services, database models  
**Applies to**: `src/**/*.py`, `tests/**/*.py`  
**Last Updated**: 2025-12-30

---

## Code Style & Standards

### Type Hints

- **Mandatory**: All function signatures must include type hints
- **Return types**: Explicitly annotate return types, including `None` for functions with no return
- **Container types**: Use `list[T]`, `dict[K, V]`, `set[T]` (Python 3.9+ syntax) not `List[T]`
- **Optional**: Use `Optional[T]` only if `None` is expected; otherwise avoid

Example:
```python
async def place_order(
    customer_id: str,
    restaurant_id: str,
    items: list[OrderItem],
    session: AsyncSession
) -> Order:
    """Type hints on all parameters and return type."""
    pass
```

### Import Organization

- Use `isort` with Black-compatible profile
- Group: stdlib → third-party → local (separated by blank lines)
- Never use wildcard imports (`from module import *`)

Example:
```python
import asyncio
import json
from datetime import datetime

from sqlalchemy import select
from fastapi import FastAPI, Depends
from pydantic import BaseModel

from src.app.shared.db import get_session
from src.app.modules.orders.service import OrderService
```

### Async/Await

- **Default**: All I/O operations must be async (`async def`)
- **Never block**: Don't use `time.sleep()` in async code; use `asyncio.sleep()`
- **Concurrency**: Use `asyncio.gather()` for parallel async operations
- **Context managers**: Use `async with` for resource management

Example:
```python
async def fetch_restaurants(redis: Redis, session: AsyncSession) -> list[Restaurant]:
    """Async function for concurrent I/O."""
    # Fetch from cache and DB in parallel
    cache_task = redis.get("restaurants:all")
    db_task = session.execute(select(Restaurant))
    
    cache_result, db_result = await asyncio.gather(cache_task, db_task)
    return db_result.scalars().all()
```

### Pydantic v2 Models

- Use `BaseModel` for request/response schemas
- Validate input fields with `Field()` constraints
- Use validators for complex business logic
- Set `model_config` for serialization options

Example:
```python
from pydantic import BaseModel, Field, EmailStr

class OrderCreate(BaseModel):
    customer_id: str = Field(..., min_length=1)
    restaurant_id: str = Field(...)
    items: list[OrderItem] = Field(..., min_items=1)
    total_amount: float = Field(..., gt=0)
    
    model_config = ConfigDict(
        json_schema_extra={"example": {...}}
    )
```

### Error Handling

- **Specific exceptions**: Catch specific exceptions, not `Exception` or `BaseException`
- **Logging**: Log at exception level with context (user_id, resource_id, etc.)
- **Re-raising**: Re-raise or convert to domain-specific exceptions

Example:
```python
try:
    result = await payment_gateway.charge(amount=order.total_amount)
except PaymentGatewayTimeoutError as e:
    logger.warning("payment_gateway_timeout", order_id=order.id, error=str(e))
    raise PaymentFailedError("Payment gateway timeout") from e
except PaymentGatewayError as e:
    logger.error("payment_gateway_error", order_id=order.id, error=str(e))
    raise PaymentFailedError("Payment processing failed") from e
```

### Timeouts

- **External calls**: Every external call (HTTP, DB, cache, message queue) must have explicit timeout
- **Default**: 5 seconds (override for specific services)
- **Pattern**: Use context managers or timeout parameters

Example:
```python
async def call_external_api(url: str, timeout: float = 5.0):
    try:
        async with asyncio.timeout(timeout):
            async with httpx.AsyncClient() as client:
                response = await client.get(url)
    except asyncio.TimeoutError:
        logger.error("external_api_timeout", url=url)
        raise
```

---

## Naming Conventions

| Construct | Style | Example |
|-----------|-------|---------|
| Variables | `snake_case` | `order_id`, `customer_name` |
| Functions | `snake_case` | `place_order()`, `validate_input()` |
| Classes | `PascalCase` | `OrderService`, `RestaurantRepository` |
| Constants | `UPPER_SNAKE_CASE` | `MAX_RETRIES`, `DEFAULT_TIMEOUT` |
| Private | Prefix `_` | `_internal_helper()`, `_cache_key` |
| Boolean | Prefix `is_` or `has_` | `is_available`, `has_error` |

---

## SQLAlchemy 2.0 Patterns

### Session Management

```python
# Use dependency injection for sessions
async def get_session() -> AsyncSession:
    async with AsyncSession(engine) as session:
        yield session

@router.get("/orders/{id}")
async def get_order(id: int, session: AsyncSession = Depends(get_session)):
    """Session injected by FastAPI dependency."""
    result = await session.execute(select(Order).where(Order.id == id))
    return result.scalar_one_or_none()
```

### Query Patterns

- Always use `select()` builder (not `query()` API)
- Use `where()` for filtering
- Eager load relations to avoid N+1 queries

Example:
```python
# CORRECT: select() builder with eager loading
query = (
    select(Order)
    .where(Order.customer_id == customer_id)
    .options(selectinload(Order.items))  # Avoid N+1
)
orders = await session.execute(query)

# WRONG: deprecated query() API
orders = await session.query(Order).filter(Order.customer_id == customer_id).all()
```

### Transactions

- Explicit commit for durability-critical operations
- Use context managers for atomicity

Example:
```python
async def place_order(order_data: OrderCreate, session: AsyncSession):
    """Atomic transaction: create order, then enqueue job."""
    try:
        # Create order (PENDING)
        order = Order(**order_data.dict())
        session.add(order)
        await session.commit()  # Durable checkpoint
        
        # Enqueue async job
        process_order.delay(order_id=order.id)
        
        return order
    except Exception as e:
        await session.rollback()
        logger.error("order_creation_failed", error=str(e))
        raise
```

---

## Logging Standards

### JSON Structured Logging

- Use `structlog` for JSON-formatted logs
- Always include `request_id` for traceability
- Log at entry/exit of significant functions

Example:
```python
import structlog

logger = structlog.get_logger()

async def place_order(order_data: OrderCreate, request_id: str):
    logger.info("order_placement_start", request_id=request_id, customer_id=order_data.customer_id)
    
    try:
        order = Order(**order_data.dict())
        await session.commit()
        
        logger.info(
            "order_placement_success",
            request_id=request_id,
            order_id=order.id,
            duration_ms=elapsed_ms
        )
        return order
    except Exception as e:
        logger.error(
            "order_placement_failed",
            request_id=request_id,
            error=str(e),
            error_type=type(e).__name__
        )
        raise
```

---

## Code Organization

### Module Structure

```
src/app/modules/orders/
├── __init__.py
├── models.py          # SQLAlchemy models
├── schemas.py         # Pydantic request/response schemas
├── service.py         # Business logic
├── repository.py      # Data access layer (optional, if complex)
└── router.py          # FastAPI route handlers
```

### Separation of Concerns

- **models.py**: Database entity definitions (SQLAlchemy)
- **schemas.py**: API request/response validation (Pydantic)
- **service.py**: Business logic (transactions, validation, state changes)
- **router.py**: HTTP endpoint handlers (receive request, call service, return response)

Example service:
```python
# src/app/modules/orders/service.py

class OrderService:
    def __init__(self, session: AsyncSession, redis: Redis):
        self.session = session
        self.redis = redis
    
    async def place_order(self, customer_id: str, items: list[OrderItem]) -> Order:
        """Business logic: validate, create, enqueue."""
        # Validation
        restaurant = await self._validate_restaurant(items[0].restaurant_id)
        
        # Create
        order = Order(customer_id=customer_id, restaurant_id=restaurant.id)
        self.session.add(order)
        await self.session.commit()
        
        # Enqueue
        notify_restaurant.delay(order_id=order.id)
        
        return order
```

Example router:
```python
# src/app/api/v1/orders.py

@router.post("/orders")
async def place_order(
    payload: OrderCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis)
) -> OrderResponse:
    """HTTP endpoint: parse request, call service, return response."""
    service = OrderService(session, redis)
    order = await service.place_order(
        customer_id=current_user.id,
        items=payload.items
    )
    return OrderResponse.model_validate(order)
```

---

## Performance Considerations

### Connection Management

- Configure connection pool (min=10, max=50)
- Set timeouts: connection timeout, socket timeout, pool timeout
- Reuse connections (connection pooling enabled by default)

### Query Optimization

- Use `EXPLAIN ANALYZE` for queries >50ms
- Index foreign keys and frequently filtered columns
- Eager load related objects to avoid N+1

### Caching

- Cache-aside pattern: check cache before DB query
- Set appropriate TTLs (1 hour for menus, 5 minutes for status)
- Invalidate on write (increment version or delete key)

---

## Security Practices

### Input Validation

- All user inputs validated via Pydantic
- Prevent SQL injection: use parameterized queries only
- Prevent XSS: sanitize HTML fields

### Secrets Management

- All secrets from environment variables
- Never commit credentials to git
- Use `.env` file locally (add to `.gitignore`)

Example:
```python
import os

JWT_SECRET = os.environ.get("JWT_SECRET")
if not JWT_SECRET:
    raise ValueError("JWT_SECRET environment variable not set")

DATABASE_URL = os.environ.get("DATABASE_URL")
```

### Password Hashing

- Use bcrypt with cost factor 12 (minimum)
- Never compare passwords in plain text

Example:
```python
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

hashed = pwd_context.hash(password, rounds=12)
is_valid = pwd_context.verify(plain_password, hashed)
```

---

## Common Patterns

### Context Variables for Request ID

```python
import contextvars

request_id: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="unknown")

# In middleware
request_id.set(new_request_id)

# In logging
logger.info("event", request_id=request_id.get())
```

### Dependency Injection

```python
# FastAPI dependencies for common resources
async def get_session() -> AsyncSession:
    async with AsyncSession(engine) as session:
        yield session

async def get_redis() -> Redis:
    redis = aioredis.from_url(REDIS_URL)
    yield redis
    await redis.close()

@router.get("/items")
async def list_items(
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis)
):
    """Dependencies injected by FastAPI."""
    pass
```

---

## Testing Conventions

See [tests.instructions.md](./tests.instructions.md) for detailed test guidelines.

---

**Code Quality Tools**:
- Formatter: `black` (100 char line length)
- Linter: `ruff` (strict settings)
- Type checker: `pyright` (strict mode)
- Import sort: `isort` (Black-compatible)

**Run before commit**:
```bash
black src/ tests/
isort src/ tests/
ruff check src/ tests/
pyright src/ tests/
pytest tests/ --cov=src/
```

