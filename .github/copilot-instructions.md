# SwiftEats - Project-Specific Copilot Instructions

**Version:** 3.0 (Modular Instructions)  
**Last Updated:** 2025-12-30  
**Architecture:** Modular Monolith (Python 3.12+ / FastAPI)  
**Tech Stack:** PostgreSQL | Redis | RabbitMQ | Redpanda (Kafka) | Celery | SQLAlchemy 2.0 | Pydantic v2  

## Project Overview
SwiftEats is a **high-performance food delivery platform** backend system designed for Maharashtra, India. This is an MVP targeting:
- **500 orders/minute** peak capacity
- **10,000 concurrent drivers**
- **<200ms P99** response times for menu browsing
- **<3s** end-to-end order placement
- **<2s** GPS latency (driver to customer display)

## Core Architecture Principles

### Modular Monolith Approach (MVP)
- **Well-defined modules** with clear boundaries: Orders, Restaurants, Tracking, Payments, Users, Shared, Simulator
- **Shared PostgreSQL** with proper domain isolation via service layer boundaries
- **Async by default** for APIs and background workers
- **Designed for evolution** — clear seams to split into microservices later
- **Scales independently** — each module can be deployed/scaled separately

### Critical Performance Targets
```
Menu fetch: <200ms (P99)
Order placement: <3s end-to-end
GPS ingestion: 2,000 events/second
GPS latency: <2s from driver to customer display
Cache hit rate: >80% for menus
Peak throughput: 500 orders/minute
```

## Technology Stack & Patterns

### Required Infrastructure
- **Database**: PostgreSQL (ACID-compliant, supports Orders/Users/Restaurants/Menus)
- **Cache**: Redis (menu caching, restaurant status, session management, rate limiting)
- **Message Queue**: RabbitMQ for order workflow (reliability-focused)
- **Event Streaming**: Kafka for GPS location streaming (throughput-focused)
- **Real-time**: WebSockets or SSE for live tracking updates

### Data Flow Patterns

#### Order Placement Flow
```
Customer -> API -> Validation -> Payment (mocked) -> Queue -> Restaurant Notification -> Driver Assignment
```
- Use message queues for async order processing
- Implement idempotency keys for payment operations
- State machine for order status: PENDING → CONFIRMED → PREPARING → READY → PICKED_UP → DELIVERED

#### GPS Tracking Flow
```
Driver App (5s intervals) -> Kafka -> Processing -> Redis (latest location) -> WebSocket -> Customer App (<2s latency)
```
- Store latest location in Redis with TTL
- Archive to TimescaleDB/InfluxDB for analytics
- **Simulator requirement**: Generate 50 drivers × 10 events/sec load

## Critical Implementation Requirements

### Resilience Patterns (Non-negotiable)
1. **Circuit Breakers**: All external dependencies (payment gateway, notifications)
2. **Retry Logic**: Exponential backoff for transient failures
3. **Graceful Degradation**: Order placement works even if tracking is down
4. **Timeouts**: Every external call has explicit timeout (default: 5s)
5. **Health Checks**: Expose `/health` and `/ready` endpoints on all services

### Caching Strategy
- **Menu Data**: Cache entire restaurant menus in Redis (TTL: 1 hour)
- **Restaurant Status**: Cache open/closed status (TTL: 5 minutes)
- **Invalidation**: Event-driven cache invalidation when restaurants update menus
- **Cache-aside pattern**: Application manages cache reads/writes

### Security Baseline
- JWT-based authentication with role-based access (Customer/Restaurant/Driver)
- Bcrypt password hashing (cost factor: 12)
- Rate limiting: 100 req/min per user, 1000 req/min per IP
- Input validation on all endpoints (prevent SQL injection, XSS)
- Parameterized queries only - never string concatenation

## API Design Standards

### RESTful Conventions
```
GET    /api/v1/restaurants          # List with pagination
GET    /api/v1/restaurants/:id/menu # Menu details (cached)
POST   /api/v1/orders                # Place order (idempotent)
GET    /api/v1/orders/:id/track      # WebSocket upgrade
PATCH  /api/v1/orders/:id/status     # Restaurant/Driver updates
```

