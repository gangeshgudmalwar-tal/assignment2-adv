# Dockerfile Guidelines

**Scope**: Docker container images for application services  
**Applies to**: `Dockerfile`, `docker-compose.yml`  
**Strategy**: Multi-stage builds, non-root user, health checks  
**Last Updated**: 2025-12-30

---

## Multi-Stage Build Pattern

### Rationale

- **Builder stage**: Compile/install dependencies (large)
- **Runtime stage**: Only runtime artifacts (minimal, secure)
- **Result**: Smaller images, fewer vulnerabilities

### Example: Python Application

```dockerfile
# Stage 1: Builder
FROM python:3.12-slim as builder

WORKDIR /build

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install
COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Stage 2: Runtime
FROM python:3.12-slim

WORKDIR /app

# Create non-root user (security)
RUN groupadd -r appuser && useradd -r -g appuser appuser

# Install only runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy only runtime artifacts from builder
COPY --from=builder /root/.local /home/appuser/.local
COPY --chown=appuser:appuser . .

# Set environment
ENV PATH=/home/appuser/.local/bin:$PATH
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Health check (for orchestrators to detect readiness)
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Run as non-root
USER appuser

# Expose port
EXPOSE 8000

# Start application
CMD ["uvicorn", "src.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

---

## Dockerfile Best Practices

### Layer Optimization

```dockerfile
# WRONG: Creates new layer for each command (inefficient)
RUN apt-get update
RUN apt-get install -y curl
RUN apt-get install -y postgresql-client
RUN apt-get clean

# CORRECT: Single layer with && chaining
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*
```

### Non-Root User

```dockerfile
# WRONG: Running as root (security risk)
CMD ["python", "app.py"]

# CORRECT: Create and use non-root user
RUN groupadd -r appuser && useradd -r -g appuser appuser
USER appuser
```

### Base Image Selection

```dockerfile
# GOOD: Minimal base image
FROM python:3.12-slim

# AVOID: Full OS image (bloated)
FROM ubuntu:22.04

# AVOID: Tag as "latest" (unpredictable)
FROM python:latest  # Bad!

# CORRECT: Pin specific version
FROM python:3.12.1-slim  # Good
```

### Environment Variables

```dockerfile
# Set build-time and runtime env vars
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# For secrets, use BuildKit secrets (not ENV)
RUN --mount=type=secret,id=api_key echo "Using secret"
```

---

## Health Checks

### HTTP Health Check

```dockerfile
# Simple health endpoint
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1
```

### Health Endpoint Implementation

```python
# src/app/api/health.py

from fastapi import APIRouter

router = APIRouter()

@router.get("/health")
async def health_check():
    """Basic health check for container orchestrators."""
    return {"status": "healthy"}

@router.get("/ready")
async def readiness_check(session: AsyncSession = Depends(get_session)):
    """Readiness check: verify dependencies (DB, cache) are available."""
    try:
        # Check database connectivity
        await session.execute(select(1))
        
        # Check cache connectivity
        await redis.ping()
        
        return {"status": "ready"}
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Not ready: {str(e)}")
```

---

## Docker Compose Configuration

### Local Development

```yaml
# docker-compose.yml

version: "3.9"

services:
  app:
    build: .
    container_name: swifteats_app
    ports:
      - "8000:8000"
    environment:
      DATABASE_URL: postgresql://postgres:password@postgres:5432/swifteats
      REDIS_URL: redis://redis:6379
      RABBITMQ_URL: amqp://guest:guest@rabbitmq:5672/
      KAFKA_BROKERS: redpanda:29092
      JWT_SECRET: dev_secret_key_change_in_production
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
      rabbitmq:
        condition: service_healthy
      redpanda:
        condition: service_healthy
    volumes:
      - ./src:/app/src  # Hot reload during development
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 10s
      timeout: 5s
      retries: 3
    networks:
      - swifteats

  postgres:
    image: postgres:15-alpine
    container_name: swifteats_postgres
    environment:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: password
      POSTGRES_DB: swifteats
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres"]
      interval: 10s
      timeout: 5s
      retries: 3
    networks:
      - swifteats

  redis:
    image: redis:7-alpine
    container_name: swifteats_redis
    ports:
      - "6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s
      timeout: 5s
      retries: 3
    networks:
      - swifteats

  rabbitmq:
    image: rabbitmq:3.12-management-alpine
    container_name: swifteats_rabbitmq
    environment:
      RABBITMQ_DEFAULT_USER: guest
      RABBITMQ_DEFAULT_PASS: guest
    ports:
      - "5672:5672"
      - "15672:15672"  # Management UI
    healthcheck:
      test: ["CMD", "rabbitmq-diagnostics", "-q", "ping"]
      interval: 10s
      timeout: 5s
      retries: 3
    networks:
      - swifteats

  redpanda:
    image: redpandadata/redpanda:latest
    container_name: swifteats_redpanda
    command: |
      redpanda start
      --smp 1
      --memory 512M
      --reserve-memory 0M
      --node-id 0
      --advertise-rpc-addr redpanda:33145
      --advertise-kafka-addr redpanda:29092
    ports:
      - "29092:29092"  # Kafka API
      - "9644:9644"    # Admin API
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9644/v1/status/ready"]
      interval: 10s
      timeout: 5s
      retries: 3
    networks:
      - swifteats

