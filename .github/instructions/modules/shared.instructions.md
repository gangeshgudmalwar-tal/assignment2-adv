# Shared Module Guidelines

**Scope**: Database, cache, messaging, observability utilities  
**Applies to**: `src/app/shared/` directory and related files  
**Dependencies**: None (foundational module)  
**Last Updated**: 2025-12-30

---

## Purpose & Responsibilities

### Core Responsibilities
- Database connection pooling and session management
- Redis client configuration and cache utilities
- Message queue setup (RabbitMQ/Celery)
- Structured logging and metrics collection
- Request ID propagation and rate limiting
- Common database models and migrations

### Boundaries
- **Owns**: Infrastructure clients, observability tools, base models
- **Collaborates with**: All modules (provides shared services)
- **Does not handle**: Business logic or domain-specific operations

---

## Database Layer

### Connection Engine

```python
# src/app/shared/database/engine.py

import os
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.pool import QueuePool
from typing import AsyncGenerator

class DatabaseEngine:
    """Database connection management."""
    
    def __init__(self, database_url: str = None):
        self.database_url = database_url or os.environ["DATABASE_URL"]
        
        self.engine = create_async_engine(
            self.database_url,
            poolclass=QueuePool,
            pool_size=10,           # Minimum connections
            max_overflow=40,        # Maximum extra connections
            pool_timeout=30,        # Connection timeout
            pool_recycle=3600,      # Recycle after 1 hour
            echo=False,             # Disable SQL logging in production
            connect_args={
                "server_settings": {
                    "application_name": "swifteats_api"
                }
            }
        )
    
    async def get_session(self) -> AsyncGenerator[AsyncSession, None]:
        """
        Get database session for dependency injection.
        
        Usage in FastAPI:
        async def get_db_session(session: AsyncSession = Depends(get_session))
        """
        async with AsyncSession(self.engine, expire_on_commit=False) as session:
            yield session
    
    async def health_check(self) -> bool:
        """Check database connectivity."""
        try:
            async with self.engine.begin() as conn:
                await conn.execute("SELECT 1")
            return True
        except Exception:
            return False
    
    async def close(self):
        """Close database connections."""
        await self.engine.dispose()
```

### Base Models

```python
# src/app/shared/database/models.py

from sqlalchemy import Column, BigInteger, DateTime, func, text
from sqlalchemy.orm import declarative_base

Base = declarative_base()

class BaseModel(Base):
    """Base model with common audit fields."""
    
    __abstract__ = True
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    created_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        onupdate=func.now(),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP")
    )
```

### Migration Configuration

```python
# src/app/shared/database/migrations/env.py

from logging.config import fileConfig
from sqlalchemy import engine_from_config, pool
from alembic import context

# Import all models for autogeneration
from ..models import Base

config = context.config
fileConfig(config.config_file_name)

def run_migrations_offline():
    """Run migrations in 'offline' mode."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=Base.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    
    with context.begin_transaction():
        context.run_migrations()

def run_migrations_online():
    """Run migrations in 'online' mode."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata
        )
        
        with context.begin_transaction():
            context.run_migrations()
```

---

## Redis Cache Layer

### Redis Client

```python
# src/app/shared/cache/redis_client.py

import os
import aioredis
from typing import Optional, Any, Dict
import json

class RedisClient:
    """Redis client with connection pooling."""
    
    def __init__(self, redis_url: str = None):
        self.redis_url = redis_url or os.environ["REDIS_URL"]
        self._client: Optional[aioredis.Redis] = None
    
    async def get_client(self) -> aioredis.Redis:
        """Get Redis client instance."""
        if self._client is None:
            self._client = await aioredis.from_url(
                self.redis_url,
                encoding="utf8",
                decode_responses=True,
                socket_connect_timeout=5,
                socket_keepalive=True,
                health_check_interval=30,
                retry_on_timeout=True,
                max_connections=20
            )
        return self._client
    
    async def close(self):
        """Close Redis connection."""
        if self._client:
            await self._client.close()
            self._client = None
    
    async def health_check(self) -> bool:
        """Check Redis connectivity."""
        try:
            client = await self.get_client()
            await client.ping()
            return True
        except Exception:
            return False
```

