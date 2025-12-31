# API Layer — Copilot Instructions

**Module Owner:** Backend Team  
**Responsibility:** REST conventions, versioning, error handling, OpenAPI contract  
**Last Updated:** 2025-12-30  

---

## Purpose

The API layer defines the HTTP surface, request/response validation, and error handling. All endpoints must follow RESTful conventions, versioning, pagination, and maintain backward compatibility.

---

## API Design Standards

### Endpoint Conventions

```
GET    /api/v1/restaurants              # List (paginated)
GET    /api/v1/restaurants/{id}         # Retrieve
POST   /api/v1/restaurants              # Create
PATCH  /api/v1/restaurants/{id}         # Update (partial)
DELETE /api/v1/restaurants/{id}         # Delete

GET    /api/v1/orders                   # List (paginated)
GET    /api/v1/orders/{id}              # Retrieve
POST   /api/v1/orders                   # Create (idempotent via Idempotency-Key header)
GET    /api/v1/orders/{id}/track        # SSE stream for live tracking
PATCH  /api/v1/orders/{id}/status       # Update status
```

### Versioning

All endpoints must be versioned: `/api/v{version}/...`

- **Current**: v1
- **Strategy**: Additive changes (new fields) don't bump version; breaking changes require v2
- **Deprecation**: Old versions supported for 6 months before removal

---

## Request Validation

### Input Validation (Pydantic)

```python
# src/app/api/v1/schemas.py

from pydantic import BaseModel, Field, EmailStr, conint, validator
from typing import Optional

class RestaurantCreate(BaseModel):
    name: str = Field(..., min_length=3, max_length=255)
    cuisine: str = Field(..., min_length=3)
    location: str = Field(..., min_length=5)
    
    @validator("name")
    def name_no_special_chars(cls, v):
        # Prevent injection attacks
        if any(c in v for c in ['<', '>', '"', "'"]):
            raise ValueError("Invalid characters in name")
        return v

class OrderCreate(BaseModel):
    restaurant_id: conint(gt=0)  # Positive integer
    items: list[OrderItem] = Field(..., min_items=1)
    delivery_address: str = Field(..., min_length=10, max_length=500)
    special_instructions: Optional[str] = Field(None, max_length=500)
    
    class Config:
        # Limit JSON payload size
        json_schema_extra = {"example": {...}}
```

### Parameterized Queries (No SQL Injection)

```python
# CORRECT: Parameterized
query = select(Restaurant).where(Restaurant.id == restaurant_id)
result = await session.execute(query)

# WRONG: String concatenation
query = f"SELECT * FROM restaurants WHERE id = {restaurant_id}"  # SQL injection risk!
```

---

## Error Handling

### Standard Error Response

```json
{
  "error": {
    "code": "RESTAURANT_CLOSED",
    "message": "Restaurant is currently closed",
    "details": {
      "restaurant_id": 123,
      "opens_at": "18:00"
    },
    "request_id": "req_xyz789"
  }
}
```

### Exception Handler

```python
# src/app/api/exceptions.py

from fastapi import FastAPI, HTTPException, status
from fastapi.responses import JSONResponse

class SwiftEatsError(Exception):
    """Base exception for all SwiftEats errors."""
    code: str
    http_status: int = 500
    message: str = "Internal server error"

class RestaurantClosedError(SwiftEatsError):
    code = "RESTAURANT_CLOSED"
    http_status = status.HTTP_400_BAD_REQUEST
    message = "Restaurant is currently closed"

@app.exception_handler(SwiftEatsError)
async def swifteats_error_handler(request: Request, exc: SwiftEatsError):
    return JSONResponse(
        status_code=exc.http_status,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": getattr(exc, "details", {}),
                "request_id": request.headers.get("X-Request-Id")
            }
        }
    )

# Usage
@router.get("/restaurants/{id}")
async def get_restaurant(id: int):
    restaurant = await restaurant_service.get(id)
    if not restaurant:
        raise RestaurantNotFoundError(f"Restaurant {id} not found")
    
    if not restaurant.is_open:
        raise RestaurantClosedError(
            message=f"Restaurant opens at {restaurant.open_time}",
            details={"restaurant_id": id, "opens_at": str(restaurant.open_time)}
        )
    
    return restaurant
```

---

## Pagination

### Cursor-Based Pagination

```python
# src/app/api/schemas.py

class CursorParams(BaseModel):
    cursor: Optional[str] = None  # Encoded offset/id
    limit: conint(ge=1, le=100) = 20  # Page size (max 100)

# Example request:
# GET /api/v1/orders?cursor=eyJpZCI6IDEwMH0=&limit=20

# Example response:
{
    "data": [
        {"id": 1, "customer_id": 123, "total": 450.00},
        ...
    ],
    "pagination": {
        "next_cursor": "eyJpZCI6IDEyMH0=",  # Base64(JSON)
        "has_more": true,
        "limit": 20
    }
}
```

