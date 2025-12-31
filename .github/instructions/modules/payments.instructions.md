# Payments Module Guidelines

**Scope**: Mocked payment gateway, idempotency, retry logic  
**Applies to**: `src/app/modules/payments/` directory and related files  
**Dependencies**: shared (database, logging), orders (order association)  
**Last Updated**: 2025-12-30

---

## Purpose & Responsibilities

### Core Responsibilities
- Simulate payment gateway operations for order processing
- Enforce idempotency to prevent duplicate charges
- Record payment attempts and outcomes
- Implement circuit breaker for gateway resilience
- Provide observable payment processing with structured logging

### Boundaries
- **Owns**: Payment records, PaymentAttempt entities, idempotency enforcement
- **Collaborates with**: Orders (status updates), Shared (database transactions)
- **Does not handle**: Order placement, refunds, multi-currency support

---

## Mock Payment Gateway

### Gateway Simulation

```python
# src/app/modules/payments/mock_gateway.py

import random
import asyncio
from typing import Dict, Any
from datetime import datetime
from uuid import uuid4

class MockPaymentGateway:
    """
    Simulates payment provider behavior.
    
    Configuration:
    - Success rate: 90%
    - Latency: 500-2000ms
    - Timeout handling: 5s default
    """
    
    SUCCESS_RATE = 0.90
    LATENCY_RANGE = (0.5, 2.0)  # seconds
    
    async def charge(
        self,
        amount: float,
        idempotency_key: str,
        timeout: float = 5.0
    ) -> Dict[str, Any]:
        """
        Simulate payment charge operation.
        
        Args:
            amount: Payment amount in rupees
            idempotency_key: Unique key for idempotency
            timeout: Hard timeout in seconds
        
        Returns:
            dict: Transaction result with status and ID
        
        Raises:
            PaymentGatewayTimeoutError: On timeout
            PaymentGatewayError: On simulated failure
        """
        
        # Simulate gateway latency
        latency = random.uniform(*self.LATENCY_RANGE)
        
        try:
            await asyncio.wait_for(
                asyncio.sleep(latency),
                timeout=timeout
            )
        except asyncio.TimeoutError:
            raise PaymentGatewayTimeoutError(f"Gateway timeout after {timeout}s")
        
        # Simulate random failure
        if random.random() > self.SUCCESS_RATE:
            raise PaymentGatewayError("Simulated payment decline")
        
        # Success response
        return {
            "transaction_id": f"txn_{uuid4().hex[:12]}",
            "status": "SUCCESS",
            "amount": amount,
            "timestamp": datetime.utcnow().isoformat()
        }
```

### Custom Exceptions

```python
# src/app/modules/payments/exceptions.py

class PaymentError(Exception):
    """Base exception for payment-related errors."""
    pass

class PaymentGatewayError(PaymentError):
    """Raised when payment gateway declines or fails."""
    pass

class PaymentGatewayTimeoutError(PaymentGatewayError):
    """Raised when payment gateway times out."""
    pass

class PaymentServiceUnavailableError(PaymentError):
    """Raised when payment service is unavailable (circuit breaker)."""
    pass
```

---

## Idempotency Implementation

### Idempotency Key Pattern

