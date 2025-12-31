# OpenAPI Specification Guidelines

**Scope**: API documentation and contract testing  
**Applies to**: `openapi.yaml`, `openapi.json`  
**Tools**: OpenAPI Generator, Swagger UI, contract testing  
**Last Updated**: 2025-12-30

---

## OpenAPI Structure

### Basic Structure

```yaml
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
      summary: List restaurants with pagination
      operationId: listRestaurants
      tags: [Restaurants]
      parameters:
        - $ref: '#/components/parameters/Limit'
        - $ref: '#/components/parameters/Cursor'
      responses:
        '200':
          $ref: '#/components/responses/RestaurantsList'
        '400':
          $ref: '#/components/responses/BadRequest'

components:
  schemas:
    Restaurant:
      type: object
      required: [id, name, cuisine]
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
    
    Error:
      type: object
      required: [error]
      properties:
        error:
          $ref: '#/components/schemas/ErrorDetails'
    
    ErrorDetails:
      type: object
      required: [code, message]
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
  
  parameters:
    Limit:
      name: limit
      in: query
      description: Number of items to return
      required: false
      schema:
        type: integer
        minimum: 1
        maximum: 100
        default: 20
    
    Cursor:
      name: cursor
      in: query
      description: Cursor for pagination
      required: false
      schema:
        type: string
  
  responses:
    RestaurantsList:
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

## Schema Design Patterns

### Request/Response Schemas

```yaml
components:
  schemas:
    # Request schemas (input validation)
    OrderCreate:
      type: object
      required: [restaurant_id, items, delivery_address]
      properties:
        restaurant_id:
          type: string
          example: rest_123
        items:
          type: array
          items:
            $ref: '#/components/schemas/OrderItem'
          minItems: 1
        delivery_address:
          type: string
          minLength: 10
          maxLength: 500
          example: "123 Main St, Mumbai, Maharashtra 400001"
        special_instructions:
          type: string
          maxLength: 500
          example: "Extra spicy, no onions"
    
    OrderItem:
      type: object
      required: [menu_item_id, quantity]
      properties:
        menu_item_id:
          type: string
          example: item_456
        quantity:
          type: integer
          minimum: 1
          maximum: 10
          example: 2
        special_instructions:
          type: string
          maxLength: 200
    
    # Response schemas (output contracts)
    Order:
      type: object
      required: [id, customer_id, restaurant_id, status, total_amount, created_at]
      properties:
        id:
          type: string
          example: order_789
        customer_id:
          type: string
          example: cust_123
        restaurant_id:
          type: string
          example: rest_123
        status:
          type: string
          enum: [PENDING, CONFIRMED, PREPARING, READY, PICKED_UP, DELIVERED]
          example: CONFIRMED
        total_amount:
          type: number
          format: float
          minimum: 0
          example: 450.50
        delivery_address:
          type: string
          example: "123 Main St, Mumbai, Maharashtra 400001"
        items:
          type: array
          items:
            $ref: '#/components/schemas/OrderItem'
        created_at:
          type: string
          format: date-time
          example: "2025-12-30T10:15:30Z"
    
    Pagination:
      type: object
      properties:
        next_cursor:
          type: string
          nullable: true
          example: eyJpZCI6IDEwMH0=
        has_more:
          type: boolean
          example: true
        limit:
          type: integer
          example: 20
```

### Error Schemas

```yaml
components:
  schemas:
    Error:
      type: object
      required: [error]
      properties:
        error:
          $ref: '#/components/schemas/ErrorDetails'
    
    ErrorDetails:
      type: object
      required: [code, message]
      properties:
        code:
          type: string
          enum:
            - RESTAURANT_CLOSED
            - INVALID_ORDER_STATUS
            - PAYMENT_FAILED
            - UNAUTHORIZED
            - NOT_FOUND
            - VALIDATION_ERROR
          example: RESTAURANT_CLOSED
        message:
          type: string
          example: Restaurant is currently closed
        details:
          type: object
          additionalProperties: true
          example:
            restaurant_id: rest_123
            opens_at: "18:00"
        request_id:
          type: string
          example: req_xyz789
