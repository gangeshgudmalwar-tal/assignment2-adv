# Testing Guidelines

**Scope**: Unit tests, integration tests, load tests using pytest  
**Applies to**: `tests/**/*.py`  
**Coverage Target**: >80% of business logic  
**Last Updated**: 2025-12-30

---

## Test Structure

### Directory Layout

```
tests/
├── conftest.py              # Shared fixtures
├── unit/
│   ├── test_orders_service.py
│   ├── test_restaurants_service.py
│   └── test_users_auth.py
├── integration/
│   ├── test_orders_flow.py
│   ├── test_tracking_ingest.py
│   └── test_payment_gateway.py
└── load/
    ├── test_order_placement_load.py
    └── test_gps_throughput.py
```

### Naming Convention

- File: `test_<module>_<feature>.py`
- Function: `test_<scenario>_<expected_outcome>()`
- Examples: `test_place_order_idempotent()`, `test_invalid_email_rejected()`

---

## Unit Tests

### Purpose & Scope

- Test **business logic in isolation**
- Mock all external dependencies (DB, Redis, message queue, HTTP)
- Fast execution (<100ms per test)
- No external services running

### Fixtures

```python
# tests/conftest.py

import pytest
from unittest.mock import AsyncMock, MagicMock
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession

@pytest.fixture
async def async_session():
    """In-memory SQLite for unit tests."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async with AsyncSession(engine, expire_on_commit=False) as session:
        yield session

@pytest.fixture
def redis_mock():
    """Mock Redis client."""
    return AsyncMock()

@pytest.fixture
def celery_mock():
    """Mock Celery app."""
    return MagicMock()

@pytest.fixture
def logger_mock():
    """Mock logger."""
    return MagicMock()
```

### Example: Order Service

```python
# tests/unit/test_orders_service.py

import pytest
from src.app.modules.orders.service import OrderService
from src.app.modules.orders.models import Order

@pytest.mark.asyncio
async def test_place_order_creates_pending_order(async_session, redis_mock):
    """Test: place_order() creates order with PENDING status."""
    service = OrderService(async_session, redis_mock)
    
    result = await service.place_order(
        customer_id="cust_1",
        restaurant_id="rest_1",
        items=[{"menu_item_id": "item_1", "quantity": 2}],
        delivery_address="123 Main St"
    )
    
    assert result.status == "PENDING"
    assert result.customer_id == "cust_1"

@pytest.mark.asyncio
async def test_place_order_idempotent(async_session, redis_mock, mocker):
    """Test: same idempotency key returns same order (no duplicate charge)."""
    service = OrderService(async_session, redis_mock)
    idempotency_key = "idempotency_abc"
    
    # First request
    result1 = await service.place_order(
        customer_id="cust_1",
        restaurant_id="rest_1",
        items=[{"menu_item_id": "item_1", "quantity": 1}],
        idempotency_key=idempotency_key
    )
    order_id_1 = result1.id
    
    # Second request (same idempotency key)
    result2 = await service.place_order(
        customer_id="cust_1",
        restaurant_id="rest_1",
        items=[{"menu_item_id": "item_1", "quantity": 1}],
        idempotency_key=idempotency_key
    )
    
    # Should return same order
    assert result2.id == order_id_1
    
    # Verify only one order created
    orders = await async_session.execute(select(Order))
    assert len(orders.scalars().all()) == 1

@pytest.mark.asyncio
async def test_place_order_validates_restaurant_open(async_session, redis_mock, mocker):
    """Test: order rejected if restaurant closed."""
    service = OrderService(async_session, redis_mock)
    
    # Mock restaurant service to return closed
    mocker.patch(
        "src.app.modules.restaurants.get_restaurant",
        return_value={"is_open": False}
    )
    
    with pytest.raises(RestaurantClosedError):
        await service.place_order(
            customer_id="cust_1",
            restaurant_id="rest_1",
            items=[{"menu_item_id": "item_1", "quantity": 1}]
        )
```

### Mocking Best Practices

- Mock **external dependencies** (DB, Redis, HTTP, message queues)
- **Don't mock** business logic being tested
- Use `AsyncMock` for async functions
- Verify mock calls with `assert_called_once()`, `assert_called_with()`