### Cache Utilities

```python
# src/app/shared/cache/cache_utils.py

import json
import logging
from typing import Any, Optional, Dict

logger = logging.getLogger(__name__)

class CacheUtils:
    """Utilities for Redis caching operations."""
    
    @staticmethod
    async def get_json(redis: aioredis.Redis, key: str) -> Optional[Dict[str, Any]]:
        """
        Get JSON value from cache.
        
        Args:
            redis: Redis client
            key: Cache key
        
        Returns:
            Parsed JSON dict or None if key doesn't exist
        """
        try:
            value = await redis.get(key)
            return json.loads(value) if value else None
        except Exception as e:
            logger.error("cache_get_error", key=key, error=str(e))
            return None
    
    @staticmethod
    async def set_json(
        redis: aioredis.Redis,
        key: str,
        value: Dict[str, Any],
        ttl_seconds: int = 3600
    ) -> bool:
        """
        Set JSON value in cache with TTL.
        
        Args:
            redis: Redis client
            key: Cache key
            value: Dict to serialize as JSON
            ttl_seconds: Time to live in seconds
        
        Returns:
            True if successful
        """
        try:
            json_value = json.dumps(value)
            return await redis.set(key, json_value, ex=ttl_seconds)
        except Exception as e:
            logger.error("cache_set_error", key=key, error=str(e))
            return False
    
    @staticmethod
    async def delete_keys(redis: aioredis.Redis, *keys: str) -> int:
        """
        Delete multiple keys from cache.
        
        Args:
            redis: Redis client
            *keys: Keys to delete
        
        Returns:
            Number of keys deleted
        """
        try:
            return await redis.delete(*keys)
        except Exception as e:
            logger.error("cache_delete_error", keys=keys, error=str(e))
            return 0
    
    @staticmethod
    async def invalidate_pattern(redis: aioredis.Redis, pattern: str) -> int:
        """
        Delete all keys matching pattern.
        
        WARNING: Use sparingly as this scans all keys.
        
        Args:
            redis: Redis client
            pattern: Glob pattern (e.g., "menu:*")
        
        Returns:
            Number of keys deleted
        """
        try:
            cursor = "0"
            deleted_count = 0
            
            while True:
                cursor, keys = await redis.scan(cursor, match=pattern)
                if keys:
                    deleted_count += await redis.delete(*keys)
                if cursor == "0":
                    break
            
            logger.info("cache_invalidate_pattern", pattern=pattern, deleted=deleted_count)
            return deleted_count
            
        except Exception as e:
            logger.error("cache_invalidate_error", pattern=pattern, error=str(e))
            return 0
```

---

## Message Queue Layer

### Celery Configuration

```python
# src/app/shared/messaging/celery_config.py

import os
from celery import Celery
from kombu import Exchange, Queue

class CeleryConfig:
    """Celery configuration for message queuing."""
    
    def __init__(self):
        self.rabbitmq_url = os.environ["RABBITMQ_URL"]
        self.redis_url = os.environ["REDIS_URL"]
        
        self.app = Celery(
            "swifteats",
            broker=self.rabbitmq_url,
            backend=f"{self.redis_url}/1"  # Results in Redis DB 1
        )
        
        self.app.conf.update(
            # Serialization
            task_serializer="json",
            accept_content=["json"],
            result_serializer="json",
            
            # Timezone
            timezone="UTC",
            enable_utc=True,
            
            # Task execution
            task_track_started=True,
            task_time_limit=600,      # Hard timeout: 10 minutes
            task_soft_time_limit=540, # Soft timeout: 9 minutes
            
            # Default queue
            task_default_queue="orders",
            task_default_exchange=Exchange("orders", type="direct"),
            
            # Queue definitions
            task_queues=(
                Queue("orders", routing_key="orders"),
                Queue("notifications", routing_key="notifications"),
                Queue("tracking", routing_key="tracking"),
            ),
            
            # Retry policy
            task_default_retry_delay=60,
            task_max_retries=3,
            
            # Worker settings
            worker_prefetch_multiplier=1,  # Fair queuing
            worker_max_tasks_per_child=1000,  # Restart worker after tasks
        )
    
    def get_app(self) -> Celery:
        """Get configured Celery app."""
        return self.app
```