```

---

## Path Definitions

### RESTful Endpoints

```yaml
paths:
  /restaurants:
    get:
      summary: List restaurants
      operationId: listRestaurants
      tags: [Restaurants]
      parameters:
        - $ref: '#/components/parameters/Limit'
        - $ref: '#/components/parameters/Cursor'
        - name: cuisine
          in: query
          description: Filter by cuisine type
          required: false
          schema:
            type: string
            enum: [Italian, Chinese, Indian, Mexican]
        - name: is_open
          in: query
          description: Filter by open status
          required: false
          schema:
            type: boolean
      responses:
        '200':
          $ref: '#/components/responses/RestaurantsList'
    
    post:
      summary: Create restaurant (admin only)
      operationId: createRestaurant
      tags: [Restaurants]
      security:
        - BearerAuth: []
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/RestaurantCreate'
      responses:
        '201':
          description: Restaurant created
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Restaurant'
        '400':
          $ref: '#/components/responses/BadRequest'
        '401':
          $ref: '#/components/responses/Unauthorized'
  
  /restaurants/{id}:
    parameters:
      - name: id
        in: path
        required: true
        schema:
          type: string
        description: Restaurant ID
    
    get:
      summary: Get restaurant details
      operationId: getRestaurant
      tags: [Restaurants]
      responses:
        '200':
          description: Restaurant details
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Restaurant'
        '404':
          $ref: '#/components/responses/NotFound'
    
    patch:
      summary: Update restaurant (owner only)
      operationId: updateRestaurant
      tags: [Restaurants]
      security:
        - BearerAuth: []
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/RestaurantUpdate'
      responses:
        '200':
          description: Restaurant updated
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Restaurant'
        '403':
          description: Forbidden
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Error'
  
  /orders/{order_id}/track:
    parameters:
      - name: order_id
        in: path
        required: true
        schema:
          type: string
        description: Order ID
    
    get:
      summary: Track order in real-time
      operationId: trackOrder
      tags: [Orders, Tracking]
      security:
        - BearerAuth: []
      responses:
        '200':
          description: Server-sent events stream
          content:
            text/event-stream:
              schema:
                type: object
                properties:
                  driver_id:
                    type: string
                  lat:
                    type: number
                    format: float
                  lng:
                    type: number
                    format: float
                  timestamp:
                    type: string
                    format: date-time
        '403':
          description: Can only track own orders
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Error'
```

---

## Authentication & Security

### JWT Bearer Authentication

```yaml
components:
  securitySchemes:
    BearerAuth:
      type: http
      scheme: bearer
      bearerFormat: JWT
      description: JWT token obtained from /auth/login
    
    ApiKeyAuth:
      type: apiKey
      in: header
      name: X-API-Key
      description: API key for service-to-service communication
```

### Role-Based Access

```yaml
paths:
  /admin/restaurants:
    get:
      summary: Admin restaurant management
      security:
        - BearerAuth: []
      responses:
        '200':
          description: Admin restaurant list
    # Only accessible to users with ADMIN role
```

---

## Extensions & Vendor Extensions

### Custom Extensions

```yaml
paths:
  /restaurants/{id}/menu:
    get:
      summary: Get restaurant menu
      x-performance-target: "<200ms P99"
      x-cache-strategy: "cache-aside, TTL=1h"
      x-module: restaurants
      responses:
        '200':
          description: Menu retrieved
          x-example-latency: "45ms"

components:
  schemas:
    Restaurant:
      x-table: restaurants
      x-primary-key: id
      properties:
        id:
          x-index: true
          x-foreign-key: false
```

---

## Validation & Testing

### Contract Testing

```bash
# Validate OpenAPI spec
npm install -g @apidevtools/swagger-cli
swagger-cli validate openapi.yaml

# Generate client SDK
openapi-generator-cli generate \
  -i openapi.yaml \
  -g python \
  -o client/python/

# Generate server stubs
openapi-generator-cli generate \
  -i openapi.yaml \
  -g python-fastapi \
  -o server/
