#!/bin/bash
# Git commit guide for E-001 implementation

# This script shows the recommended git workflow for committing E-001 changes

echo "=== E-001 Order Management Implementation Commits ==="
echo ""

# Step 1: Check current branch
echo "Step 1: Create feature branch"
git checkout -b feature/e001-order-management

# Step 2: Phase 1 - Database & Models
echo ""
echo "Step 2: Commit database phase"
git add src/app/models/ src/app/db/ alembic/
git commit -m "feat(db): add models and migrations for order management

- Add 8 SQLAlchemy models: User, Order, OrderItem, Payment, MenuItem, IdempotencyKey, OutboxMessage, ProcessedEvent
- Create Alembic migration 0001_initial.py with all tables and 40+ indexes
- Implement async session management with connection pooling
- Add base repository with generic CRUD operations
- Support transactional outbox pattern for event publishing
- Include soft delete support via deleted_at column"

# Step 3: Phase 2 - Services & Infrastructure
echo ""
echo "Step 3: Commit services phase"
git add src/app/services/ src/app/cache/ src/app/security/ src/app/observability/ src/app/reliability/ src/app/state/ src/app/schemas/
git commit -m "feat(services): implement business logic and utilities

- Add OrderService with create_order(), update_status(), get_order()
- Implement MockPaymentService with 90% success rate and circuit breaker
- Add RestaurantService with menu caching (1h TTL)
- Implement OrderStateMachine with transition validation
- Add JSON structured logging with request_id propagation
- Implement JWT + bcrypt authentication
- Add AsyncRedisClient wrapper with cache helpers
- Create circuit breaker for resilience"

# Step 4: Phase 3 - API Routers
echo ""
echo "Step 4: Commit API phase"
git add src/app/api/ src/app/main.py src/app/middleware/
git commit -m "feat(api): add REST endpoints for order management

- Implement POST /api/v1/orders (idempotent with Idempotency-Key header)
- Add GET /api/v1/orders/{id} endpoint
- Implement PATCH /api/v1/orders/{id}/status with state machine validation
- Add GET /api/v1/restaurants and GET /api/v1/restaurants/{id}/menu (cached)
- Implement GET /health and GET /ready endpoints
- Mount all routers in FastAPI main.py
- Add request_id middleware for distributed tracing
- Implement idempotency middleware"

# Step 5: Phase 4 - Messaging
echo ""
echo "Step 5: Commit messaging phase"
git add src/app/messaging/
git commit -m "feat(messaging): add Kafka publishing and event dispatch

- Implement KafkaProducer with idempotent producer config (acks=all)
- Add OutboxDispatcher that polls unpublished messages every 5s
- Implement transactional outbox pattern for DB→Kafka atomicity
- Define Kafka topics: orders.events, assign_driver.commands, gps.locations
- Add event envelope schema with event_id, timestamp, payload
- Implement retry logic with configurable max attempts"

# Step 6: Phase 5 - Testing
echo ""
echo "Step 6: Commit tests phase"
git add src/tests/ load_tests/
git commit -m "test(e2e): add unit, integration, and load tests

- Add pytest conftest.py with async fixtures and test database
- Implement test_order_placement.py with unit and integration tests
- Create k6 load test script for 500 orders/min validation
- Add performance assertions: P99 order <3s, menu <200ms
- Include sample data fixtures for testing
- Verify idempotency, state transitions, and error handling"

# Step 7: Project Configuration
echo ""
echo "Step 7: Commit configuration"
git add pyproject.toml requirements.txt .env.example docker-compose.yml
git commit -m "build(config): add project configuration and dependencies

- Add pyproject.toml with FastAPI, SQLAlchemy, Pydantic, Redis, aiokafka
- Create requirements.txt with pinned versions
- Add .env.example template with all required environment variables
- Update docker-compose.yml with postgres, redis, redpanda, rabbitmq, mock-payment
- Include Alembic configuration for migrations"

# Step 8: Documentation
echo ""
echo "Step 8: Commit documentation"
git add IMPLEMENTATION_E001.md E001_IMPLEMENTATION_SUMMARY.md
git commit -m "docs(e001): add comprehensive implementation documentation

- Create IMPLEMENTATION_E001.md with architecture, setup, and usage guide
- Add E001_IMPLEMENTATION_SUMMARY.md with deliverables and checklist
- Include API examples, performance metrics, and troubleshooting
- Document state machine transitions and data flows
- Add security baseline and monitoring guidance"

# Step 9: Push to remote
echo ""
echo "Step 9: Push to remote"
git push origin feature/e001-order-management

echo ""
echo "=== Commits Summary ==="
echo "✅ Phase 1: Database & Models"
echo "✅ Phase 2: Services & Infrastructure"
echo "✅ Phase 3: API Routers"
echo "✅ Phase 4: Messaging"
echo "✅ Phase 5: Testing"
echo "✅ Phase 6: Configuration"
echo "✅ Phase 7: Documentation"
echo ""
echo "Next: Create Pull Request for code review"
echo "Branch: feature/e001-order-management → main"