### Error Response Format
```json
{
  "error": {
    "code": "RESTAURANT_CLOSED",
    "message": "Restaurant is currently closed",
    "details": {"restaurant_id": "123", "opens_at": "18:00"},
    "request_id": "req_xyz789"
  }
}
```

### Pagination Pattern
Use **cursor-based pagination** for scalability:
```
GET /api/v1/orders?cursor=eyJpZCI6MTIzfQ&limit=20
Response: { "data": [...], "next_cursor": "eyJpZCI6MTQzfQ", "has_more": true }
```

## Database Patterns

### Order Status State Machine
Enforce valid state transitions at application layer:
```
PENDING → CONFIRMED → PREPARING → READY → PICKED_UP → DELIVERED
                    ↘ CANCELLED (only before PREPARING)
```

### Index Strategy
- Primary keys: Auto-increment integers
- Add indexes: `orders(customer_id, created_at)`, `driver_location(driver_id, timestamp)`
- Partial index: `restaurants(availability) WHERE is_open = true`
- Use EXPLAIN ANALYZE to verify <50ms query times

### Connection Pooling
- Configure connection pool (e.g., pg-pool): min=10, max=50
- Use read replicas for restaurant/menu queries (if scaling needed)

## Testing Requirements

### Unit Tests (>80% coverage)
- Test business logic in isolation
- Mock external dependencies (database, Redis, message queues)
- Focus on edge cases: payment failures, unavailable drivers, out-of-stock items

### Integration Tests
Critical flows to cover:
1. End-to-end order placement (happy path + payment failure)
2. GPS location ingestion → customer display pipeline
3. Restaurant menu updates → cache invalidation
4. Driver assignment algorithm (nearest available driver)

### Load Testing
- Simulate **500 orders/minute** using k6 or Apache JMeter
- GPS simulator: **50 drivers × 10 events/sec** sustained load
- Monitor P99 latencies during test runs

## Observability

### Structured Logging (JSON format)
```json
{
  "timestamp": "2025-12-30T10:15:30Z",
  "level": "info",
  "request_id": "req_xyz789",
  "user_id": "customer_123",
  "event": "order_placed",
  "order_id": "order_456",
  "duration_ms": 245
}
```

### Metrics to Expose (Prometheus format)
- `http_requests_total{method, path, status}`
- `order_placement_duration_seconds{quantile}`
- `gps_events_processed_total`
- `cache_hits_total{cache_type}`
- `database_query_duration_seconds{query_type, quantile}`

### Distributed Tracing
- Attach unique `request_id` to every request
- Pass through headers for cross-service correlation
- Log at entry/exit of every major function

## Development Workflow

### Local Setup (Docker Compose)
```yaml
services:
  app: # Your application
  postgres: # Primary database
  redis: # Caching layer
  rabbitmq: # Order queue
  kafka: # GPS streaming
  simulator: # GPS data generator
```

### Environment Configuration
Use environment variables for all config:
```
DATABASE_URL=postgresql://...
REDIS_URL=redis://...
RABBITMQ_URL=amqp://...
KAFKA_BROKERS=localhost:9092
JWT_SECRET=<random-secret>
PAYMENT_GATEWAY_URL=http://mock-payment:8080
```

### Code Organization
```
src/
├── modules/
│   ├── orders/       # Order placement, status management
│   ├── restaurants/  # Menu, availability, restaurant management
│   ├── tracking/     # GPS ingestion, real-time location
│   ├── payments/     # Payment processing (mocked)
│   ├── users/        # Auth, profiles (Customer/Restaurant/Driver)
│   └── shared/       # Common database, cache, messaging utilities
├── simulator/        # GPS data generator (50 drivers, 10 events/sec)
└── main.py           # Application entry point
```

## Module-Specific Instructions