```

### CI Integration

```yaml
# .github/workflows/ci.yml

- name: Validate OpenAPI spec
  run: |
    swagger-cli validate openapi.yaml

- name: Check API contract
  run: |
    # Compare generated schemas with Pydantic models
    python scripts/validate_contract.py
```

### Contract Validation Script

```python
# scripts/validate_contract.py

import yaml
import json
from pydantic import BaseModel
from fastapi.openapi.utils import get_openapi

def validate_contract():
    """Validate that FastAPI schemas match OpenAPI spec."""
    
    # Load OpenAPI spec
    with open("openapi.yaml") as f:
        spec = yaml.safe_load(f)
    
    # Generate OpenAPI from FastAPI
    from src.app.main import app
    generated = get_openapi(
        title=app.title,
        version=app.version,
        openapi_version=app.openapi_version,
        description=app.description,
        routes=app.routes,
    )
    
    # Compare key schemas
    spec_schemas = spec["components"]["schemas"]
    generated_schemas = generated["components"]["schemas"]
    
    for schema_name in spec_schemas:
        if schema_name not in generated_schemas:
            raise ValueError(f"Schema {schema_name} missing from generated API")
        
        # Deep compare schema structures
        # ... validation logic ...
    
    print("✅ OpenAPI contract validation passed")

if __name__ == "__main__":
    validate_contract()
```

---

## Documentation Generation

### Swagger UI

```python
# src/app/main.py

from fastapi import FastAPI
from fastapi.openapi.docs import get_swagger_ui_html

app = FastAPI(
    title="SwiftEats API",
    docs_url="/docs",  # Swagger UI
    redoc_url="/redoc"  # ReDoc
)

@app.get("/docs", include_in_schema=False)
async def custom_swagger_ui_html():
    return get_swagger_ui_html(
        openapi_url="/openapi.json",
        title="SwiftEats API Docs",
        swagger_js_url="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js",
        swagger_css_url="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css",
    )
```

### Custom Documentation

```python
# src/app/docs.py

from fastapi import APIRouter

router = APIRouter()

@router.get("/api-docs")
async def api_documentation():
    """Custom API documentation page."""
    return {
        "title": "SwiftEats API",
        "version": "1.0.0",
        "endpoints": {
            "restaurants": {
                "GET /restaurants": "List restaurants with pagination",
                "GET /restaurants/{id}": "Get restaurant details",
                "GET /restaurants/{id}/menu": "Get restaurant menu (cached)",
            },
            "orders": {
                "POST /orders": "Place new order (idempotent)",
                "GET /orders/{id}": "Get order details",
                "GET /orders/{id}/track": "Real-time order tracking",
            }
        },
        "performance_targets": {
            "menu_fetch": "<200ms P99",
            "order_placement": "<3s end-to-end",
            "gps_latency": "<2s from driver to customer"
        }
    }
```

---

## Versioning Strategy

### API Versioning

```yaml
# openapi.yaml

info:
  version: 1.0.0

servers:
  - url: https://api.swifteats.com/v1
    description: Version 1 (current)
  - url: https://api.swifteats.com/v2
    description: Version 2 (future)
```

### Backward Compatibility

- **Additive changes**: New optional fields don't break existing clients
- **Deprecation warnings**: Mark deprecated fields with `deprecated: true`
- **Version headers**: Support `Accept-Version: v1` header

```yaml
components:
  schemas:
    Restaurant:
      type: object
      properties:
        id:
          type: string
        name:
          type: string
        cuisine:
          type: string
        rating:
          type: number
          deprecated: true  # Mark as deprecated
          description: "Deprecated: Use aggregated_rating instead"
        aggregated_rating:
          type: object  # New field
          properties:
            average:
              type: number
            count:
              type: integer
```

---

**OpenAPI Tools**:
```bash
# Validation
swagger-cli validate openapi.yaml

# Code generation
openapi-generator-cli generate -i openapi.yaml -g python -o client/

# Mock server
prism mock openapi.yaml

# Diff specs
openapi-diff old.yaml new.yaml
```

