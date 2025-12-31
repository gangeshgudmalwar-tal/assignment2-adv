# API Designer Module Guidelines

**Scope**: REST conventions, versioning, error handling, OpenAPI contracts  
**Applies to**: `src/app/api/` directory and related files  
**Dependencies**: shared (middleware, logging), all modules (endpoints)  
**Last Updated**: 2025-12-30

---

## Purpose & Responsibilities

### Core Responsibilities
- Define HTTP API surface with RESTful conventions
- Implement request/response validation and error handling
- Provide OpenAPI documentation and contract validation
- Ensure API versioning and backward compatibility
- Implement pagination, authentication, and security headers

### Boundaries
- **Owns**: API routes, schemas, error responses, OpenAPI specs
- **Collaborates with**: All modules (provides HTTP interface)
- **Does not handle**: Business logic (delegates to service layers)

---

## RESTful API Design

### Endpoint Conventions

```python
# src/app/api/v1/routes/restaurants.py

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List

from ...schemas import RestaurantResponse, RestaurantCreate
from ...services import RestaurantService

router = APIRouter()

@router.get("/restaurants", response_model=List[RestaurantResponse])
async def list_restaurants(
    limit: int = 20,
    offset: int = 0,
    session: AsyncSession = Depends(get_db_session)
):
    """
    List restaurants with pagination.
    
    - **limit**: Maximum number of results (default: 20, max: 100)
    - **offset**: Number of results to skip
    """
    service = RestaurantService(session)
    return await service.list_restaurants(limit=limit, offset=offset)

@router.get("/restaurants/{restaurant_id}", response_model=RestaurantResponse)
async def get_restaurant(
    restaurant_id: int,
    session: AsyncSession = Depends(get_db_session)
):
    """
    Get restaurant by ID.
    
    Returns restaurant details including menu and availability.
    """
    service = RestaurantService(session)
    restaurant = await service.get_restaurant(restaurant_id)
    
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    
    return restaurant

@router.post("/restaurants", response_model=RestaurantResponse, status_code=201)
async def create_restaurant(
    restaurant: RestaurantCreate,
    session: AsyncSession = Depends(get_db_session),
    current_user = Depends(require_role("RESTAURANT"))
):
    """
    Create new restaurant.
    
    Requires RESTAURANT role.
    """
    service = RestaurantService(session)
    return await service.create_restaurant(restaurant.dict(), current_user.id)
```

### API Versioning Strategy

```python
# src/app/api/v1/__init__.py

"""
API Version 1

Breaking changes require new version (v2, v3, etc.)
Additive changes (new fields, endpoints) maintain backward compatibility
"""

from fastapi import APIRouter

from .routes import restaurants, orders, users, tracking

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(restaurants.router, tags=["restaurants"])
api_router.include_router(orders.router, tags=["orders"])
api_router.include_router(users.router, tags=["users"])
api_router.include_router(tracking.router, tags=["tracking"])

# Future versions
# from .v2 import api_router as api_v2_router
```

### URL Structure Standards

```
GET    /api/v1/restaurants              # List resources
GET    /api/v1/restaurants/{id}         # Get specific resource
POST   /api/v1/restaurants              # Create resource
PATCH  /api/v1/restaurants/{id}         # Update resource (partial)
DELETE /api/v1/restaurants/{id}         # Delete resource

GET    /api/v1/orders/{id}/track        # Resource-specific actions
POST   /api/v1/orders/{id}/cancel       # State transitions
```

---

## Request Validation

### Pydantic Schemas

```python
# src/app/api/schemas/common.py

from pydantic import BaseModel, Field, validator
from typing import Optional, List
from datetime import datetime

class BaseRequest(BaseModel):
    """Base class for all request schemas."""
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }

class PaginatedResponse(BaseModel):
    """Standard paginated response."""
    
    data: List[dict]
    pagination: dict = Field(..., description="Pagination metadata")
    total_count: Optional[int] = Field(None, description="Total items (optional)")

class ErrorResponse(BaseModel):
    """Standard error response."""
    
    error: dict = Field(..., description="Error details")
```