Example:
```python
@pytest.mark.asyncio
async def test_charge_calls_gateway_with_timeout(async_session, mocker):
    """Verify payment gateway called with 5s timeout."""
    gateway_mock = AsyncMock()
    service = PaymentService(async_session, gateway_mock)
    
    await service.charge_order(order_id="order_1", amount=500.0)
    
    # Verify gateway was called with correct timeout
    gateway_mock.charge.assert_called_once()
    call_kwargs = gateway_mock.charge.call_args[1]
    assert call_kwargs["timeout"] == 5.0
```

---

## Integration Tests

### Purpose & Scope

- Test **end-to-end workflows** with real services
- Use Docker Compose for infrastructure (PostgreSQL, Redis, RabbitMQ, Kafka)
- Mark with `@pytest.mark.integration` (not run in every CI, only on merge)
- **Slower**: seconds to minutes per test

### Docker Compose Fixture

```python
# tests/conftest.py

@pytest.fixture(scope="session")
def docker_compose():
    """Start Docker Compose services for integration tests."""
    import subprocess
    import time
    
    # Start services
    subprocess.run(
        ["docker-compose", "-f", "docker-compose.test.yml", "up", "-d"],
        check=True
    )
    
    # Wait for services to be ready
    time.sleep(5)
    
    yield
    
    # Cleanup
    subprocess.run(
        ["docker-compose", "-f", "docker-compose.test.yml", "down"],
        check=True
    )
```

### Example: Order Placement Flow

```python
# tests/integration/test_orders_flow.py

@pytest.mark.integration
async def test_order_placement_end_to_end(docker_compose, async_session):
    """E2E: Customer places order → worker processes → restaurant notified."""
    
    # Place order
    response = await client.post(
        "/api/v1/orders",
        json={
            "customer_id": "cust_1",
            "restaurant_id": "rest_1",
            "items": [{"menu_item_id": "item_1", "quantity": 2}],
            "delivery_address": "123 Main St"
        },
        headers={"Idempotency-Key": "order_123"}
    )
    
    assert response.status_code == 201
    order_id = response.json()["order_id"]
    
    # Wait for worker to process payment & confirm
    await asyncio.sleep(2)
    
    # Verify order confirmed
    order = await async_session.get(Order, order_id)
    assert order.status == "CONFIRMED"
    
    # Verify payment recorded
    payment = await async_session.execute(
        select(Payment).where(Payment.order_id == order_id)
    )
    assert payment.scalar().status == "SUCCESS"

@pytest.mark.integration
async def test_order_placement_payment_failure(docker_compose, mocker):
    """E2E: Payment fails but order persists."""
    
    # Mock payment gateway to fail
    mocker.patch(
        "src.app.modules.payments.mock_gateway.charge",
        side_effect=PaymentGatewayError("Declined")
    )
    
    # Place order
    response = await client.post("/api/v1/orders", json={...})
    order_id = response.json()["order_id"]
    
    # Wait for worker
    await asyncio.sleep(2)
    
    # Order should exist (PENDING status)
    order = await async_session.get(Order, order_id)
    assert order is not None
    assert order.status == "PENDING"
    
    # Payment should show failure
    payment = await async_session.execute(
        select(Payment).where(Payment.order_id == order_id)
    )
    assert payment.scalar().status == "FAILED"
```

---

## Load & Performance Tests

### Throughput Testing

```python
# tests/load/test_order_placement_load.py

import asyncio
import time
from locust import HttpUser, task, between

class OrderPlacementLoadTest(HttpUser):
    """Load test: 500 orders/minute sustained."""
    
    wait_time = between(1, 3)  # Random wait between requests
    
    @task
    def place_order(self):
        """Simulate order placement."""
        self.client.post(
            "/api/v1/orders",
            json={
                "customer_id": "cust_123",
                "restaurant_id": "rest_1",
                "items": [{"menu_item_id": "item_1", "quantity": 1}],
                "delivery_address": "123 Main St",
                "total_amount": 450.00
            },
            headers={"Idempotency-Key": f"order_{uuid4()}"}
        )

# Run with:
# locust -f tests/load/test_order_placement_load.py --host=http://localhost:8000
```

### Latency Testing