### Task Base Class

```python
# src/app/shared/messaging/tasks.py

import logging
from typing import Any, Dict
from .celery_config import CeleryConfig

logger = logging.getLogger(__name__)

celery_app = CeleryConfig().get_app()

class BaseTask(celery_app.Task):
    """Base class for all Celery tasks."""
    
    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """Handle task failure."""
        logger.error(
            "task_failed",
            task_id=task_id,
            task_name=self.name,
            exception=str(exc),
            args=args,
            kwargs=kwargs
        )
    
    def on_success(self, retval, task_id, args, kwargs):
        """Handle task success."""
        logger.info(
            "task_success",
            task_id=task_id,
            task_name=self.name,
            result=retval
        )
    
    def on_retry(self, exc, task_id, args, kwargs, einfo):
        """Handle task retry."""
        logger.warning(
            "task_retry",
            task_id=task_id,
            task_name=self.name,
            retry_number=self.request.retries,
            exception=str(exc)
        )

# Task decorator
def shared_task(*args, **kwargs):
    """Decorator for shared tasks."""
    kwargs.setdefault('bind', True)
    kwargs.setdefault('max_retries', 3)
    return celery_app.task(*args, base=BaseTask, **kwargs)
```

---

## Observability Layer

### Structured Logging

```python
# src/app/shared/observability/logging.py

import structlog
import logging
from typing import Dict, Any

class StructuredLogger:
    """Structured logging configuration."""
    
    @staticmethod
    def configure():
        """Configure structlog for JSON logging."""
        
        shared_processors = [
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.processors.JSONRenderer()
        ]
        
        structlog.configure(
            processors=shared_processors,
            context_class=dict,
            logger_factory=structlog.stdlib.LoggerFactory(),
            cache_logger_on_first_use=True,
        )
    
    @staticmethod
    def get_logger(name: str = __name__) -> logging.Logger:
        """Get configured logger."""
        return structlog.get_logger(name)

# Global logger instance
logger = StructuredLogger.get_logger("swifteats.shared")
```

### Metrics Collection

```python
# src/app/shared/observability/metrics.py

from prometheus_client import Counter, Histogram, Gauge, Summary

class MetricsCollector:
    """Prometheus metrics collection."""
    
    def __init__(self):
        # HTTP metrics
        self.http_requests_total = Counter(
            "http_requests_total",
            "Total HTTP requests",
            ["method", "path", "status"]
        )
        
        self.http_request_duration = Histogram(
            "http_request_duration_seconds",
            "HTTP request latency",
            ["path"],
            buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 2.0]
        )
        
        # Database metrics
        self.db_connections_active = Gauge(
            "db_connections_active",
            "Number of active database connections"
        )
        
        self.db_query_duration = Histogram(
            "db_query_duration_seconds",
            "Database query latency",
            ["query_type"],
            buckets=[0.001, 0.005, 0.01, 0.05, 0.1, 0.5]
        )
        
        # Cache metrics
        self.cache_hits_total = Counter(
            "cache_hits_total",
            "Total cache hits",
            ["cache_type"]
        )
        
        self.cache_misses_total = Counter(
            "cache_misses_total",
            "Total cache misses",
            ["cache_type"]
        )
        
        # Queue metrics
        self.queue_messages_processed = Counter(
            "queue_messages_processed_total",
            "Total messages processed from queue",
            ["queue_name"]
        )
        
        self.queue_processing_duration = Histogram(
            "queue_processing_duration_seconds",
            "Message processing latency",
            ["queue_name"],
            buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 5.0]
        )
        
        # GPS tracking metrics
        self.gps_events_processed = Counter(
            "gps_events_processed_total",
            "Total GPS events processed"
        )
        
        # Business metrics
        self.orders_placed_total = Counter(
            "orders_placed_total",
            "Total orders placed"
        )
        
        self.payments_processed_total = Counter(
            "payments_processed_total",
            "Total payments processed",
            ["status"]
        )

# Global metrics instance
metrics = MetricsCollector()
```

