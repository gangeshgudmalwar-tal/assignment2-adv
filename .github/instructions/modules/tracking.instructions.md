# Tracking Module Guidelines

**Scope**: GPS location ingestion, real-time tracking, SSE fanout  
**Applies to**: `src/app/modules/tracking/` directory and related files  
**Dependencies**: shared (Redis, messaging), orders (delivery association)  
**Last Updated**: 2025-12-30

---

## Purpose & Responsibilities

### Core Responsibilities
- Ingest GPS events from drivers via Redpanda/Kafka
- Validate and store latest driver locations in Redis
- Provide real-time location updates via Server-Sent Events
- Monitor consumer lag and system performance
- Handle backpressure during high load or service degradation

### Boundaries
- **Owns**: GPS event processing, location caching, SSE streaming
- **Collaborates with**: Orders (delivery tracking), Shared (Redis pub/sub)
- **Does not handle**: Driver assignment, order management, route optimization

---

## Data Architecture

### Redis Data Model

```python
# Latest driver location cache
# Key: driver:{driver_id}:location
# TTL: 60 seconds (configurable)
# Value: JSON serialized location data

location_data = {
    "driver_id": "driver_123",
    "lat": 19.0760,        # Latitude (-90 to 90)
    "lng": 72.8777,        # Longitude (-180 to 180)
    "timestamp": "2025-12-30T10:15:30Z",  # ISO 8601
    "accuracy": 10.5,      # Meters (optional)
    "speed": 25.5          # km/h (optional)
}
```

### Redpanda Topic Configuration

```yaml
# Topic: driver.location.v1
# Partitioning: By driver_id for ordering
# Retention: 24 hours
# Replication: 3 (production)

topic_config:
  name: driver.location.v1
  partitions: 6
  replication_factor: 1  # Local development
  retention_ms: 86400000  # 24 hours
  segment_ms: 3600000     # 1 hour segments
```

### Event Schema

```python
# src/app/modules/tracking/schemas.py

from pydantic import BaseModel, validator
from datetime import datetime
from typing import Optional

class GPSLocationEvent(BaseModel):
    """GPS location update from driver app."""
    
    driver_id: str
    lat: float
    lng: float
    timestamp: datetime
    accuracy: Optional[float] = 10.0
    speed: Optional[float] = 0.0
    
    @validator('lat')
    def validate_latitude(cls, v):
        if not -90 <= v <= 90:
            raise ValueError('Latitude must be between -90 and 90')
        return v
    
    @validator('lng')
    def validate_longitude(cls, v):
        if not -180 <= v <= 180:
            raise ValueError('Longitude must be between -180 and 180')
        return v
    
    @validator('timestamp')
    def validate_timestamp(cls, v):
        # Reject future timestamps (allow 5 minute clock skew)
        if v > datetime.utcnow().replace(second=0, microsecond=0) + timedelta(minutes=5):
            raise ValueError('Timestamp cannot be more than 5 minutes in the future')
        return v
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
```

---

## GPS Ingestion Service

### Consumer Implementation

