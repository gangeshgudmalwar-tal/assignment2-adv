# Kafka & Celery Configuration Guidelines

**Scope**: Message queue and task queue configuration  
**Applies to**: Kafka/Redpanda topics, Celery tasks, consumer groups  
**Tools**: kafka-tools, celery monitoring  
**Last Updated**: 2025-12-30

---

## Kafka/Redpanda Topic Design

### Topic Naming Convention

```
{domain}.{entity}.{version}
```

Examples:
- `driver.location.v1` — GPS location events
- `order.status.v1` — Order status changes
- `restaurant.menu.v1` — Menu updates
- `payment.event.v1` — Payment processing events

### Topic Configuration

```yaml
# Topics configuration (for Redpanda or Kafka)

topics:
  - name: driver.location.v1
    partitions: 6  # Scale with expected throughput
    replication_factor: 3
    retention_ms: 86400000  # 24 hours
    segment_ms: 3600000     # 1 hour segments
    
  - name: order.status.v1
    partitions: 3
    replication_factor: 3
    retention_ms: 604800000  # 7 days
    segment_ms: 3600000
    
  - name: restaurant.menu.v1
    partitions: 3
    replication_factor: 3
    retention_ms: 2592000000  # 30 days
    segment_ms: 86400000     # 1 day
```

### Partition Strategy

- **GPS Events**: Partition by `driver_id` (order preservation per driver)
- **Order Events**: Partition by `order_id` (order processing sequence)
- **Restaurant Events**: Partition by `restaurant_id` (menu updates)

```python
# Partition key strategy
def get_partition_key(event_type: str, event_data: dict) -> str:
    """Determine partition key for ordering."""
    if event_type == "driver.location":
        return event_data["driver_id"]
    elif event_type == "order.status":
        return event_data["order_id"]
    elif event_type == "restaurant.menu":
        return event_data["restaurant_id"]
    else:
        return str(uuid4())  # Random for unordered events
```

---

## Consumer Group Configuration

### Consumer Groups

```python
# src/app/modules/tracking/kafka_consumer.py

from aiokafka import AIOKafkaConsumer

class GPSConsumer:
    def __init__(self, config: ConsumerConfig):
        self.consumer = AIOKafkaConsumer(
            "driver.location.v1",
            bootstrap_servers=config.bootstrap_servers,
            group_id="tracking-ingest",  # Consumer group name
            auto_offset_reset="earliest",
            enable_auto_commit=True,
            max_poll_records=100,  # Batch size
            session_timeout_ms=30000,
            heartbeat_interval_ms=3000,
            max_poll_interval_ms=300000,  # 5 minutes
            value_deserializer=lambda m: json.loads(m.decode("utf-8"))
        )
```

### Consumer Group Strategy

- **tracking-ingest**: GPS location processing (single consumer group)
- **order-processing**: Order status updates (multiple workers)
- **notification-service**: Restaurant notifications (idempotent consumers)

### Offset Management

```python
# Manual offset control for critical consumers
async def process_batch_safe(consumer: AIOKafkaConsumer, messages: list):
    """Process batch with manual offset commit."""
    try:
        # Process messages
        for message in messages:
            await process_gps_event(message.value)
        
        # Commit offsets only after successful processing
        await consumer.commit()
        
    except Exception as e:
        logger.error("batch_processing_failed", error=str(e))
        # Don't commit offsets - will retry
        raise
```

---

## Celery Task Configuration

### Celery App Setup

```python
# src/app/shared/messaging/celery_app.py

from celery import Celery
from kombu import Exchange, Queue

celery_app = Celery(
    "swifteats",
    broker=os.environ["RABBITMQ_URL"],  # amqp://guest:guest@rabbitmq:5672/
    backend="redis://redis:6379/1",     # Results stored in Redis
)

celery_app.conf.update(
    # Task execution
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    
    # Reliability
    task_acks_late=True,              # Ack after task completion
    worker_prefetch_multiplier=1,     # One task per worker
    task_reject_on_worker_lost=True, # Re-queue on worker crash
    
    # Timeouts
    task_time_limit=600,              # Hard timeout: 10 minutes
    task_soft_time_limit=540,         # Soft timeout: 9 minutes
    
    # Retry policy
    task_default_retry_delay=60,      # Base delay: 60 seconds
    task_max_retries=3,               # Max retries: 3
    task_retry_backoff=True,          # Exponential backoff
    task_retry_backoff_max=600,       # Max delay: 10 minutes
    task_retry_jitter=True,           # Add randomness
    
    # Queue configuration
    task_default_queue="orders",
    task_default_exchange=Exchange("orders", type="direct"),
    task_queues=(
        Queue("orders", routing_key="orders"),
        Queue("notifications", routing_key="notifications"),
        Queue("tracking", routing_key="tracking"),
    ),
)
```