### Restaurant Schemas

```python
# src/app/api/schemas/restaurants.py

from pydantic import BaseModel, Field, conint, validator
from typing import Optional, List

class RestaurantCreate(BaseModel):
    """Schema for creating restaurants."""
    
    name: str = Field(..., min_length=3, max_length=255, description="Restaurant name")
    cuisine: str = Field(..., min_length=3, max_length=50, description="Cuisine type")
    location: str = Field(..., min_length=5, max_length=500, description="Address")
    phone: Optional[str] = Field(None, regex=r'^\+?[\d\s\-\(\)]+$', description="Phone number")
    email: Optional[str] = Field(None, regex=r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')
    
    @validator('name')
    def validate_name(cls, v):
        """Prevent injection attacks."""
        forbidden_chars = ['<', '>', '"', "'", ';', '--']
        if any(char in v for char in forbidden_chars):
            raise ValueError('Name contains invalid characters')
        return v.strip()

class RestaurantResponse(BaseModel):
    """Schema for restaurant responses."""
    
    id: int
    name: str
    cuisine: str
    location: str
    phone: Optional[str]
    email: Optional[str]
    is_open: bool
    rating: Optional[float] = Field(None, ge=0.0, le=5.0)
    created_at: datetime
    
    class Config:
        from_attributes = True

class MenuItemResponse(BaseModel):
    """Schema for menu item responses."""
    
    id: int
    name: str
    description: Optional[str]
    price: float = Field(..., gt=0)
    category: str
    is_available: bool
    image_url: Optional[str]
```

### Order Schemas

```python
# src/app/api/schemas/orders.py

from pydantic import BaseModel, Field, conint, validator
from typing import List, Optional
from datetime import datetime
from enum import Enum

class OrderStatus(str, Enum):
    """Order status enumeration."""
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    PREPARING = "PREPARING"
    READY = "READY"
    PICKED_UP = "PICKED_UP"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"

class OrderItem(BaseModel):
    """Schema for order items."""
    
    menu_item_id: int = Field(..., gt=0)
    quantity: int = Field(..., gt=0, le=50)
    special_instructions: Optional[str] = Field(None, max_length=200)

class OrderCreate(BaseModel):
    """Schema for creating orders."""
    
    restaurant_id: int = Field(..., gt=0)
    items: List[OrderItem] = Field(..., min_items=1, max_items=50)
    delivery_address: str = Field(..., min_length=10, max_length=500)
    special_instructions: Optional[str] = Field(None, max_length=500)
    
    @validator('items')
    def validate_items(cls, v):
        """Ensure no duplicate menu items."""
        item_ids = [item.menu_item_id for item in v]
        if len(item_ids) != len(set(item_ids)):
            raise ValueError('Duplicate menu items not allowed')
        return v

class OrderResponse(BaseModel):
    """Schema for order responses."""
    
    id: int
    customer_id: str
    restaurant_id: int
    status: OrderStatus
    items: List[dict]  # Simplified for response
    total_amount: float
    delivery_address: str
    special_instructions: Optional[str]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True
```

---

## Error Handling

### Custom Exceptions

```python
# src/app/api/exceptions.py

from fastapi import HTTPException
from typing import Dict, Any, Optional

class APIError(Exception):
    """Base exception for API errors."""
    
    def __init__(
        self,
        code: str,
        message: str,
        http_status: int = 500,
        details: Optional[Dict[str, Any]] = None
    ):
        self.code = code
        self.message = message
        self.http_status = http_status
        self.details = details or {}
        super().__init__(self.message)

class ValidationError(APIError):
    """Request validation error."""
    def __init__(self, message: str, details: Optional[Dict] = None):
        super().__init__(
            code="VALIDATION_ERROR",
            message=message,
            http_status=400,
            details=details
        )

class NotFoundError(APIError):
    """Resource not found error."""
    def __init__(self, resource: str, resource_id: Any):
        super().__init__(
            code=f"{resource.upper()}_NOT_FOUND",
            message=f"{resource.title()} not found",
            http_status=404,
            details={"resource_id": resource_id}
        )

class PermissionDeniedError(APIError):
    """Permission denied error."""
    def __init__(self, message: str = "Permission denied"):
        super().__init__(
            code="PERMISSION_DENIED",
            message=message,
            http_status=403
        )

class BusinessLogicError(APIError):
    """Business logic violation error."""
    def __init__(self, code: str, message: str, details: Optional[Dict] = None):
        super().__init__(
            code=code,
            message=message,
            http_status=400,
            details=details
        )
```