```python
# src/app/modules/payments/service.py

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import logging

from .models import Payment
from .mock_gateway import MockPaymentGateway
from .exceptions import PaymentGatewayError

logger = logging.getLogger(__name__)

class PaymentService:
    """Service for processing payments with idempotency."""
    
    def __init__(self, gateway: MockPaymentGateway):
        self.gateway = gateway
    
    async def charge_order(
        self,
        order_id: str,
        amount: float,
        idempotency_key: str,
        session: AsyncSession
    ) -> Dict[str, Any]:
        """
        Charge customer for order with idempotency protection.
        
        Idempotency ensures multiple calls with same key never result in
        multiple charges. Returns cached result for duplicate keys.
        
        Args:
            order_id: Order identifier
            amount: Payment amount
            idempotency_key: Unique key for idempotency
            session: Database session
        
        Returns:
            dict: Payment result with status and transaction ID
        """
        
        # Check for existing payment with same idempotency key
        existing_payment = await session.execute(
            select(Payment).where(
                Payment.idempotency_key == idempotency_key,
                Payment.order_id == order_id
            )
        )
        existing_payment = existing_payment.scalar()
        
        if existing_payment:
            logger.info(
                "payment_idempotency_hit",
                idempotency_key=idempotency_key,
                order_id=order_id,
                previous_status=existing_payment.status,
                attempt_count=existing_payment.attempt_count
            )
            
            # Return cached result
            return {
                "status": existing_payment.status,
                "transaction_id": existing_payment.transaction_id,
                "attempt_count": existing_payment.attempt_count
            }
        
        # New payment attempt
        logger.info(
            "payment_attempt_start",
            order_id=order_id,
            idempotency_key=idempotency_key,
            amount=amount
        )
        
        try:
            # Call gateway with circuit breaker protection
            result = await self._charge_with_circuit_breaker(
                amount=amount,
                idempotency_key=idempotency_key
            )
            
            # Record successful payment
            payment = Payment(
                order_id=order_id,
                idempotency_key=idempotency_key,
                status="SUCCESS",
                amount=amount,
                transaction_id=result["transaction_id"],
                attempt_count=1
            )
            session.add(payment)
            await session.commit()
            
            logger.info(
                "payment_success",
                order_id=order_id,
                transaction_id=result["transaction_id"],
                amount=amount
            )
            
            return {
                "status": "SUCCESS",
                "transaction_id": result["transaction_id"],
                "attempt_count": 1
            }
            
        except PaymentGatewayError as e:
            # Record failed attempt
            payment = Payment(
                order_id=order_id,
                idempotency_key=idempotency_key,
                status="FAILED",
                amount=amount,
                transaction_id=None,
                attempt_count=1,
                error_reason=str(e)
            )
            session.add(payment)
            await session.commit()
            
            logger.warning(
                "payment_failed",
                order_id=order_id,
                error=str(e),
                amount=amount
            )
            
            raise
    
    async def _charge_with_circuit_breaker(
        self,
        amount: float,
        idempotency_key: str
    ) -> Dict[str, Any]:
        """Execute gateway charge with circuit breaker protection."""
        # Circuit breaker implementation would go here
        # For now, direct call
        return await self.gateway.charge(
            amount=amount,
            idempotency_key=idempotency_key,
            timeout=5.0
        )
```

---

## Database Schema

### Payment Model

```python
# src/app/modules/payments/models.py

from sqlalchemy import Column, Integer, String, Float, DateTime, Text, BigInteger
from sqlalchemy.sql import func

from ..shared.database import Base

class Payment(Base):
    """Payment attempt record."""
    
    __tablename__ = "payments"
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    order_id = Column(BigInteger, nullable=False, index=True)
    idempotency_key = Column(String(255), nullable=False, unique=True, index=True)
    status = Column(String(20), nullable=False)  # SUCCESS, FAILED
    amount = Column(Float, nullable=False)
    transaction_id = Column(String(255), unique=True)
    attempt_count = Column(Integer, default=1)
    error_reason = Column(Text)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # Constraints
    __table_args__ = (
        # One payment per order + idempotency key
        {"schema": "payments"}
    )
```

### Migration Script

```sql
-- migrations/001_create_payments_table.sql

CREATE TABLE payments (
    id BIGSERIAL PRIMARY KEY,
    order_id BIGINT NOT NULL,
    idempotency_key VARCHAR(255) NOT NULL,
    status VARCHAR(20) NOT NULL CHECK (status IN ('SUCCESS', 'FAILED')),
    amount DECIMAL(10, 2) NOT NULL,
    transaction_id VARCHAR(255) UNIQUE,
    attempt_count INT DEFAULT 1,
    error_reason TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Unique constraint for idempotency
CREATE UNIQUE INDEX idx_payments_idempotency_key ON payments(idempotency_key);

-- Composite index for order + idempotency lookups
CREATE UNIQUE INDEX idx_payments_order_idempotency ON payments(order_id, idempotency_key);

-- Status queries for monitoring
CREATE INDEX idx_payments_status_created ON payments(status, created_at DESC);

-- Foreign key constraint (assuming orders table exists)
ALTER TABLE payments ADD CONSTRAINT fk_payments_order_id 
    FOREIGN KEY (order_id) REFERENCES orders(id);
```