```python
# src/app/modules/tracking/services/ingestion_service.py

import json
import logging
from typing import Dict, Any
from datetime import datetime, timedelta

from aiokafka import AIOKafkaConsumer
from redis.asyncio import Redis

from ..schemas import GPSLocationEvent

logger = logging.getLogger(__name__)

class GPSIngestionService:
    """Service for ingesting and processing GPS location events."""
    
    def __init__(self, redis: Redis, consumer_config: Dict[str, Any]):
        self.redis = redis
        self.consumer_config = consumer_config
        self.consumer = None
    
    async def start_consuming(self) -> None:
        """Start consuming GPS events from Redpanda."""
        self.consumer = AIOKafkaConsumer(
            "driver.location.v1",
            **self.consumer_config
        )
        
        await self.consumer.start()
        
        try:
            logger.info("Started GPS event consumer")
            async for message in self.consumer:
                await self.process_gps_event(message.value)
        except Exception as e:
            logger.error("Consumer error", error=str(e))
            raise
        finally:
            await self.consumer.stop()
    
    async def process_gps_event(self, raw_event: Dict[str, Any]) -> None:
        """
        Process a single GPS event.
        
        Validation → Normalization → Redis storage → Pub/Sub broadcast
        """
        try:
            # Validate and normalize event
            event = GPSLocationEvent(**raw_event)
            
            # Convert to storage format
            location_data = {
                "driver_id": event.driver_id,
                "lat": event.lat,
                "lng": event.lng,
                "timestamp": event.timestamp.isoformat(),
                "accuracy": event.accuracy,
                "speed": event.speed
            }
            
            # Store in Redis (latest location)
            cache_key = f"driver:{event.driver_id}:location"
            await self.redis.set(
                cache_key,
                json.dumps(location_data),
                ex=60  # 60 second TTL
            )
            
            # Broadcast to subscribers
            await self.redis.publish(
                f"location.updated.{event.driver_id}",
                json.dumps(location_data)
            )
            
            logger.info(
                "GPS event processed",
                driver_id=event.driver_id,
                lat=event.lat,
                lng=event.lng,
                processing_time_ms=self._get_processing_time()
            )
            
        except Exception as e:
            logger.error(
                "GPS event processing failed",
                error=str(e),
                raw_event=raw_event
            )
            # Continue processing other events
    
    def _get_processing_time(self) -> float:
        """Get processing time for metrics (placeholder)."""
        return 0.0  # Would use time.perf_counter() in real implementation
```

### Consumer Configuration

```python
# src/app/modules/tracking/config.py

consumer_config = {
    "bootstrap_servers": ["redpanda:29092"],
    "group_id": "tracking-ingest",
    "auto_offset_reset": "earliest",
    "enable_auto_commit": True,
    "max_poll_records": 100,      # Batch size
    "session_timeout_ms": 30000,
    "heartbeat_interval_ms": 3000,
    "max_poll_interval_ms": 300000,  # 5 minutes
    "value_deserializer": lambda m: json.loads(m.decode("utf-8"))
}
```

---

## Real-Time Tracking API

### SSE Endpoint Implementation

```python
# src/app/modules/tracking/api/routes.py

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from redis.asyncio import Redis
import json
import asyncio

from ..services import TrackingService

router = APIRouter()

@router.get("/orders/{order_id}/track")
async def track_order_location(
    order_id: str,
    session: AsyncSession = Depends(get_db_session),
    redis: Redis = Depends(get_redis),
    current_user = Depends(get_current_user)
) -> StreamingResponse:
    """
    Stream real-time driver location updates via Server-Sent Events.
    
    SSE format: data: {"driver_id": "...", "lat": ..., "lng": ...}\n\n
    """
    
    # Verify order access
    tracking_service = TrackingService(session, redis)
    delivery = await tracking_service.get_delivery_for_order(order_id, current_user.id)
    
    if not delivery:
        raise HTTPException(404, "Order or delivery not found")
    
    if delivery.status == "DELIVERED":
        raise HTTPException(400, "Order already delivered")
    
    # Start SSE stream
    return StreamingResponse(
        tracking_service.stream_driver_location(delivery.driver_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
            "Access-Control-Allow-Origin": "*"  # CORS for web clients
        }
    )
```

### Tracking Service