### Task Definition Patterns

```python
# src/app/modules/orders/tasks.py

@celery_app.task(bind=True, max_retries=3, default_retry_delay=4)
def process_payment_and_confirm(self, order_id: str, idempotency_key: str):
    """
    Process payment and confirm order.
    
    Idempotency: Safe to retry with same idempotency_key.
    Retry: 3 attempts with exponential backoff (4s, 16s, 64s).
    """
    logger.info("payment_processing_start", task_id=self.request.id, order_id=order_id)
    
    try:
        # Check idempotency
        existing = Payment.get_by_idempotency_key(idempotency_key)
        if existing and existing.status == "SUCCESS":
            logger.info("payment_already_processed", order_id=order_id)
            return
        
        # Process payment (mocked)
        result = await mock_payment_gateway.charge(order_id=order_id)
        
        # Record payment
        payment = Payment(
            order_id=order_id,
            idempotency_key=idempotency_key,
            status="SUCCESS",
            transaction_id=result["transaction_id"]
        )
        session.add(payment)
        session.commit()
        
        # Update order status
        order = Order.get_by_id(order_id)
        order.status = "CONFIRMED"
        session.commit()
        
        # Enqueue next task
        notify_restaurant.delay(order_id=order_id)
        
        logger.info("payment_processing_success", order_id=order_id)
        
    except PaymentGatewayError as e:
        logger.warning(
            "payment_failed",
            order_id=order_id,
            error=str(e),
            retry_count=self.request.retries
        )
        
        # Record failed attempt
        payment = Payment(
            order_id=order_id,
            idempotency_key=idempotency_key,
            status="FAILED",
            error_reason=str(e)
        )
        session.add(payment)
        session.commit()
        
        # Retry with exponential backoff
        raise self.retry(exc=e, countdown=2 ** self.request.retries)
    
    except Exception as e:
        logger.error(
            "payment_processing_error",
            order_id=order_id,
            error=str(e),
            retry_count=self.request.retries
        )
        raise

@celery_app.task(bind=True, max_retries=2)
def notify_restaurant(self, order_id: str):
    """
    Notify restaurant of new order.
    
    Best-effort delivery: Don't retry on permanent failures.
    """
    logger.info("restaurant_notification_start", task_id=self.request.id, order_id=order_id)
    
    try:
        order = Order.get_by_id(order_id)
        if not order:
            logger.warning("order_not_found", order_id=order_id)
            return
        
        # Send notification (webhook, websocket, etc.)
        await notification_service.notify_restaurant(
            restaurant_id=order.restaurant_id,
            order_id=order_id
        )
        
        logger.info("restaurant_notification_success", order_id=order_id)
        
    except NotificationError as e:
        logger.warning(
            "restaurant_notification_failed",
            order_id=order_id,
            error=str(e),
            retry_count=self.request.retries
        )
        
        if self.request.retries < self.max_retries:
            raise self.retry(exc=e, countdown=10)
        else:
            logger.error("restaurant_notification_permanent_failure", order_id=order_id)
```

---

## Message Schema Design

### Event Schemas

```python
# src/app/modules/tracking/schemas.py

from pydantic import BaseModel
from datetime import datetime

class GPSLocationEvent(BaseModel):
    """GPS location update from driver."""
    driver_id: str
    lat: float
    lng: float
    timestamp: datetime
    accuracy: float = 10.0  # meters
    speed: float = 0.0      # km/h
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }

class OrderStatusEvent(BaseModel):
    """Order status change."""
    order_id: str
    old_status: str
    new_status: str
    timestamp: datetime
    reason: Optional[str] = None

class RestaurantMenuEvent(BaseModel):
    """Restaurant menu update."""
    restaurant_id: str
    menu_version: int
    timestamp: datetime
    changes: list[str]  # ["item_added", "price_updated", etc.]
```