volumes:
  postgres_data:

networks:
  swifteats:
    driver: bridge
```

### Environment-Specific Compose Files

```yaml
# docker-compose.test.yml (for integration tests)
# Same services as above, but with test configurations
# - Smaller resource limits
# - Test database credentials
# - Mount test fixtures

version: "3.9"

services:
  app:
    extends:
      file: docker-compose.yml
      service: app
    environment:
      DATABASE_URL: postgresql://postgres:testpass@postgres:5432/swifteats_test
      # ... other test overrides
    ports:
      - "8001:8000"  # Different port to avoid conflicts

  postgres:
    extends:
      file: docker-compose.yml
      service: postgres
    environment:
      POSTGRES_PASSWORD: testpass
      POSTGRES_DB: swifteats_test
```

---

## Image Optimization

### Layer Caching

```dockerfile
# WRONG: Copying all files invalidates cache on every source change
COPY . .
RUN pip install -r requirements.txt

# CORRECT: Copy only requirements, install first, then copy source
# Dependencies cached separately from source code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
```

### Image Size

```dockerfile
# WRONG: 1.2GB image
FROM ubuntu:22.04
RUN apt-get update && apt-get install -y python3 python3-pip

# CORRECT: 150MB image
FROM python:3.12-slim
```

---

## Secrets Management

### Development (No Secrets)

```dockerfile
# Development: OK to use ENV for non-secrets
ENV ENVIRONMENT=development
ENV LOG_LEVEL=debug

# NEVER commit secrets
# ENV DATABASE_PASSWORD=secret123  # WRONG!
```

### Production (BuildKit Secrets)

```dockerfile
# Use BuildKit secrets for sensitive data
RUN --mount=type=secret,id=db_password \
    export DB_PASS=$(cat /run/secrets/db_password) && \
    ...
```

Build with secrets:
```bash
docker build --secret db_password=/path/to/secret.txt .
```

---

## Build & Push Commands

```bash
# Build image
docker build -t swifteats:latest .

# Build with specific platform (for M1/M2 Macs)
docker build --platform linux/amd64 -t swifteats:latest .

# Build and tag for registry
docker build -t myregistry.com/swifteats:1.0.0 .
docker push myregistry.com/swifteats:1.0.0

# View layers and size
docker history swifteats:latest
docker image inspect swifteats:latest
```

---

## Common Issues

### Port Conflicts

```bash
# Check if port already in use
lsof -i :8000

# Kill process on port
kill -9 <PID>

# Run container on different port
docker run -p 8001:8000 swifteats:latest
```

### Permission Denied

```bash
# WRONG: Using root user
USER root

# CORRECT: Use non-root user
RUN useradd -r -g appuser appuser
USER appuser
```

### Out of Memory

```bash
# Increase Docker memory limit
docker run --memory=2g swifteats:latest

# Or in docker-compose.yml
services:
  app:
    mem_limit: 2g
```

---

**Docker Commands Reference**:
```bash
docker build -t image:tag .          # Build image
docker run -p 8000:8000 image:tag    # Run container
docker ps                             # List running containers
docker logs -f container_id           # View logs
docker exec -it container_id bash     # Shell access
docker compose up -d                 # Start services
docker compose down                  # Stop services
docker image prune                   # Clean unused images
```

