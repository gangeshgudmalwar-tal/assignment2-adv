# YAML Configuration Guidelines

**Scope**: Docker Compose, GitHub Actions, OpenAPI specs, configuration files  
**Applies to**: `*.yml`, `*.yaml`  
**Tools**: yamllint, GitHub Actions validator  
**Last Updated**: 2025-12-30

---

## YAML Best Practices

### Structure & Formatting

- **Indentation**: 2 spaces (never tabs)
- **Line length**: 100 characters maximum
- **Quotes**: Use double quotes for strings with special characters
- **Comments**: Document complex configurations

Example:
```yaml
# docker-compose.yml
version: "3.9"

services:
  app:
    image: swifteats:latest
    ports:
      - "8000:8000"  # Host:Container mapping
    environment:
      DATABASE_URL: "postgresql://user:pass@db:5432/db"  # Quote special chars
      REDIS_URL: redis://redis:6379
    depends_on:
      - postgres
      - redis
```

### Environment Variables

- **Pinned versions**: Never use `latest` tag
- **Explicit depends_on**: Define service dependencies
- **Secrets**: Use external secrets files (not inline)

```yaml
# GOOD: Pinned versions and explicit dependencies
services:
  postgres:
    image: postgres:15.4-alpine  # Pinned version
    environment:
      POSTGRES_PASSWORD_FILE: /run/secrets/db_password  # External secret
    secrets:
      - db_password
    depends_on:
      - redis  # Explicit dependency

# AVOID: Latest tags and inline secrets
services:
  postgres:
    image: postgres:latest  # Bad: unpredictable
    environment:
      POSTGRES_PASSWORD: secret123  # Bad: exposed in git
```

### GitHub Actions Workflows

```yaml
# .github/workflows/ci.yml

name: CI Pipeline

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    
    services:
      postgres:
        image: postgres:15-alpine
        env:
          POSTGRES_PASSWORD: postgres
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5
    
    steps:
      - uses: actions/checkout@v4  # Pinned version
      
      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: "3.12"
      
      - name: Install dependencies
        run: |
          pip install -r requirements.txt
      
      - name: Run tests
        run: pytest tests/ --cov=src/
      
      - name: Upload coverage
        uses: codecov/codecov-action@v3
        with:
          file: ./coverage.xml
```

---

## Docker Compose Patterns

### Service Configuration

```yaml
# docker-compose.yml

services:
  app:
    build: .
    container_name: swifteats_app
    restart: unless-stopped  # Restart policy
    ports:
      - "8000:8000"
    environment:
      - ENVIRONMENT=production
      - LOG_LEVEL=info
    env_file:
      - .env  # External environment file
    volumes:
      - ./logs:/app/logs  # Mount logs directory
    depends_on:
      postgres:
        condition: service_healthy  # Wait for health check
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 40s  # Grace period for startup
    networks:
      - swifteats

  postgres:
    image: postgres:15-alpine
    container_name: swifteats_postgres
    environment:
      POSTGRES_DB: swifteats
      POSTGRES_USER: postgres
    volumes:
      - postgres_data:/var/lib/postgresql/data
      - ./init.sql:/docker-entrypoint-initdb.d/init.sql  # Initialization script
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres -d swifteats"]
      interval: 10s
      timeout: 5s
      retries: 5
    networks:
      - swifteats

volumes:
  postgres_data:
    driver: local

networks:
  swifteats:
    driver: bridge
    ipam:
      config:
        - subnet: 172.20.0.0/16  # Custom subnet
```

### Environment-Specific Overrides

```yaml
# docker-compose.override.yml (development overrides)

services:
  app:
    environment:
      - ENVIRONMENT=development
      - LOG_LEVEL=debug
    volumes:
      - ./src:/app/src  # Hot reload
    ports:
      - "8000:8000"

# docker-compose.prod.yml (production overrides)

services:
  app:
    image: myregistry.com/swifteats:1.0.0
    environment:
      - ENVIRONMENT=production
      - LOG_LEVEL=warning
    deploy:
      replicas: 3
      resources:
        limits:
          cpus: '1.0'
          memory: 1G
        reservations:
          cpus: '0.5'
          memory: 512M
```

---

## OpenAPI Specification

```yaml
# openapi.yaml

openapi: 3.0.3
info:
  title: SwiftEats API
  version: 1.0.0
  description: High-performance food delivery platform
  contact:
    name: SwiftEats Team
    email: team@swifteats.com

servers:
  - url: https://api.swifteats.com/v1
    description: Production server
  - url: http://localhost:8000
    description: Local development

security:
  - BearerAuth: []

paths:
  /restaurants:
    get:
      summary: List restaurants
      parameters:
        - name: limit
          in: query
          schema:
            type: integer
            minimum: 1
            maximum: 100
            default: 20
          description: Number of restaurants to return
        - name: cursor
          in: query
          schema:
            type: string
          description: Cursor for pagination
      responses:
        '200':
          description: Successful response
          content:
            application/json:
              schema:
                type: object
                properties:
                  data:
                    type: array
                    items:
                      $ref: '#/components/schemas/Restaurant'
                  pagination:
                    $ref: '#/components/schemas/Pagination'
        '400':
          $ref: '#/components/responses/BadRequest'

components:
  schemas:
    Restaurant:
      type: object
      required:
        - id
        - name
        - cuisine
      properties:
        id:
          type: string
          example: rest_123
        name:
          type: string
          example: "Mario's Pizza"
        cuisine:
          type: string
          example: Italian
        rating:
          type: number
          minimum: 0
          maximum: 5
          example: 4.5
    
    Pagination:
      type: object
      properties:
        next_cursor:
          type: string
          nullable: true
        has_more:
          type: boolean
        limit:
          type: integer
    
    Error:
      type: object
      required:
        - error
      properties:
        error:
          type: object
          required:
            - code
            - message
          properties:
            code:
              type: string
              example: RESTAURANT_CLOSED
            message:
              type: string
              example: Restaurant is currently closed
            details:
              type: object
              additionalProperties: true
            request_id:
              type: string
              example: req_xyz789
  
  responses:
    BadRequest:
      description: Bad request
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/Error'
    
    Unauthorized:
      description: Authentication required
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/Error'
    
    NotFound:
      description: Resource not found
      content:
        application/json:
          schema:
            $ref: '#/components/schemas/Error'
  
  securitySchemes:
    BearerAuth:
      type: http
      scheme: bearer
      bearerFormat: JWT
```