---

## Circuit Breaker Implementation

### Circuit Breaker Service

```python
# src/app/modules/payments/circuit_breaker.py

import asyncio
import logging
from typing import Callable, Any

logger = logging.getLogger(__name__)

class CircuitBreaker:
    """Simple circuit breaker for payment gateway calls."""
    
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        expected_exception: Exception = Exception
    ):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.expected_exception = expected_exception
        
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "closed"  # closed, open, half-open
    
    async def call(self, func: Callable, *args, **kwargs) -> Any:
        """Execute function with circuit breaker protection."""
        
        if self.state == "open":
            if self._should_attempt_reset():
                self.state = "half-open"
            else:
                raise PaymentServiceUnavailableError("Payment service temporarily unavailable")
        
        try:
            result = await func(*args, **kwargs)
            self._on_success()
            return result
            
        except self.expected_exception as e:
            self._on_failure()
            raise
    
    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to attempt recovery."""
        if not self.last_failure_time:
            return True
        
        elapsed = asyncio.get_event_loop().time() - self.last_failure_time
        return elapsed >= self.recovery_timeout
    
    def _on_success(self):
        """Reset circuit breaker on successful operation."""
        self.failure_count = 0
        self.state = "closed"
    
    def _on_failure(self):
        """Increment failure count and potentially open circuit."""
        self.failure_count += 1
        self.last_failure_time = asyncio.get_event_loop().time()
        
        if self.failure_count >= self.failure_threshold:
            self.state = "open"
            logger.warning(
                "payment_circuit_breaker_opened",
                failure_count=self.failure_count
            )
```

### Integration with Payment Service

```python
# src/app/modules/payments/service.py (continued)

class PaymentService:
    """Service for processing payments with idempotency."""
    
    def __init__(self, gateway: MockPaymentGateway):
        self.gateway = gateway
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=5,
            recovery_timeout=60,
            expected_exception=PaymentGatewayError
        )
    
    async def _charge_with_circuit_breaker(
        self,
        amount: float,
        idempotency_key: str
    ) -> Dict[str, Any]:
        """Execute gateway charge with circuit breaker protection."""
        
        async def charge_operation():
            return await self.gateway.charge(
                amount=amount,
                idempotency_key=idempotency_key,
                timeout=5.0
            )
        
        return await self.circuit_breaker.call(charge_operation)
```

---

## Observability & Monitoring

### Structured Logging

```python
# src/app/modules/payments/logging.py

import logging
import json
from typing import Dict, Any

logger = logging.getLogger(__name__)

def log_payment_attempt(
    event: str,
    order_id: str,
    idempotency_key: str,
    **kwargs
):
    """Log payment events with structured data."""
    
    log_data = {
        "event": event,
        "order_id": order_id,
        "idempotency_key": idempotency_key,
        "timestamp": datetime.utcnow().isoformat(),
        **kwargs
    }
    
    logger.info(json.dumps(log_data))

def log_payment_success(
    order_id: str,
    transaction_id: str,
    amount: float,
    attempt_count: int
):
    """Log successful payment."""
    log_payment_attempt(
        "payment_success",
        order_id=order_id,
        transaction_id=transaction_id,
        amount=amount,
        attempt_count=attempt_count
    )

def log_payment_failure(
    order_id: str,
    error: str,
    amount: float,
    attempt_count: int
):
    """Log failed payment."""
    log_payment_attempt(
        "payment_failure",
        order_id=order_id,
        error=error,
        amount=amount,
        attempt_count=attempt_count
    )
```