```python
# src/app/modules/tracking/services/tracking_service.py

from typing import AsyncGenerator
import json
import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from redis.asyncio import Redis

logger = logging.getLogger(__name__)

class TrackingService:
    """Service for real-time order tracking."""
    
    def __init__(self, session: AsyncSession, redis: Redis):
        self.session = session
        self.redis = redis
    
    async def get_delivery_for_order(self, order_id: str, customer_id: str) -> Optional[object]:
        """Get delivery information for order (customer must own order)."""
        # Verify order ownership and get delivery
        result = await self.session.execute(
            select(Delivery).join(Order).where(
                Delivery.order_id == order_id,
                Order.customer_id == customer_id
            )
        )
        return result.scalar_one_or_none()
    
    async def stream_driver_location(self, driver_id: str) -> AsyncGenerator[str, None]:
        """
        Stream driver location updates via SSE.
        
        Yields SSE-formatted messages until delivery completes.
        """
        pubsub = self.redis.pubsub()
        channel = f"location.updated.{driver_id}"
        
        await pubsub.subscribe(channel)
        
        try:
            # Send current location immediately
            current_location = await self.redis.get(f"driver:{driver_id}:location")
            if current_location:
                yield f"data: {current_location.decode()}\n\n"
            
            # Stream updates
            while True:
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=30.0)
                
                if message:
                    if message["type"] == "message":
                        location_data = message["data"].decode()
                        yield f"data: {location_data}\n\n"
                        
                        # Log for monitoring
                        location = json.loads(location_data)
                        logger.info(
                            "Location update sent to customer",
                            driver_id=driver_id,
                            lat=location["lat"],
                            lng=location["lng"]
                        )
                
                # Check if we should stop streaming (delivery completed)
                # This would check delivery status periodically
                
        except Exception as e:
            logger.error("SSE streaming error", error=str(e), driver_id=driver_id)
            raise
        finally:
            await pubsub.unsubscribe(channel)
```

---

## Monitoring & Observability

### Consumer Lag Monitoring

```python
# src/app/modules/tracking/services/monitoring_service.py

from aiokafka import AIOKafkaConsumer
from typing import Dict
import logging

logger = logging.getLogger(__name__)

class MonitoringService:
    """Service for monitoring tracking system health."""
    
    def __init__(self, consumer: AIOKafkaConsumer):
        self.consumer = consumer
    
    async def get_consumer_lag(self) -> Dict[str, int]:
        """
        Calculate consumer lag across all partitions.
        
        Lag = latest offset - committed offset
        """
        try:
            # Get committed offsets
            committed = await self.consumer.committed()
            
            lag_by_partition = {}
            total_lag = 0
            
            for partition, committed_offset in committed.items():
                # Get latest offset
                end_offsets = await self.consumer.end_offsets([partition])
                latest_offset = end_offsets[partition]
                
                lag = latest_offset - committed_offset
                lag_by_partition[str(partition)] = lag
                total_lag += lag
            
            return {
                "total_lag": total_lag,
                "by_partition": lag_by_partition,
                "timestamp": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            logger.error("Failed to get consumer lag", error=str(e))
            return {"error": str(e)}
    
    async def check_system_health(self) -> Dict[str, Any]:
        """Comprehensive health check for tracking system."""
        lag_info = await self.get_consumer_lag()
        
        # Define health thresholds
        is_healthy = lag_info.get("total_lag", 0) < 1000  # 1000 messages lag threshold
        
        return {
            "healthy": is_healthy,
            "consumer_lag": lag_info,
            "timestamp": datetime.utcnow().isoformat()
        }
```

### Performance Metrics

```python
# src/app/modules/tracking/metrics.py

from prometheus_client import Counter, Histogram, Gauge

# Throughput metrics
gps_events_processed = Counter(
    "gps_events_processed_total",
    "Total GPS events processed",
    ["status"]  # success, validation_error, processing_error
)

# Latency metrics
gps_processing_duration = Histogram(
    "gps_processing_duration_seconds",
    "Time to process GPS event",
    buckets=[0.001, 0.005, 0.01, 0.05, 0.1, 0.5]
)

sse_delivery_latency = Histogram(
    "sse_delivery_latency_seconds",
    "Time from Redis update to SSE delivery",
    buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 2.0]
)

# System metrics
consumer_lag = Gauge("consumer_lag_messages", "Current consumer lag")
active_sse_connections = Gauge("active_sse_connections", "Active SSE connections")
```

---

## Error Handling & Resilience