### Request Context

```python
# src/app/shared/observability/request_context.py

import uuid
from contextvars import ContextVar
from typing import Optional

# Context variables for request-scoped data
request_id_var: ContextVar[Optional[str]] = ContextVar('request_id', default=None)
user_id_var: ContextVar[Optional[str]] = ContextVar('user_id', default=None)

class RequestContext:
    """Request context management."""
    
    @staticmethod
    def set_request_id(request_id: Optional[str] = None) -> str:
        """Set request ID in context."""
        if request_id is None:
            request_id = f"req_{uuid.uuid4().hex[:16]}"
        request_id_var.set(request_id)
        return request_id
    
    @staticmethod
    def get_request_id() -> Optional[str]:
        """Get current request ID."""
        return request_id_var.get()
    
    @staticmethod
    def set_user_id(user_id: str):
        """Set user ID in context."""
        user_id_var.set(user_id)
    
    @staticmethod
    def get_user_id() -> Optional[str]:
        """Get current user ID."""
        return user_id_var.get()
    
    @staticmethod
    def clear():
        """Clear all context variables."""
        request_id_var.set(None)
        user_id_var.set(None)
```

---

## Middleware

### Request ID Middleware

```python
# src/app/shared/middleware/request_id.py

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from ..observability.request_context import RequestContext
from ..observability.logging import logger

class RequestIDMiddleware(BaseHTTPMiddleware):
    """Middleware to add request ID to all requests."""
    
    async def dispatch(self, request: Request, call_next) -> Response:
        # Get or generate request ID
        request_id = request.headers.get("X-Request-Id") or RequestContext.set_request_id()
        
        # Set in context for logging
        RequestContext.set_request_id(request_id)
        
        # Log request start
        logger.info(
            "request_start",
            method=request.method,
            url=str(request.url),
            headers=dict(request.headers)
        )
        
        # Process request
        response = await call_next(request)
        
        # Add request ID to response
        response.headers["X-Request-Id"] = request_id
        
        # Log request end
        logger.info(
            "request_end",
            status_code=response.status_code,
            duration_ms=getattr(response, 'duration_ms', 0)
        )
        
        return response
```

### Rate Limiting Middleware

```python
# src/app/shared/middleware/rate_limiting.py

from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
import time

from ..cache.redis_client import RedisClient

class RateLimitingMiddleware(BaseHTTPMiddleware):
    """Rate limiting middleware using Redis."""
    
    def __init__(self, app, redis_client: RedisClient):
        super().__init__(app)
        self.redis_client = redis_client
        
        # Rate limits
        self.user_limit_per_minute = 100
        self.ip_limit_per_minute = 1000
    
    async def dispatch(self, request: Request, call_next):
        redis = await self.redis_client.get_client()
        
        # Get identifiers
        user_id = getattr(request.state, 'user_id', None) or 'anonymous'
        client_ip = request.client.host
        
        current_time = int(time.time())
        window_start = current_time - 60  # 1 minute window
        
        # Check user limit
        user_key = f"ratelimit:user:{user_id}:{current_time // 60}"
        user_count = await redis.incr(user_key)
        if user_count == 1:
            await redis.expire(user_key, 120)  # Keep for 2 minutes
        
        if user_count > self.user_limit_per_minute:
            return JSONResponse(
                status_code=429,
                content={"error": "Too many requests from user"}
            )
        
        # Check IP limit
        ip_key = f"ratelimit:ip:{client_ip}:{current_time // 60}"
        ip_count = await redis.incr(ip_key)
        if ip_count == 1:
            await redis.expire(ip_key, 120)
        
        if ip_count > self.ip_limit_per_minute:
            return JSONResponse(
                status_code=429,
                content={"error": "Too many requests from IP"}
            )
        
        response = await call_next(request)
        return response
```