### Core Modules
- **[Orders](.github/instructions/modules/orders.instructions.md)**: Order placement, state machine, idempotency
- **[Restaurants](.github/instructions/modules/restaurants.instructions.md)**: Menu caching, versioning, availability
- **[Tracking](.github/instructions/modules/tracking.instructions.md)**: GPS ingestion, Redis storage, SSE fanout
- **[Payments](.github/instructions/modules/payments.instructions.md)**: Mock payment gateway, circuit breaker, retry logic
- **[Users](.github/instructions/modules/users.instructions.md)**: Authentication, JWT, RBAC, password management
- **[Shared](.github/instructions/modules/shared.instructions.md)**: Database pooling, Redis helpers, structured logging
- **[API Designer](.github/instructions/modules/api-designer.instructions.md)**: REST conventions, pagination, error handling

### Testing & Infrastructure
- **[Simulator](.github/instructions/modules/simulator.instructions.md)**: GPS load generation, driver behavior simulation

## File-Type Guidelines

### Code Files
- **[Python](.github/instructions/file-types/python.instructions.md)**: Async patterns, type hints, timeouts, SQLAlchemy usage
- **[Tests](.github/instructions/file-types/tests.instructions.md)**: Unit test structure, mocking, coverage targets
- **[Migrations](.github/instructions/file-types/migrations.instructions.md)**: Schema changes, indexing, rollback scripts
- **[Dockerfile](.github/instructions/file-types/dockerfile.instructions.md)**: Multi-stage builds, security, optimization
- **[YAML](.github/instructions/file-types/yaml.instructions.md)**: Configuration files, validation, formatting
- **[OpenAPI](.github/instructions/file-types/openapi.instructions.md)**: API specifications, validation, documentation
- **[Kafka/Celery](.github/instructions/file-types/kafka-celery.instructions.md)**: Message queues, consumer groups, retry policies
- **[SQL](.github/instructions/file-types/sql.instructions.md)**: Query optimization, formatting, security
- **[Scripts](.github/instructions/file-types/scripts.instructions.md)**: Automation scripts, error handling, logging

## Specific Implementation Notes

### GPS Simulator Requirements
- Generate realistic lat/lng coordinates within Maharashtra
- Emit events every 5 seconds per driver (configurable)
- Simulate movement patterns (not static locations)
- Command: `python -m simulator.cli --drivers=50 --interval=5000`

### Payment Gateway Mock
- Simulate 90% success rate
- Artificial 500ms-2s latency
- Return success/failure with transaction ID
- Support retry logic testing (idempotency)

### Driver Assignment Algorithm
Priority factors:
1. Driver proximity to restaurant (<5km preferred)
2. Driver availability status (not on active delivery)
3. Driver current load (prefer drivers with 0 active orders)
4. Fallback: Expand radius if no drivers within 5km

## Out of Scope for MVP
- ❌ Machine learning recommendations
- ❌ Multi-language support (English only)
- ❌ Advanced analytics dashboards (basic metrics only)
- ❌ In-app chat features
- ❌ Dynamic pricing/surge pricing
- ❌ Cloud deployment (local Docker Compose only)

## Delivery Checklist
- [ ] docker-compose.yml with all services
- [ ] API documentation (OpenAPI spec or Postman collection)
- [ ] README.md with setup instructions
- [ ] Unit tests (>80% coverage)
- [ ] Load test scripts (500 orders/min)
- [ ] GPS simulator (50 drivers, 10 events/sec)
- [ ] Health check endpoints
- [ ] Structured logging implementation

## Quick Reference Commands
```bash
# Local development
docker-compose up -d
python -m uvicorn main:app --reload

# Testing
pytest --cov=src --cov-report=html
pytest tests/ -k "load"  # Load testing
python -m simulator.cli --drivers=50 --interval=5000

# Database
alembic upgrade head  # Run migrations
python scripts/seed.py  # Seed test data

# Monitoring
docker-compose logs -f app
curl http://localhost:8080/health
```

## Key Constraints to Remember
1. **Local environment only** - no cloud services
2. **Simulated load** - 50 drivers in test vs 10,000 in production
3. **Mocked payments** - no real payment gateway integration
4. **Target deadline** - Q1 2026 MVP launch
5. **Geographic scope** - Maharashtra only (Mumbai, Pune, Nagpur, Nashik, Aurangabad)

---

When implementing features, prioritize **reliability over features** and **performance optimization** from the start. The system must handle peak loads gracefully and never lose order data.