### Custom Exceptions

```python
# src/app/modules/tracking/exceptions.py

class TrackingError(Exception):
    """Base exception for tracking-related errors."""
    pass

class InvalidGPSDataError(TrackingError):
    """Raised when GPS event data is invalid."""
    pass

class DeliveryNotFoundError(TrackingError):
    """Raised when delivery information is not found."""
    pass

class ConsumerLagError(TrackingError):
    """Raised when consumer lag exceeds thresholds."""
    pass
```

### Circuit Breaker Pattern

```python
# src/app/modules/tracking/services/circuit_breaker.py

from redis.asyncio import Redis
import asyncio
import logging

logger = logging.getLogger(__name__)

class RedisCircuitBreaker:
    """Circuit breaker for Redis operations."""
    
    def __init__(self, redis: Redis, failure_threshold: int = 5, recovery_timeout: int = 60):
        self.redis = redis
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "closed"  # closed, open, half-open
    
    async def execute_with_breaker(self, operation, *args, **kwargs):
        """Execute Redis operation with circuit breaker protection."""
        
        if self.state == "open":
            if self._should_attempt_reset():
                self.state = "half-open"
            else:
                raise CircuitBreakerOpenError("Redis circuit breaker is open")
        
        try:
            result = await operation(*args, **kwargs)
            self._on_success()
            return result
            
        except Exception as e:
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
            logger.warning("Redis circuit breaker opened", failure_count=self.failure_count)
```

---

## Testing Requirements

### Unit Tests

```python
# tests/unit/test_ingestion_service.py

import pytest
from unittest.mock import AsyncMock, MagicMock
import json

@pytest.mark.asyncio
async def test_gps_event_processing_valid():
    """Test successful GPS event processing."""
    redis_mock = AsyncMock()
    service = GPSIngestionService(redis_mock, {})
    
    event = {
        "driver_id": "driver_1",
        "lat": 19.0760,
        "lng": 72.8777,
        "timestamp": "2025-12-30T10:15:30Z",
        "accuracy": 10.0
    }
    
    await service.process_gps_event(event)
    
    # Verify Redis storage
    redis_mock.set.assert_called_once()
    call_args = redis_mock.set.call_args
    assert "driver:driver_1:location" in call_args[0]
    
    # Verify pub/sub broadcast
    redis_mock.publish.assert_called_once()
    assert "location.updated.driver_1" in redis_mock.publish.call_args[0]

@pytest.mark.asyncio
async def test_gps_event_validation_invalid_coordinates():
    """Test rejection of invalid GPS coordinates."""
    redis_mock = AsyncMock()
    service = GPSIngestionService(redis_mock, {})
    
    event = {
        "driver_id": "driver_1",
        "lat": 200,  # Invalid latitude
        "lng": 72.8777,
        "timestamp": "2025-12-30T10:15:30Z"
    }
    
    with pytest.raises(ValueError, match="Latitude must be between"):
        await service.process_gps_event(event)
    
    # Verify no Redis operations
    redis_mock.set.assert_not_called()
    redis_mock.publish.assert_not_called()

@pytest.mark.asyncio
async def test_sse_stream_includes_current_location():
    """Test SSE stream sends current location immediately."""
    session_mock = AsyncMock()
    redis_mock = AsyncMock()
    
    service = TrackingService(session_mock, redis_mock)
    
    # Mock current location in Redis
    current_location = json.dumps({
        "driver_id": "driver_1",
        "lat": 19.0760,
        "lng": 72.8777,
        "timestamp": "2025-12-30T10:15:30Z"
    })
    redis_mock.get.return_value = current_location.encode()
    
    # Mock pubsub
    pubsub_mock = AsyncMock()
    redis_mock.pubsub.return_value = pubsub_mock
    pubsub_mock.get_message.return_value = None  # No new messages
    
    stream = service.stream_driver_location("driver_1")
    
    # Get first message (should be current location)
    message = await stream.__anext__()
    assert f"data: {current_location.decode()}" in message
```