### Exception Handlers

```python
# src/app/api/error_handlers.py

from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, DataError
import logging

from .exceptions import APIError

logger = logging.getLogger(__name__)

async def api_error_handler(request: Request, exc: APIError) -> JSONResponse:
    """Handle custom API errors."""
    
    logger.warning(
        "api_error",
        error_code=exc.code,
        error_message=exc.message,
        status_code=exc.http_status,
        details=exc.details,
        path=request.url.path,
        method=request.method
    )
    
    return JSONResponse(
        status_code=exc.http_status,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
                "request_id": getattr(request.state, 'request_id', None)
            }
        }
    )

async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Handle FastAPI HTTP exceptions."""
    
    logger.warning(
        "http_exception",
        status_code=exc.status_code,
        detail=exc.detail,
        path=request.url.path,
        method=request.method
    )
    
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": f"HTTP_{exc.status_code}",
                "message": exc.detail,
                "request_id": getattr(request.state, 'request_id', None)
            }
        }
    )

async def database_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    """Handle database integrity errors."""
    
    logger.error(
        "database_integrity_error",
        error=str(exc),
        path=request.url.path,
        method=request.method
    )
    
    return JSONResponse(
        status_code=400,
        content={
            "error": {
                "code": "DATABASE_INTEGRITY_ERROR",
                "message": "Data integrity violation",
                "request_id": getattr(request.state, 'request_id', None)
            }
        }
    )

async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Handle Pydantic validation errors."""
    
    logger.warning(
        "validation_error",
        error=str(exc),
        path=request.url.path,
        method=request.method
    )
    
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Request validation failed",
                "details": str(exc),
                "request_id": getattr(request.state, 'request_id', None)
            }
        }
    )

# Register handlers in main app
def register_error_handlers(app):
    """Register all error handlers."""
    app.add_exception_handler(APIError, api_error_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(IntegrityError, database_error_handler)
    app.add_exception_handler(Exception, validation_error_handler)  # Catch-all
```

---

## Pagination Implementation

### Cursor-Based Pagination

```python
# src/app/api/pagination.py

import base64
import json
from typing import Dict, Any, Optional, List
from pydantic import BaseModel

class CursorParams(BaseModel):
    """Parameters for cursor-based pagination."""
    
    cursor: Optional[str] = None
    limit: int = 20  # Default page size
    
    class Config:
        validate_assignment = True
    
    @property
    def decoded_cursor(self) -> Optional[Dict[str, Any]]:
        """Decode cursor from base64 JSON."""
        if not self.cursor:
            return None
        
        try:
            decoded = base64.b64decode(self.cursor).decode('utf-8')
            return json.loads(decoded)
        except (ValueError, json.JSONDecodeError):
            raise ValueError("Invalid cursor format")

class PaginatedResponse(BaseModel):
    """Standard paginated response format."""
    
    data: List[Any]
    pagination: Dict[str, Any]
    
    @classmethod
    def create(
        cls,
        data: List[Any],
        limit: int,
        next_cursor: Optional[str] = None,
        has_more: bool = False,
        total_count: Optional[int] = None
    ) -> 'PaginatedResponse':
        """Create paginated response."""
        
        pagination = {
            "limit": limit,
            "has_more": has_more,
            "next_cursor": next_cursor
        }
        
        if total_count is not None:
            pagination["total_count"] = total_count
        
        return cls(data=data, pagination=pagination)

def encode_cursor(value: Any) -> str:
    """
    Encode cursor value as base64 JSON.
    
    Args:
        value: Value to encode (typically ID or composite key)
    
    Returns:
        Base64 encoded cursor string
    """
    cursor_data = {"value": value}
    json_str = json.dumps(cursor_data, sort_keys=True)
    return base64.b64encode(json_str.encode('utf-8')).decode('utf-8')

def decode_cursor(cursor: str) -> Any:
    """
    Decode cursor from base64 JSON.
    
    Args:
        cursor: Base64 encoded cursor string
    
    Returns:
        Decoded cursor value
    """
    try:
        json_str = base64.b64decode(cursor).decode('utf-8')
        cursor_data = json.loads(json_str)
        return cursor_data["value"]
    except (ValueError, json.JSONDecodeError) as e:
        raise ValueError(f"Invalid cursor: {e}")
```