---

## Testing Infrastructure

### Test Fixtures

```python
# tests/conftest.py

import pytest
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from unittest.mock import AsyncMock

from ..src.app.shared.database.models import Base

@pytest.fixture
async def test_engine():
    """Create test database engine."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False
    )
    
    # Create tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield engine
    await engine.dispose()

@pytest.fixture
async def test_session(test_engine):
    """Provide test database session."""
    async with AsyncSession(test_engine, expire_on_commit=False) as session:
        yield session

@pytest.fixture
def mock_redis():
    """Mock Redis client."""
    return AsyncMock()

@pytest.fixture
def mock_celery():
    """Mock Celery app."""
    return AsyncMock()

@pytest.fixture
async def redis_client():
    """Real Redis client for integration tests."""
    client = RedisClient("redis://localhost:6379")
    yield client
    await client.close()
```

### Test Utilities

```python
# tests/test_utils.py

import json
from typing import Dict, Any

def load_json_fixture(filename: str) -> Dict[str, Any]:
    """Load JSON test fixture."""
    with open(f"tests/fixtures/{filename}", 'r') as f:
        return json.load(f)

def create_test_user(**overrides) -> Dict[str, Any]:
    """Create test user data."""
    user = {
        "id": "user_123",
        "email": "test@example.com",
        "role": "CUSTOMER",
        "is_active": True
    }
    user.update(overrides)
    return user

def create_test_order(**overrides) -> Dict[str, Any]:
    """Create test order data."""
    order = {
        "id": "order_123",
        "customer_id": "user_123",
        "restaurant_id": "rest_456",
        "status": "PENDING",
        "total_amount": 500.0
    }
    order.update(overrides)
    return order
```

---

## Code Review Checklist

- [ ] **Environment Variables**: Are all connection strings loaded from environment?
- [ ] **Connection Pooling**: Are pool sizes and timeouts configured appropriately?
- [ ] **Error Handling**: Are connection failures handled gracefully with retries?
- [ ] **Logging**: Are critical operations logged with request context?
- [ ] **Metrics**: Are key operations instrumented with appropriate metrics?
- [ ] **Security**: Are sensitive data masked in logs and no secrets exposed?
- [ ] **Testing**: Are shared utilities tested with both unit and integration tests?
- [ ] **Resource Cleanup**: Are connections properly closed and cleaned up?

---

## Performance Targets

- Database connection: <50ms pool acquisition
- Redis operation: <5ms for simple get/set
- Cache hit rate: >80% for menu data
- Request ID propagation: <1ms overhead
- Rate limiting check: <10ms

---

## File Structure

```
src/app/shared/
├── __init__.py
├── database/
│   ├── __init__.py
│   ├── engine.py           # Connection management
│   ├── models.py           # Base models
│   └── migrations/         # Alembic migrations
├── cache/
│   ├── __init__.py
│   ├── redis_client.py     # Redis connection
│   └── cache_utils.py      # Cache operations
├── messaging/
│   ├── __init__.py
│   ├── celery_config.py    # Celery setup
│   └── tasks.py            # Task definitions
├── observability/
│   ├── __init__.py
│   ├── logging.py          # Structured logging
│   ├── metrics.py          # Prometheus metrics
│   └── request_context.py  # Request context
├── middleware/
│   ├── __init__.py
│   ├── request_id.py       # Request ID middleware
│   └── rate_limiting.py    # Rate limiting
└── testing/
    ├── __init__.py
    ├── fixtures.py         # Test fixtures
    └── utils.py            # Test utilities
```

---

**Dependencies**: None (foundational infrastructure)  
**Performance Target**: <50ms infrastructure operations  
**Reliability Target**: Circuit breaker protection on all external services