```python
# tests/load/test_menu_fetch_latency.py

@pytest.mark.asyncio
async def test_menu_fetch_p99_latency(docker_compose, httpx_client):
    """Verify menu fetch P99 <200ms (cache-aside pattern)."""
    
    restaurant_id = "rest_1"
    timings = []
    
    # Warm cache
    await httpx_client.get(f"/api/v1/restaurants/{restaurant_id}/menu")
    await asyncio.sleep(0.1)
    
    # Measure 100 cached requests
    for _ in range(100):
        start = time.perf_counter()
        response = await httpx_client.get(f"/api/v1/restaurants/{restaurant_id}/menu")
        latency_ms = (time.perf_counter() - start) * 1000
        timings.append(latency_ms)
    
    p99 = sorted(timings)[99]
    assert p99 < 200, f"P99 latency {p99}ms exceeds target 200ms"
```

---

## Coverage & CI Gating

### Code Coverage

```bash
# Run tests with coverage
pytest tests/ --cov=src/ --cov-report=html --cov-report=term

# Coverage gates (in CI)
# - Minimum 80% overall
# - New code must be >90% covered
# - No coverage decrease allowed
```

### CI Integration

```yaml
# .github/workflows/ci.yml
- name: Run tests
  run: pytest tests/unit tests/integration --cov=src/ --cov-fail-under=80
```

---

## Test Markers

### Built-in Markers

```python
@pytest.mark.asyncio        # Async test
@pytest.mark.integration    # Integration test (with external services)
@pytest.mark.slow          # Slow test (>1 second)
@pytest.mark.skip          # Skip this test
@pytest.mark.xfail         # Expected to fail
```

### Run Specific Tests

```bash
pytest tests/unit                              # Only unit tests
pytest -m integration                          # Only integration tests
pytest -m "not slow"                          # Skip slow tests
pytest tests/unit/test_orders_service.py      # Single file
pytest tests/ -k "idempotent"                 # Tests matching keyword
```

---

## Best Practices

### Arrange-Act-Assert (AAA) Pattern

```python
@pytest.mark.asyncio
async def test_order_transitions_to_confirmed(async_session):
    """AAA pattern: Setup → Execute → Verify."""
    
    # Arrange: Create test data
    order = Order(customer_id="cust_1", status="PENDING")
    async_session.add(order)
    await async_session.commit()
    
    # Act: Execute behavior
    order.transition_to("CONFIRMED")
    await async_session.commit()
    
    # Assert: Verify results
    assert order.status == "CONFIRMED"
```

### Parametrized Tests

```python
@pytest.mark.parametrize("status,is_valid", [
    ("PENDING", True),
    ("CONFIRMED", True),
    ("INVALID_STATUS", False)
])
async def test_order_status_validation(status, is_valid, async_session):
    """Test multiple scenarios with single test function."""
    order = Order(status="PENDING")
    
    if is_valid:
        order.transition_to(status)
        assert order.status == status
    else:
        with pytest.raises(InvalidStateTransitionError):
            order.transition_to(status)
```

### Error Testing

```python
async def test_payment_timeout_raises_error(mocker):
    """Verify timeout exception is raised and logged."""
    mocker.patch(
        "payment_gateway.charge",
        side_effect=asyncio.TimeoutError()
    )
    
    with pytest.raises(PaymentFailedError) as exc_info:
        await charge_order(order_id="order_1", amount=500.0)
    
    assert "timeout" in str(exc_info.value).lower()
```

---

## Performance Benchmarking

```python
@pytest.mark.benchmark
def test_get_restaurant_performance(benchmark):
    """Benchmark: get_restaurant() latency."""
    
    def get_restaurant_sync():
        # Convert async to sync for benchmark
        return asyncio.run(get_restaurant("rest_1"))
    
    result = benchmark(get_restaurant_sync)
    assert result.total_calls > 0
```

---

## Debugging Tests

### Logging in Tests

```python
@pytest.mark.asyncio
async def test_order_service(async_session, caplog):
    """Capture logs to debug test."""
    service = OrderService(async_session, redis_mock)
    
    with caplog.at_level("INFO"):
        await service.place_order(...)
    
    # Verify log messages
    assert "order_created" in caplog.text
```

### Breakpoints

```python
import pdb

@pytest.mark.asyncio
async def test_order_service(async_session):
    pdb.set_trace()  # Breakpoint (use with pytest -s)
    ...
```

### Print Debugging

```bash
pytest tests/unit/test_orders_service.py -s  # Show print statements
```

---

**Test Execution**:
```bash
pytest tests/ --tb=short -v              # Verbose with short tracebacks
pytest tests/ -x                         # Stop on first failure
pytest tests/ --lf                       # Run last failed
pytest tests/ --maxfail=3                # Stop after 3 failures
```