### Usage in Routes

```python
# src/app/api/v1/routes/orders.py

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional

from ...pagination import CursorParams, PaginatedResponse, encode_cursor
from ...services import OrderService

router = APIRouter()

@router.get("/orders", response_model=PaginatedResponse)
async def list_orders(
    cursor: Optional[str] = Query(None, description="Pagination cursor"),
    limit: int = Query(20, ge=1, le=100, description="Page size"),
    session: AsyncSession = Depends(get_db_session),
    current_user = Depends(get_current_user)
):
    """
    List customer orders with cursor pagination.
    
    Returns orders in descending chronological order.
    """
    
    # Parse pagination parameters
    pagination = CursorParams(cursor=cursor, limit=limit)
    
    service = OrderService(session)
    orders, has_more = await service.list_customer_orders(
        customer_id=current_user.id,
        cursor_value=pagination.decoded_cursor.get('value') if pagination.decoded_cursor else None,
        limit=limit
    )
    
    # Create next cursor if more results exist
    next_cursor = None
    if has_more and orders:
        next_cursor = encode_cursor(orders[-1].id)
    
    return PaginatedResponse.create(
        data=orders,
        limit=limit,
        next_cursor=next_cursor,
        has_more=has_more
    )
```

---

## OpenAPI Documentation

### FastAPI Configuration

```python
# src/app/main.py

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

app = FastAPI(
    title="SwiftEats API",
    description="""
    High-performance food delivery platform API.
    
    ## Features
    
    - Real-time order tracking with GPS
    - Restaurant menu caching (<200ms P99)
    - Idempotent order placement
    - Role-based access control
    
    ## Performance Targets
    
    - Menu fetch: <200ms P99
    - Order placement: <3s end-to-end
    - GPS latency: <2s from driver to customer
    """,
    version="1.0.0",
    contact={
        "name": "SwiftEats Team",
        "email": "api@swifteats.com"
    },
    license_info={
        "name": "MIT"
    }
)

# Custom OpenAPI schema
def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    
    openapi_schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
        contact=app.contact,
        license_info=app.license_info
    )
    
    # Add security schemes
    openapi_schema["components"]["securitySchemes"] = {
        "BearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT"
        }
    }
    
    # Apply security globally
    openapi_schema["security"] = [{"BearerAuth": []}]
    
    app.openapi_schema = openapi_schema
    return app.openapi_schema

app.openapi = custom_openapi
```

### Schema Examples and Validation

```python
# src/app/api/schemas/examples.py

from .orders import OrderCreate, OrderResponse
from .restaurants import RestaurantCreate, RestaurantResponse

# Request examples
ORDER_CREATE_EXAMPLE = {
    "restaurant_id": 1,
    "items": [
        {
            "menu_item_id": 1,
            "quantity": 2,
            "special_instructions": "Extra spicy"
        }
    ],
    "delivery_address": "123 Main St, Mumbai, Maharashtra 400001",
    "special_instructions": "Ring doorbell twice"
}

RESTAURANT_CREATE_EXAMPLE = {
    "name": "Spice Garden",
    "cuisine": "Indian",
    "location": "Andheri West, Mumbai",
    "phone": "+91-22-1234-5678",
    "email": "contact@spicegarden.com"
}

# Update schemas with examples
OrderCreate.Config.schema_extra = {"example": ORDER_CREATE_EXAMPLE}
RestaurantCreate.Config.schema_extra = {"example": RESTAURANT_CREATE_EXAMPLE}
```