### Implementation

```python
import base64
import json

def encode_cursor(id: int) -> str:
    """Encode cursor as base64."""
    return base64.b64encode(json.dumps({"id": id}).encode()).decode()

def decode_cursor(cursor: str) -> int:
    """Decode cursor from base64."""
    decoded = base64.b64decode(cursor).decode()
    return json.loads(decoded)["id"]

@router.get("/orders")
async def list_orders(
    cursor: Optional[str] = None,
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """List customer orders with cursor pagination."""
    
    # Build query
    query = select(Order).where(Order.customer_id == current_user.id)
    
    # Apply cursor
    if cursor:
        offset_id = decode_cursor(cursor)
        query = query.where(Order.id > offset_id)
    
    # Fetch limit + 1 to detect if more results
    query = query.order_by(Order.id).limit(limit + 1)
    results = await session.execute(query)
    orders = results.scalars().all()
    
    has_more = len(orders) > limit
    orders = orders[:limit]
    
    # Build next cursor
    next_cursor = None
    if has_more and orders:
        next_cursor = encode_cursor(orders[-1].id)
    
    return {
        "data": orders,
        "pagination": {
            "next_cursor": next_cursor,
            "has_more": has_more,
            "limit": limit
        }
    }
```

---

## OpenAPI Documentation

### Auto-Generated Schema

```python
# src/app/main.py

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

app = FastAPI(
    title="SwiftEats API",
    description="High-performance food delivery platform",
    version="1.0.0"
)

@app.get("/api/v1/restaurants/{id}/menu")
async def get_menu(
    id: int = Field(..., gt=0, description="Restaurant ID"),
    current_user: User = Depends(get_current_user)
) -> dict:
    """
    Fetch restaurant menu.
    
    Performance target: <200ms (P99)
    Cache strategy: cache-aside with 1-hour TTL
    
    Returns:
        Menu items with prices and availability
    """
    ...

# Schema auto-generated at /docs
```

### Contract Validation (CI)

```bash
# CI step to validate schema
npm run openapi:validate  # or python script

# Ensure no breaking changes
npm run openapi:diff --baseline=HEAD~1
```

---

## Security Headers

```python
# src/app/middleware/security_headers.py

async def add_security_headers(request: Request, call_next):
    """Add security headers to all responses."""
    response = await call_next(request)
    
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Content-Security-Policy"] = "default-src 'self'"
    
    return response

app.middleware("http")(add_security_headers)
```

---

## Testing

```python
# tests/test_api_restaurants.py

@pytest.mark.asyncio
async def test_get_restaurant_success(client: TestClient):
    """Test successful restaurant retrieval."""
    response = await client.get("/api/v1/restaurants/1")
    assert response.status_code == 200
    assert response.json()["name"] == "Test Restaurant"

@pytest.mark.asyncio
async def test_get_restaurant_not_found(client: TestClient):
    """Test 404 response."""
    response = await client.get("/api/v1/restaurants/9999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESTAURANT_NOT_FOUND"

@pytest.mark.asyncio
async def test_pagination_cursor(client: TestClient):
    """Test cursor-based pagination."""
    # First page
    response = await client.get("/api/v1/orders?limit=10")
    data = response.json()
    assert len(data["data"]) <= 10
    assert "pagination" in data
    
    # Next page
    if data["pagination"]["has_more"]:
        next_cursor = data["pagination"]["next_cursor"]
        response = await client.get(f"/api/v1/orders?cursor={next_cursor}&limit=10")
        assert response.status_code == 200
```

---

## Code Review Checklist

- [ ] **Validation**: Are all inputs validated via Pydantic?
- [ ] **Queries**: Are all DB queries parameterized (no string concatenation)?
- [ ] **Error format**: Do all errors follow standard error response schema?
- [ ] **Status codes**: Are HTTP status codes semantically correct (200, 201, 400, 404, 500)?
- [ ] **Auth**: Are protected endpoints guarded by `require_role()` or `get_current_user`?
- [ ] **Pagination**: Do list endpoints support cursor-based pagination?
- [ ] **OpenAPI**: Is endpoint documented with example responses?
- [ ] **Idempotency**: For POST operations, is idempotency key supported?
- [ ] **Headers**: Is `X-Request-Id` added to response?
- [ ] **Security**: Are security headers set (CSRF, CSP, etc.)?

---

**Approvers:** Backend Team Lead, API Designer  
**Last Review:** 2025-12-30
