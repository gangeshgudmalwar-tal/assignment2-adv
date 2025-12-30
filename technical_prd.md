# Technical PRD — SwiftEats Backend (Python MVP)

**Document Owner:** Lead Engineer  
**Date:** 2025-12-30  
**Status:** Draft (Implementation-Ready)  
**Source PRD:** `PRD.md`  

---

## 1) Purpose
This Technical PRD turns the product requirements in `PRD.md` into an implementable backend plan optimized for:
- **Fast MVP delivery** (minimum operational overhead)
- **Performance targets** (menu P99 <200ms, order placement <3s)
- **Reliability** (orders never lost; graceful degradation)
- **Future evolution** (modular monolith → microservices if needed)

---

## 2) Scope (MVP)
### In scope
- REST API (v1): Restaurants, Menus, Orders, Users/Auth
- Order workflow with async processing (RabbitMQ)
- GPS ingestion + live tracking fanout (Kafka + Redis + WebSocket/SSE)
- Redis cache for menu and restaurant status
- PostgreSQL as system-of-record
- Health/ready endpoints + baseline metrics/logging
- Local dev via Docker Compose

### Out of scope (explicit)
Aligned with `PRD.md` “Out of Scope” section, including: chat, ML, surge pricing, multi-region, advanced dashboards.

---

## 3) Architecture Decision (Why)
### 3.1 Modular Monolith (MVP)
We will implement a **single Python service** with strict internal module boundaries:
- Faster development, simpler debugging/deploy
- Shared DB transactions for order durability
- Clear seams to split later (module APIs/events)

### 3.2 Async by Default Where It Matters
- **HTTP APIs** for read/write operations (FastAPI)
- **Async workflows** for order processing and notifications (Celery + RabbitMQ)
- **Streaming pipeline** for GPS (Kafka/Redpanda + consumer)

This matches the PRD’s reliability + throughput goals without microservices overhead.

---

## 4) Technology Stack (Python MVP)
### 4.1 Runtime & Framework
- **Python:** 3.12+
- **API Framework:** **FastAPI** (async-first, excellent DX, OpenAPI built-in)
- **Validation/DTOs:** **Pydantic v2**
- **ASGI Server:** **uvicorn** (or `gunicorn` + uvicorn workers for prod-like runs)

### 4.2 Data Layer
- **PostgreSQL** (system-of-record)
- **ORM:** **SQLAlchemy 2.0** (typed models, mature ecosystem)
- **Migrations:** **Alembic**
- **Driver:** `asyncpg`

### 4.3 Cache / Rate Limiting
- **Redis**
- Client: `redis` (redis-py) with asyncio support
- Rate limiting: implement via Redis counters (middleware)

### 4.4 Messaging (Orders)
- **RabbitMQ**
- **Task queue:** **Celery**
  - Rationale: fastest path to reliable background processing, retries, visibility.

### 4.5 Streaming (GPS)
- **Kafka** (local replacement acceptable: **Redpanda**)
- Client: `aiokafka` (or `confluent-kafka` if we prefer C-backed perf)

### 4.6 Real-time Delivery Tracking
- Prefer **Server-Sent Events (SSE)** for MVP simplicity (customer tracking updates)
- Keep WebSockets as an option if bidirectional communication becomes necessary.

### 4.7 Resilience, Observability, Security
- Retries: `tenacity`
- Circuit breaker: `pybreaker` (or simple in-house breaker wrapper)
- HTTP client (if needed): `httpx` with explicit timeouts
- Logging: `structlog` (JSON)
- Metrics: `prometheus-client`
- Tracing (optional MVP+): OpenTelemetry SDK
- Auth: `PyJWT` + `passlib[bcrypt]`

---

## 5) High-Level Module Boundaries
Target code layout (single service, modular packages):
```
src/
  app/
    main.py                 # FastAPI app wiring
    config.py               # env config (pydantic-settings)
    api/v1/                 # routers
    middleware/             # auth, rate limit, request-id, logging

    modules/
      users/                # auth, roles, profiles
      restaurants/          # restaurant, hours, menu
      orders/               # order placement, status machine
      payments/             # mocked gateway + idempotency
      tracking/             # gps ingest, live updates

    shared/
      db/                   # session/engine, base models, migrations
      cache/                # redis client + cache helpers
      messaging/            # rabbitmq/celery tasks
      streaming/            # kafka consumers/producers
      observability/        # logging, metrics, tracing

  simulator/                # gps generator (50 drivers, load modes)
```