---

## GitHub Actions Patterns

### CI/CD Pipeline

```yaml
# .github/workflows/ci.yml

name: CI Pipeline

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main]

env:
  PYTHON_VERSION: "3.12"

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      
      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: ${{ env.PYTHON_VERSION }}
      
      - name: Cache pip dependencies
        uses: actions/cache@v3
        with:
          path: ~/.cache/pip
          key: ${{ runner.os }}-pip-${{ hashFiles('**/requirements*.txt') }}
          restore-keys: |
            ${{ runner.os }}-pip-
      
      - name: Install dependencies
        run: |
          pip install -r requirements-dev.txt
      
      - name: Run linters
        run: |
          black --check --diff src/ tests/
          isort --check-only --diff src/ tests/
          ruff check src/ tests/
          pyright src/ tests/

  test:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:15-alpine
        env:
          POSTGRES_PASSWORD: postgres
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5
      
      redis:
        image: redis:7-alpine
        options: >-
          --health-cmd "redis-cli ping"
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5
    
    steps:
      - uses: actions/checkout@v4
      
      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: ${{ env.PYTHON_VERSION }}
      
      - name: Install dependencies
        run: pip install -r requirements.txt
      
      - name: Run unit tests
        run: pytest tests/unit/ --cov=src/ --cov-report=xml
      
      - name: Run integration tests
        run: pytest tests/integration/ --cov=src/ --cov-report=xml --cov-append
        if: github.event_name == 'push'  # Only on merge
      
      - name: Upload coverage
        uses: codecov/codecov-action@v3
        with:
          file: ./coverage.xml

  deploy:
    needs: [lint, test]
    runs-on: ubuntu-latest
    if: github.ref == 'refs/heads/main'
    steps:
      - name: Deploy to production
        run: echo "Deploy logic here"
```

### Release Workflow

```yaml
# .github/workflows/release.yml

name: Release

on:
  release:
    types: [published]

jobs:
  build-and-push:
    runs-on: ubuntu-latest
    
    steps:
      - uses: actions/checkout@v4
      
      - name: Log in to registry
        uses: docker/login-action@v2
        with:
          registry: myregistry.com
          username: ${{ secrets.REGISTRY_USERNAME }}
          password: ${{ secrets.REGISTRY_PASSWORD }}
      
      - name: Extract metadata
        id: meta
        uses: docker/metadata-action@v4
        with:
          images: myregistry.com/swifteats
          tags: |
            type=ref,event=branch
            type=ref,event=pr
            type=semver,pattern={{version}}
            type=semver,pattern={{major}}.{{minor}}
      
      - name: Build and push
        uses: docker/build-push-action@v4
        with:
          context: .
          push: true
          tags: ${{ steps.meta.outputs.tags }}
          labels: ${{ steps.meta.outputs.labels }}
```

---

## YAML Validation

### yamllint Configuration

```yaml
# .yamllint.yml

extends: default

rules:
  line-length:
    max: 100
    level: warning
  
  indentation:
    spaces: 2
    indent-sequences: true
    check-multi-line-strings: false
  
  truthy:
    check-keys: false  # Allow unquoted boolean-like keys
  
  comments-indentation: disable  # Allow flexible comment indentation
  
  comments:
    require-starting-space: false  # Allow # without space
```

### Common Issues

```yaml
# WRONG: Inconsistent indentation
services:
  app:
    image: swifteats
  ports:
  - "8000:8000"  # Wrong indentation

# CORRECT: Consistent 2-space indentation
services:
  app:
    image: swifteats
    ports:
      - "8000:8000"
```

```yaml
# WRONG: Unquoted special characters
environment:
  DATABASE_URL: postgresql://user:pass@host/db

# CORRECT: Quoted strings with special characters
environment:
  DATABASE_URL: "postgresql://user:pass@host/db"
```

---

## Secrets Management

### GitHub Secrets

```yaml
# .github/workflows/deploy.yml

jobs:
  deploy:
    steps:
      - name: Deploy
        run: |
          echo ${{ secrets.DATABASE_PASSWORD }} | docker secret create db_password -
```

### External Secrets Files

```yaml
# docker-compose.yml

services:
  app:
    secrets:
      - db_password
      - jwt_secret

secrets:
  db_password:
    file: ./secrets/db_password.txt
  jwt_secret:
    file: ./secrets/jwt_secret.txt
```

---

**YAML Tools**:
```bash
yamllint file.yml                    # Lint YAML files
python -c "import yaml; yaml.safe_load(open('file.yml'))"  # Validate syntax
```