### Schema Evolution

- **Backward Compatible**: Add optional fields
- **Version in Topic Name**: `driver.location.v1`, `driver.location.v2`
- **Schema Registry**: Use Confluent Schema Registry for validation

```python
# Schema registry integration
from confluent_kafka.schema_registry import SchemaRegistryClient
from confluent_kafka.schema_registry.avro import AvroSerializer

schema_registry = SchemaRegistryClient({"url": "http://schema-registry:8081"})
avro_serializer = AvroSerializer(
    schema_registry,
    gps_location_schema,
    lambda obj, ctx: obj.dict()  # Pydantic to dict
)
```

---

## Monitoring & Observability

### Consumer Lag Monitoring

```python
# src/app/modules/tracking/monitoring.py

async def get_consumer_lag(consumer: AIOKafkaConsumer) -> dict:
    """Monitor consumer lag for alerting."""
    positions = await consumer.committed()
    
    lag_by_partition = {}
    for partition, offset in positions.items():
        end_offset = await consumer.end_offsets([partition])[partition]
        lag = end_offset - offset
        lag_by_partition[partition] = lag
    
    total_lag = sum(lag_by_partition.values())
    
    # Expose as metric
    consumer_lag_gauge.set(total_lag)
    
    return {
        "total_lag": total_lag,
        "by_partition": lag_by_partition,
        "timestamp": datetime.utcnow().isoformat()
    }

# Health check endpoint
@app.get("/health/kafka")
async def kafka_health():
    """Kafka consumer health check."""
    lag_info = await get_consumer_lag(consumer)
    
    if lag_info["total_lag"] > 1000:  # Alert threshold
        raise HTTPException(
            status_code=503,
            detail=f"High consumer lag: {lag_info['total_lag']}"
        )
    
    return {"status": "healthy", "lag": lag_info}
```

### Celery Monitoring

```python
# src/app/shared/messaging/monitoring.py

from celery.events import EventReceiver
from prometheus_client import Counter, Histogram

# Metrics
task_started = Counter("celery_task_started_total", "Tasks started", ["task_name"])
task_succeeded = Counter("celery_task_succeeded_total", "Tasks succeeded", ["task_name"])
task_failed = Counter("celery_task_failed_total", "Tasks failed", ["task_name"])
task_duration = Histogram("celery_task_duration_seconds", "Task duration", ["task_name"])

def monitor_celery_events(app: Celery):
    """Monitor Celery task events."""
    
    def on_task_started(event):
        task_started.labels(task_name=event["name"]).inc()
    
    def on_task_succeeded(event):
        task_succeeded.labels(task_name=event["name"]).inc()
        duration = event["runtime"]
        task_duration.labels(task_name=event["name"]).observe(duration)
    
    def on_task_failed(event):
        task_failed.labels(task_name=event["name"]).inc()
    
    # Connect event handlers
    app.events.Receiver(
        connection=app.connection()
    ).capture(
        on_task_started=on_task_started,
        on_task_succeeded=on_task_succeeded,
        on_task_failed=on_task_failed
    )
```

---

## Error Handling & Resilience

### Circuit Breaker Pattern

```python
# src/app/shared/messaging/circuit_breaker.py

from pybreaker import CircuitBreaker

kafka_breaker = CircuitBreaker(
    fail_max=5,
    reset_timeout=60,
    listeners=[KafkaCircuitBreakerListener()]
)

async def publish_with_breaker(topic: str, message: dict):
    """Publish with circuit breaker protection."""
    
    @kafka_breaker
    async def _publish():
        producer = await get_kafka_producer()
        await producer.send_and_wait(topic, message)
    
    try:
        await _publish()
    except CircuitBreakerError:
        logger.error("kafka_circuit_open; failing fast")
        raise MessageQueueUnavailableError("Kafka temporarily unavailable")
```

### Dead Letter Queues

```python
# src/app/modules/orders/tasks.py

@celery_app.task(bind=True, max_retries=0)  # No retries
def dead_letter_handler(self, original_task: str, args: list, kwargs: dict, error: str):
    """Handle permanently failed tasks."""
    logger.error(
        "task_permanently_failed",
        original_task=original_task,
        args=args,
        kwargs=kwargs,
        error=error
    )
    
    # Store in dead letter table for manual inspection
    dead_letter = DeadLetterTask(
        original_task=original_task,
        args=json.dumps(args),
        kwargs=json.dumps(kwargs),
        error=error,
        created_at=datetime.utcnow()
    )
    session.add(dead_letter)
    session.commit()
```