### Metrics Collection

```python
# src/app/modules/payments/metrics.py

from prometheus_client import Counter, Histogram, Gauge

# Payment operation metrics
payment_attempts = Counter(
    "payment_attempts_total",
    "Total payment attempts",
    ["status", "gateway"]  # success, failed, timeout
)

payment_duration = Histogram(
    "payment_duration_seconds",
    "Time to complete payment",
    buckets=[0.5, 1.0, 2.0, 5.0, 10.0]
)

# Idempotency metrics
idempotency_hits = Counter(
    "payment_idempotency_hits_total",
    "Total idempotency key hits"
)

# Circuit breaker metrics
circuit_breaker_state = Gauge(
    "payment_circuit_breaker_state",
    "Circuit breaker state (0=closed, 1=open, 2=half-open)"
)
```

---

## Testing Requirements

### Unit Tests

```python
# tests/unit/test_payment_service.py

import pytest
from unittest.mock import AsyncMock
from sqlalchemy.ext.asyncio import AsyncSession

@pytest.mark.asyncio
async def test_charge_success(async_session: AsyncSession):
    """Test successful payment charge."""
    gateway_mock = AsyncMock()
    gateway_mock.charge.return_value = {
        "transaction_id": "txn_123",
        "status": "SUCCESS",
        "amount": 500.0
    }
    
    service = PaymentService(gateway_mock)
    
    result = await service.charge_order(
        order_id="order_1",
        amount=500.0,
        idempotency_key="idempotency_abc",
        session=async_session
    )
    
    assert result["status"] == "SUCCESS"
    assert result["transaction_id"] == "txn_123"
    gateway_mock.charge.assert_called_once()

@pytest.mark.asyncio
async def test_charge_idempotent(async_session: AsyncSession):
    """Test idempotency prevents duplicate charges."""
    gateway_mock = AsyncMock()
    gateway_mock.charge.return_value = {
        "transaction_id": "txn_123",
        "status": "SUCCESS"
    }
    
    service = PaymentService(gateway_mock)
    
    # First call
    result1 = await service.charge_order(
        order_id="order_1",
        amount=500.0,
        idempotency_key="idempotency_abc",
        session=async_session
    )
    
    # Second call with same idempotency key
    result2 = await service.charge_order(
        order_id="order_1",
        amount=500.0,
        idempotency_key="idempotency_abc",
        session=async_session
    )
    
    # Should return same result, gateway called only once
    assert result1 == result2
    assert result1["transaction_id"] == "txn_123"
    gateway_mock.charge.assert_called_once()

@pytest.mark.asyncio
async def test_charge_failure_recorded(async_session: AsyncSession):
    """Test payment failure is recorded in database."""
    gateway_mock = AsyncMock()
    gateway_mock.charge.side_effect = PaymentGatewayError("Declined")
    
    service = PaymentService(gateway_mock)
    
    with pytest.raises(PaymentGatewayError):
        await service.charge_order(
            order_id="order_1",
            amount=500.0,
            idempotency_key="idempotency_abc",
            session=async_session
        )
    
    # Verify failed payment recorded
    from sqlalchemy import select
    payment = await async_session.execute(
        select(Payment).where(Payment.idempotency_key == "idempotency_abc")
    )
    payment = payment.scalar()
    
    assert payment.status == "FAILED"
    assert payment.error_reason == "Declined"

@pytest.mark.asyncio
async def test_mock_gateway_success_rate():
    """Test mock gateway produces expected success rate."""
    gateway = MockPaymentGateway()
    
    results = []
    for i in range(1000):
        try:
            await gateway.charge(
                amount=100.0,
                idempotency_key=f"key_{i}"
            )
            results.append("SUCCESS")
        except PaymentGatewayError:
            results.append("FAILED")
    
    success_rate = results.count("SUCCESS") / len(results)
    assert 0.85 <= success_rate <= 0.95, f"Expected ~90%, got {success_rate:.1%}"

@pytest.mark.asyncio
async def test_circuit_breaker_opens_after_failures():
    """Test circuit breaker opens after consecutive failures."""
    gateway_mock = AsyncMock()
    gateway_mock.charge.side_effect = PaymentGatewayError("Gateway down")
    
    service = PaymentService(gateway_mock)
    
    # Trigger multiple failures
    for _ in range(5):
        with pytest.raises(PaymentGatewayError):
            await service.charge_order(
                order_id="order_1",
                amount=100.0,
                idempotency_key=f"key_{_}",
                session=async_session
            )
    
    # Circuit breaker should now be open
    with pytest.raises(PaymentServiceUnavailableError):
        await service.charge_order(
            order_id="order_2",
            amount=100.0,
            idempotency_key="key_new",
            session=async_session
        )
```