Module contracts:
- Each module exposes a small **service layer** (business logic) and **router layer** (HTTP).
- Cross-module calls happen through service interfaces, not direct table pokes.

---

## 6) Key Data Flows
### 6.1 Order Placement Flow (PRD-aligned)
```
Customer -> POST /orders
  -> validate (restaurant open, items available)
  -> create Order (PENDING) + OrderItems + PaymentAttempt (idempotent)
  -> enqueue async job: process_payment_and_confirm(order_id)

Worker:
  -> mocked payment gateway (latency + failure simulation)
  -> on success: CONFIRMED + enqueue notify_restaurant(order_id)
  -> enqueue assign_driver(order_id)
```

Durability rule:
- **Order record is committed to Postgres before any async work** is triggered.

### 6.2 GPS Tracking Flow
```
Driver -> GPS event -> Kafka topic (driver_location)
Consumer:
  -> validate + normalize
  -> write latest location to Redis (TTL)
  -> fan-out to subscribers (SSE/WebSocket)
```

Latency rule:
- Cache latest location in Redis; customer reads should not hit Postgres.

---

## 7) Core Data Model (MVP)
### 7.1 Tables (minimum)
- `users` (role: CUSTOMER/RESTAURANT/DRIVER)
- `restaurants` (location, is_open)
- `menus`, `menu_items` (availability/out-of-stock)
- `orders`, `order_items`
- `payments` (attempts, status, idempotency_key, transaction_id)
- `deliveries` (order_id, driver_id, pickup/dropoff)
- `driver_locations_latest` (optional in Postgres; primary store is Redis)

### 7.2 Indices (PRD performance)
- `orders(customer_id, created_at DESC)`
- `orders(status, created_at DESC)`
- `menu_items(restaurant_id)`
- `payments(idempotency_key)` unique

---

## 8) API Surface (v1)
### 8.1 Conventions
- Versioned paths: `/api/v1/...`
- Cursor pagination for lists
- Consistent error format (from PRD):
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

### 8.2 Minimum Endpoints
- `GET /api/v1/restaurants?cursor=&limit=`
- `GET /api/v1/restaurants/{id}/menu` (cache-aside)
- `POST /api/v1/orders` (idempotent via header `Idempotency-Key`)
- `GET /api/v1/orders/{id}`
- `GET /api/v1/orders/{id}/track` (SSE or WebSocket upgrade)
- `POST /api/v1/auth/login` / `POST /api/v1/auth/register`

---

## 9) Caching Strategy (Redis)
- Menu cache key: `menu:{restaurant_id}:v{menu_version}` TTL 1h
- Restaurant status key: `restaurant:{id}:status` TTL 5m
- Latest driver location: `driver:{driver_id}:location` TTL 30–60s

Invalidation:
- Menu update increments `menu_version` (preferred) or deletes keys by pattern.

---

## 10) Resilience Rules (MVP)
- **Timeouts**: every external call has a hard timeout (default 5s)
- **Retries**: exponential backoff for transient failures (payments mock, broker)
- **Circuit breaker**: mock payment + notifications (if separate) must fail fast
- **Graceful degradation**: if tracking pipeline is down, order placement must still work

---

## 11) Security Baseline
- JWT auth for API (access token)
- RBAC roles: CUSTOMER / RESTAURANT / DRIVER / OPS
- Password hashing: bcrypt (cost 12)
- Rate limiting:
  - 100 req/min per user
  - 1000 req/min per IP
- Input validation via Pydantic; parameterized DB queries only

---

## 12) Observability (Minimum Viable)
- **Request ID**: generate/propagate `X-Request-Id`
- **Structured logs**: JSON with `event`, `request_id`, `user_id`, latency
- **Metrics** (Prometheus):
  - `http_requests_total{method,path,status}`
  - `http_request_duration_seconds{path}`
  - `cache_hits_total{type}` / `cache_misses_total{type}`
  - `gps_events_processed_total`

---

## 13) Local Development (Docker Compose)
Local stack must include:
- `app` (FastAPI)
- `postgres`
- `redis`
- `rabbitmq`
- `kafka` (or `redpanda`)
- `simulator` (gps load)

Environment variables (baseline from PRD):
- `DATABASE_URL=postgresql+asyncpg://...`
- `REDIS_URL=redis://...`
- `RABBITMQ_URL=amqp://...`
- `KAFKA_BROKERS=...`
- `JWT_SECRET=...`
- `PAYMENT_GATEWAY_URL=http://mock-payment:8080`