---

## Security Implementation

### Security Headers Middleware

```python
# src/app/api/middleware/security.py

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security headers to all responses."""
    
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        
        # Prevent MIME type sniffing
        response.headers["X-Content-Type-Options"] = "nosniff"
        
        # Prevent clickjacking
        response.headers["X-Frame-Options"] = "DENY"
        
        # Enable XSS protection
        response.headers["X-XSS-Protection"] = "1; mode=block"
        
        # Enforce HTTPS
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        
        # Content Security Policy
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'"
        )
        
        # Prevent referrer leakage
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        
        return response
```

### CORS Configuration

```python
# src/app/main.py

from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://swifteats.com", "https://app.swifteats.com"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    max_age=86400  # 24 hours
)
```

---

## Testing Requirements

### API Tests

```python
# tests/api/test_restaurants.py

import pytest
from httpx import AsyncClient
from fastapi import status

@pytest.mark.asyncio
async def test_list_restaurants_success(client: AsyncClient):
    """Test successful restaurant listing."""
    response = await client.get("/api/v1/restaurants")
    
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "data" in data
    assert "pagination" in data
    assert isinstance(data["data"], list)

@pytest.mark.asyncio
async def test_get_restaurant_success(client: AsyncClient, test_restaurant):
    """Test successful restaurant retrieval."""
    response = await client.get(f"/api/v1/restaurants/{test_restaurant.id}")
    
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["id"] == test_restaurant.id
    assert data["name"] == test_restaurant.name

@pytest.mark.asyncio
async def test_get_restaurant_not_found(client: AsyncClient):
    """Test restaurant not found error."""
    response = await client.get("/api/v1/restaurants/99999")
    
    assert response.status_code == status.HTTP_404_NOT_FOUND
    error = response.json()["error"]
    assert error["code"] == "RESTAURANT_NOT_FOUND"

@pytest.mark.asyncio
async def test_create_restaurant_unauthorized(client: AsyncClient):
    """Test restaurant creation requires authentication."""
    restaurant_data = {
        "name": "Test Restaurant",
        "cuisine": "Italian",
        "location": "Test Location"
    }
    
    response = await client.post("/api/v1/restaurants", json=restaurant_data)
    assert response.status_code == status.HTTP_401_UNAUTHORIZED

@pytest.mark.asyncio
async def test_pagination_cursor_based(client: AsyncClient, auth_headers):
    """Test cursor-based pagination."""
    # First page
    response = await client.get("/api/v1/orders?limit=5", headers=auth_headers)
    assert response.status_code == status.HTTP_200_OK
    
    data = response.json()
    assert len(data["data"]) <= 5
    assert "pagination" in data
    
    pagination = data["pagination"]
    assert "has_more" in pagination
    assert "next_cursor" in pagination
    assert "limit" in pagination

@pytest.mark.asyncio
async def test_error_response_format(client: AsyncClient):
    """Test error responses follow standard format."""
    response = await client.get("/api/v1/restaurants/invalid-id")
    
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
    error = response.json()["error"]
    
    required_fields = ["code", "message", "request_id"]
    for field in required_fields:
        assert field in error
```

### Schema Validation Tests

```python
# tests/api/test_schemas.py

import pytest
from pydantic import ValidationError

def test_order_create_valid():
    """Test valid order creation schema."""
    from ..api.schemas.orders import OrderCreate
    
    order_data = {
        "restaurant_id": 1,
        "items": [
            {
                "menu_item_id": 1,
                "quantity": 2
            }
        ],
        "delivery_address": "123 Main St, Valid City, State 12345"
    }
    
    order = OrderCreate(**order_data)
    assert order.restaurant_id == 1
    assert len(order.items) == 1

def test_order_create_invalid_duplicate_items():
    """Test rejection of duplicate menu items."""
    from ..api.schemas.orders import OrderCreate
    
    order_data = {
        "restaurant_id": 1,
        "items": [
            {"menu_item_id": 1, "quantity": 1},
            {"menu_item_id": 1, "quantity": 2}  # Duplicate
        ],
        "delivery_address": "123 Main St, City, State 12345"
    }
    
    with pytest.raises(ValidationError) as exc_info:
        OrderCreate(**order_data)
    
    assert "Duplicate menu items not allowed" in str(exc_info.value)

def test_restaurant_create_invalid_name():
    """Test rejection of invalid restaurant name."""
    from ..api.schemas.restaurants import RestaurantCreate
    
    restaurant_data = {
        "name": "Invalid <script> Name",
        "cuisine": "Test",
        "location": "Test Location"
    }
    
    with pytest.raises(ValidationError) as exc_info:
        RestaurantCreate(**restaurant_data)
    
    assert "invalid characters" in str(exc_info.value).lower()
```