---

## Performance Tuning

### Producer Configuration

```python
# src/app/shared/messaging/kafka_producer.py

producer_config = {
    "bootstrap.servers": "redpanda:29092",
    "acks": "all",                    # Wait for all replicas
    "retries": 3,
    "retry.backoff.ms": 100,
    "linger.ms": 5,                   # Batch messages
    "batch.size": 16384,              # 16KB batch size
    "compression.type": "snappy",     # Compress batches
    "max.in.flight.requests.per.connection": 5,
}
```

### Consumer Configuration

```python
consumer_config = {
    "bootstrap.servers": "redpanda:29092",
    "group.id": "tracking-ingest",
    "auto.offset.reset": "earliest",
    "enable.auto.commit": True,
    "auto.commit.interval.ms": 5000,
    "max.poll.records": 100,
    "session.timeout.ms": 30000,
    "heartbeat.interval.ms": 3000,
    "fetch.min.bytes": 1024,          # Wait for data
    "fetch.max.wait.ms": 500,
}
```

### Celery Worker Scaling

```bash
# Run workers with concurrency control
celery -A src.app.shared.messaging.celery_app worker \
    --loglevel=info \
    --concurrency=4 \
    --pool=prefork \
    --hostname=orders@%h

# Scale by queue
celery -A src.app.shared.messaging.celery_app worker \
    -Q orders \
    --concurrency=2

celery -A src.app.shared.messaging.celery_app worker \
    -Q notifications \
    --concurrency=1
```

---

## Testing Message Queues

### Unit Tests

```python
# tests/unit/test_kafka_producer.py

@pytest.mark.asyncio
async def test_gps_event_publish(mocker):
    """Test GPS event publishing."""
    mock_producer = mocker.AsyncMock()
    mocker.patch("get_kafka_producer", return_value=mock_producer)
    
    event = GPSLocationEvent(
        driver_id="driver_1",
        lat=19.0760,
        lng=72.8777,
        timestamp=datetime.utcnow()
    )
    
    await publish_gps_event(event)
    
    mock_producer.send_and_wait.assert_called_once()
    call_args = mock_producer.send_and_wait.call_args
    assert call_args[0][0] == "driver.location.v1"  # Topic
    assert call_args[0][1]["driver_id"] == "driver_1"
```

### Integration Tests

```python
# tests/integration/test_kafka_flow.py

@pytest.mark.integration
async def test_gps_ingest_to_redis(docker_compose):
    """E2E: GPS event → Kafka → Consumer → Redis."""
    
    # Produce event
    producer = AIOKafkaProducer(bootstrap_servers=["redpanda:29092"])
    await producer.start()
    
    event = {
        "driver_id": "driver_1",
        "lat": 19.0760,
        "lng": 72.8777,
        "timestamp": datetime.utcnow().isoformat()
    }
    
    await producer.send_and_wait("driver.location.v1", event)
    await producer.stop()
    
    # Wait for consumer
    await asyncio.sleep(2)
    
    # Verify Redis
    redis = await aioredis.create_redis_pool("redis://redis:6379")
    location = await redis.get("driver:driver_1:location")
    assert location is not None
    
    location_data = json.loads(location)
    assert location_data["lat"] == 19.0760
    assert location_data["lng"] == 72.8777
```

---

**Kafka Commands**:
```bash
# Topic management
kafka-topics --bootstrap-server localhost:9092 --create --topic driver.location.v1 --partitions 6 --replication-factor 1

# Consumer groups
kafka-consumer-groups --bootstrap-server localhost:9092 --describe --group tracking-ingest

# Message inspection
kafka-console-consumer --bootstrap-server localhost:9092 --topic driver.location.v1 --from-beginning
```

**Celery Commands**:
```bash
# Start worker
celery -A src.app.shared.messaging.celery_app worker --loglevel=info

# Monitor tasks
celery -A src.app.shared.messaging.celery_app inspect active

# View results
celery -A src.app.shared.messaging.celery_app result <task-id>
```