### Integration Tests

```python
# tests/integration/test_tracking_flow.py

import pytest
import asyncio
import json
from aiokafka import AIOKafkaProducer
from httpx import AsyncClient

@pytest.mark.integration
async def test_gps_ingest_to_sse_delivery(client: AsyncClient):
    """End-to-end GPS event processing and SSE delivery."""
    
    # Produce GPS event to Redpanda
    producer = AIOKafkaProducer(bootstrap_servers=["redpanda:29092"])
    await producer.start()
    
    event = {
        "driver_id": "driver_1",
        "lat": 19.0760,
        "lng": 72.8777,
        "timestamp": datetime.utcnow().isoformat(),
        "accuracy": 10.0
    }
    
    await producer.send_and_wait(
        "driver.location.v1",
        json.dumps(event).encode(),
        key=b"driver_1"
    )
    await producer.stop()
    
    # Wait for consumer processing
    await asyncio.sleep(2)
    
    # Verify location stored in Redis
    redis = await aioredis.create_redis_pool("redis://redis:6379")
    stored_location = await redis.get("driver:driver_1:location")
    assert stored_location is not None
    
    location_data = json.loads(stored_location)
    assert location_data["lat"] == 19.0760
    assert location_data["lng"] == 72.8777
    
    # Test SSE endpoint (would need order/delivery setup)
    # response = await client.get("/api/v1/orders/order_1/track")
    # assert response.status_code == 200

@pytest.mark.integration
async def test_consumer_lag_monitoring():
    """Test consumer lag calculation."""
    consumer_mock = AsyncMock()
    
    # Mock committed offsets
    consumer_mock.committed.return_value = {0: 100, 1: 200}
    consumer_mock.end_offsets.return_value = {0: 150, 1: 250}
    
    monitoring = MonitoringService(consumer_mock)
    lag_info = await monitoring.get_consumer_lag()
    
    assert lag_info["total_lag"] == 100  # (150-100) + (250-200)
    assert lag_info["by_partition"]["0"] == 50
    assert lag_info["by_partition"]["1"] == 50
```

---

## Code Review Checklist

- [ ] **Validation**: Are GPS coordinates and timestamps properly validated?
- [ ] **Redis TTL**: Is location TTL appropriate for update frequency?
- [ ] **SSE Headers**: Are proper headers set to disable buffering?
- [ ] **Authorization**: Does tracking endpoint verify order ownership?
- [ ] **Error Handling**: Are exceptions properly caught and logged?
- [ ] **Monitoring**: Is consumer lag tracked and alerted on?
- [ ] **Performance**: Do operations meet latency targets (<2s end-to-end)?
- [ ] **Testing**: Are validation, streaming, and lag monitoring tested?

---

## Performance Targets

- GPS ingest throughput: 2,000 events/sec (500/sec local)
- Processing latency: <50ms per event
- Redis write latency: <5ms
- SSE delivery latency: <200ms from update to client
- End-to-end latency: <2s (P99)
- Consumer lag: <5s (alert >30s)

---

## File Structure

```
src/app/modules/tracking/
├── __init__.py
├── api/
│   ├── __init__.py
│   └── routes.py          # SSE tracking endpoint
├── domain/
│   ├── __init__.py
│   └── location.py        # Location entity
├── services/
│   ├── __init__.py
│   ├── ingestion_service.py    # GPS consumer
│   ├── tracking_service.py     # SSE streaming
│   └── monitoring_service.py   # Lag monitoring
├── schemas.py             # Pydantic schemas
├── exceptions.py          # Custom exceptions
├── metrics.py             # Prometheus metrics
├── config.py              # Consumer configuration
└── migrations/            # Database migrations (if needed)
```

---

**Dependencies**: shared (Redis, messaging), orders (delivery association)  
**Performance Target**: <2s latency from GPS to customer display  
**Throughput Target**: 2,000 GPS events/sec