### OpenAPI Contract Tests

```python
# tests/api/test_openapi.py

import pytest
from fastapi.testclient import TestClient

def test_openapi_schema_valid(client: TestClient):
    """Test OpenAPI schema is valid."""
    response = client.get("/openapi.json")
    assert response.status_code == 200
    
    schema = response.json()
    assert "openapi" in schema
    assert "info" in schema
    assert "paths" in schema

def test_openapi_endpoints_documented(client: TestClient):
    """Test all endpoints are documented in OpenAPI."""
    response = client.get("/openapi.json")
    schema = response.json()
    
    paths = schema["paths"]
    
    # Check critical endpoints are documented
    required_endpoints = [
        "/api/v1/restaurants",
        "/api/v1/orders",
        "/api/v1/auth/login"
    ]
    
    for endpoint in required_endpoints:
        assert endpoint in paths, f"Endpoint {endpoint} not documented"

def test_openapi_security_schemes(client: TestClient):
    """Test security schemes are properly defined."""
    response = client.get("/openapi.json")
    schema = response.json()
    
    security_schemes = schema["components"]["securitySchemes"]
    assert "BearerAuth" in security_schemes
    
    bearer_auth = security_schemes["BearerAuth"]
    assert bearer_auth["type"] == "http"
    assert bearer_auth["scheme"] == "bearer"
```

---

## Code Review Checklist

- [ ] **REST Conventions**: Do endpoints follow RESTful naming and HTTP methods?
- [ ] **Versioning**: Are all endpoints properly versioned (/api/v1/)?
- [ ] **Validation**: Are all inputs validated with Pydantic schemas?
- [ ] **Error Handling**: Do errors follow standard response format?
- [ ] **Pagination**: Do list endpoints implement cursor-based pagination?
- [ ] **Authentication**: Are protected endpoints secured with proper dependencies?
- [ ] **OpenAPI**: Are endpoints documented with examples and responses?
- [ ] **Security**: Are security headers and CORS properly configured?
- [ ] **SQL Injection**: Are all database queries parameterized?
- [ ] **Idempotency**: Do POST operations support idempotency keys where needed?
- [ ] **Testing**: Are API endpoints tested with success and error cases?

---

## Performance Targets

- API response time: <200ms P99 for cached endpoints
- Validation overhead: <10ms per request
- Error handling: <5ms overhead
- OpenAPI generation: <1s for schema

---

## File Structure

```
src/app/api/
├── __init__.py
├── exceptions.py           # Custom API exceptions
├── error_handlers.py       # Exception handlers
├── pagination.py           # Pagination utilities
├── middleware/
│   ├── __init__.py
│   └── security.py         # Security headers
├── schemas/
│   ├── __init__.py
│   ├── common.py           # Base schemas
│   ├── restaurants.py      # Restaurant schemas
│   ├── orders.py           # Order schemas
│   ├── users.py            # User schemas
│   └── examples.py         # Schema examples
└── v1/
    ├── __init__.py
    └── routes/
        ├── __init__.py
        ├── restaurants.py  # Restaurant endpoints
        ├── orders.py       # Order endpoints
        ├── users.py        # User endpoints
        └── tracking.py     # Tracking endpoints
```

---

**Dependencies**: shared (middleware, logging), all modules (service integration)  
**Performance Target**: <200ms P99 API response time  
**Compatibility Target**: Backward compatible within major version