---

## 14) Testing Strategy
- Unit: pytest + pytest-asyncio; service layer tests with mocked integrations
- Integration: spin up Postgres/Redis/RabbitMQ/Kafka via Docker Compose
- Contract: validate OpenAPI schema remains stable
- Load:
  - Orders: 500/min (burst + sustained)
  - GPS: 50 drivers × 10 events/sec (simulator)

---

## 15) MVP Acceptance Criteria (Engineering)
- Menu fetch P99 <200ms (with Redis warm cache)
- Order placement API responds <3s end-to-end under target load
- GPS pipeline sustains 2,000 events/sec ingest in local test mode (scaled down simulator acceptable, but architecture must support it)
- Cache hit rate for menu >80% under browsing load
- `/health` and `/ready` available

---

## 16) Open Decisions (to finalize during implementation)
These are intentionally limited; MVP should not stall:
- SSE vs WebSockets default (recommend **SSE** first)
- Kafka vs Redpanda locally (recommend **Redpanda** for simpler local ops)
- Background worker deployment model (single worker container vs separate process)

---

## Complete Tech Stack Requirements & Docker Compose

This section codifies the concrete, versioned components and local Docker Compose stack used for the Python MVP. It provides exact images, ports, recommended environment variable names, minimal resources, and notes for production hardening.

### Component versions (recommended)
- PostgreSQL: 15+ (image: `postgres:15`)
- Redis: 7.x (image: `redis:7-alpine`)
- RabbitMQ: 3.11 with management UI (image: `rabbitmq:3.11-management`)
- Kafka (local): Redpanda recommended (image: `vectorized/redpanda:latest`) for zero-config local Kafka semantics
- Python app runtime: Python 3.12+
- FastAPI + Uvicorn as ASGI server
- Celery (broker=RabbitMQ) for async jobs
- aiokafka for Kafka ingestion consumers
- Prometheus + Grafana for metrics/visualization
- pgAdmin (optional) for DB management
- Mock payment service (simple HTTP endpoint to simulate latency/fails)
- Simulator container for GPS generator (50 drivers configurable)

### Resource and connection notes
- Postgres:
  - Expose port 5432 (local dev)
  - Persistent volume for data
  - Recommended pool: min=10, max=50 for production-like load tests
  - Recommended settings: shared_buffers=25% of RAM (adjust for dev)
- Redis:
  - Latest 7.x with AOF disabled for dev; enable persistence in long-running tests
  - Use as cache (menus / driver locations), TTLs: menu=1h, restaurant status=5m, driver location=30–60s
- RabbitMQ:
  - Enable management UI on 15672 for visibility
  - Use durable queues & persistent messages for order workflow
- Redpanda:
  - Default single-node cluster is fine for local testing
  - Topics: `driver_location`, `driver_location_processed` (or similar)
- Networking:
  - Compose network: `swifteats-net` (internal DNS)
  - All services use environment variables as described in `.env.example`

### Health & Observability
- Prometheus scrapes:
  - App `/metrics` (Prometheus client)
  - Redis exporter for Redis (optional)
  - RabbitMQ exporter (optional)
- Grafana imports a minimal dashboard for HTTP latency, Redis hits, orders/min.
- All services expose `/health` and `/ready` endpoints.

### Docker Compose (dev) — overview
A `docker-compose.yml` is provided to bring up:
- app (buildable container)
- postgres
- redis
- rabbitmq (with management)
- redpanda
- prometheus
- grafana
- pgadmin (optional)
- mock-payment
- simulator

Use `docker compose up -d` for local development. See `.env.example` for required environment variables.

### Environment variables (key names)
- DATABASE_URL=postgresql+asyncpg://postgres:postgres@postgres:5432/swifteats
- REDIS_URL=redis://redis:6379/0
- RABBITMQ_URL=amqp://guest:guest@rabbitmq:5672/
- KAFKA_BROKERS=redpanda:9092
- JWT_SECRET=<secure-random>
- PAYMENT_GATEWAY_URL=http://mock-payment:8080
- PROMETHEUS_SCRAPE_INTERVAL=15s

### Production notes (brief)
- Replace Redpanda with a multi-broker Kafka cluster for production.
- Use managed secret store for JWT_SECRET and DB credentials.
- Use separate networks and TLS for cross-service traffic.
- Scale app workers and Celery workers horizontally; use separate worker replicas for Celery.