### Integration Tests

```python
# tests/integration/test_payment_flow.py

import pytest
from httpx import AsyncClient

@pytest.mark.integration
async def test_payment_end_to_end(client: AsyncClient, async_session: AsyncSession):
    """Test complete payment flow from order to confirmation."""
    
    # Create order first (would be done by orders module)
    # This test assumes order creation endpoint exists
    
    # Attempt payment
    response = await client.post(
        "/api/v1/orders/order_1/pay",
        json={
            "amount": 500.0,
            "idempotency_key": "payment_123"
        }
    )
    
    # Should succeed (90% chance with mock gateway)
    if response.status_code == 200:
        data = response.json()
        assert "transaction_id" in data
        assert data["status"] == "SUCCESS"
        
        # Verify payment recorded in database
        payment = await async_session.execute(
            select(Payment).where(Payment.transaction_id == data["transaction_id"])
        )
        payment = payment.scalar()
        assert payment is not None
        assert payment.status == "SUCCESS"
    
    # Test idempotency
    response2 = await client.post(
        "/api/v1/orders/order_1/pay",
        json={
            "amount": 500.0,
            "idempotency_key": "payment_123"  # Same key
        }
    )
    
    # Should return same result without new charge
    assert response2.status_code == 200
    data2 = response2.json()
    assert data == data2  # Same response
```

---

## Code Review Checklist

- [ ] **Idempotency**: Does charge check existing payments before calling gateway?
- [ ] **Unique Constraints**: Are idempotency keys properly constrained in database?
- [ ] **Circuit Breaker**: Is gateway call protected by circuit breaker?
- [ ] **Timeout Handling**: Are gateway calls wrapped with explicit timeouts?
- [ ] **Error Recording**: Are failed attempts recorded with error details?
- [ ] **Logging**: Are payment events logged with structured data?
- [ ] **Mock Behavior**: Does gateway simulate 90% success and realistic latency?
- [ ] **Testing**: Are idempotency, failure, and circuit breaker scenarios tested?
- [ ] **Concurrency**: Does implementation prevent race conditions on idempotency?

---

## Performance Targets

- Payment charge: <2s (including mock gateway latency)
- Idempotency check: <50ms (indexed database lookup)
- Circuit breaker response: <10ms (fail-fast when open)
- Database insert: <20ms per payment record

---

## File Structure

```
src/app/modules/payments/
├── __init__.py
├── api/
│   ├── __init__.py
│   └── routes.py          # Payment endpoints
├── domain/
│   ├── __init__.py
│   └── payment.py         # Payment entity
├── services/
│   ├── __init__.py
│   ├── payment_service.py      # Core payment logic
│   └── circuit_breaker.py      # Circuit breaker implementation
├── mock_gateway.py        # Mock payment gateway
├── exceptions.py          # Custom exceptions
├── metrics.py             # Prometheus metrics
├── logging.py             # Structured logging helpers
└── migrations/            # Database migrations
```

---

**Dependencies**: shared (database, logging), orders (order association)  
**Performance Target**: <2s payment processing  
**Reliability Target**: 90% success rate simulation