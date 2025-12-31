# Restaurants Module Guidelines

**Scope**: Restaurant management, menu caching, availability checks, operating hours  
**Applies to**: `src/app/modules/restaurants/` directory and related files  
**Dependencies**: shared (cache, database), users (restaurant owners)  
**Last Updated**: 2025-12-30

---

## Purpose & Responsibilities

### Core Responsibilities
- Manage restaurant metadata and operating hours
- Handle menu versioning and caching
- Provide availability status checks
- Support menu updates with cache invalidation
- Enable restaurant discovery and filtering

### Boundaries
- **Owns**: Restaurant, Menu, MenuItem, RestaurantHours entities and business logic
- **Collaborates with**: Shared cache service (Redis), Users (restaurant authentication)
- **Does not handle**: Order processing, payment handling, customer management

---

## Database Design

### Schema Structure

```sql
-- Restaurants table
CREATE TABLE restaurants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL REFERENCES users(id),
    name VARCHAR(255) NOT NULL,
    cuisine VARCHAR(100) NOT NULL,
    location VARCHAR(255) NOT NULL,
    latitude DECIMAL(10, 8),
    longitude DECIMAL(11, 8),
    is_open BOOLEAN NOT NULL DEFAULT false,
    rating DECIMAL(3, 2) CHECK (rating >= 0 AND rating <= 5),
    avg_delivery_time INTEGER, -- minutes
    menu_version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Restaurant operating hours
CREATE TABLE restaurant_hours (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    restaurant_id UUID NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
    day_of_week INTEGER NOT NULL CHECK (day_of_week >= 0 AND day_of_week <= 6), -- 0=Monday
    open_time TIME NOT NULL,
    close_time TIME NOT NULL,
    is_closed BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(restaurant_id, day_of_week)
);

-- Menus table (versioned)
CREATE TABLE menus (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    restaurant_id UUID NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    version INTEGER NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(restaurant_id, version)
);

-- Menu items
CREATE TABLE menu_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    menu_id UUID NOT NULL REFERENCES menus(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    price DECIMAL(10, 2) NOT NULL CHECK (price > 0),
    image_url VARCHAR(500),
    category VARCHAR(100),
    is_available BOOLEAN NOT NULL DEFAULT true,
    sort_order INTEGER DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
```

### Performance Indexes

```sql
-- Restaurant discovery and filtering
CREATE INDEX idx_restaurants_location_cuisine ON restaurants(location, cuisine);
CREATE INDEX idx_restaurants_open_rating ON restaurants(is_open, rating DESC) WHERE is_open = true;

-- Operating hours queries
CREATE INDEX idx_restaurant_hours_restaurant_day ON restaurant_hours(restaurant_id, day_of_week);

-- Menu queries
CREATE INDEX idx_menus_restaurant_active ON menus(restaurant_id, is_active) WHERE is_active = true;
CREATE INDEX idx_menu_items_menu_available ON menu_items(menu_id, is_available) WHERE is_available = true;

-- Pagination support
CREATE INDEX idx_restaurants_created ON restaurants(created_at DESC);
```

---

## Caching Strategy

### Cache-Aside Pattern Implementation

```python
# src/app/modules/restaurants/services/menu_service.py

import json
import logging
from typing import Optional, Dict, Any
from datetime import datetime

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

logger = logging.getLogger(__name__)

class MenuService:
    def __init__(self, session: AsyncSession, redis: Redis):
        self.session = session
        self.redis = redis
    
    async def get_restaurant_menu(self, restaurant_id: str) -> Dict[str, Any]:
        """
        Fetch restaurant menu using cache-aside pattern.
        
        Cache key format: menu:{restaurant_id}:v{version}
        TTL: 1 hour
        """
        # Get restaurant metadata (includes current menu version)
        restaurant = await self._get_restaurant(restaurant_id)
        if not restaurant:
            raise RestaurantNotFoundError(f"Restaurant {restaurant_id} not found")
        
        cache_key = f"menu:{restaurant_id}:v{restaurant.menu_version}"
        
        # Try cache first
        cached_menu = await self.redis.get(cache_key)
        if cached_menu:
            logger.info("Menu cache hit", extra={
                "restaurant_id": restaurant_id,
                "cache_key": cache_key,
                "menu_version": restaurant.menu_version
            })
            return json.loads(cached_menu)
        
        # Cache miss: fetch from database
        logger.info("Menu cache miss", extra={
            "restaurant_id": restaurant_id,
            "cache_key": cache_key
        })
        
        menu_data = await self._fetch_menu_from_db(restaurant_id)
        
        # Store in cache
        await self.redis.set(
            cache_key,
            json.dumps(menu_data),
            ex=3600  # 1 hour TTL
        )
        
        return menu_data
    
    async def _get_restaurant(self, restaurant_id: str) -> Optional[object]:
        """Fetch restaurant metadata."""
        result = await self.session.execute(
            select(Restaurant).where(Restaurant.id == restaurant_id)
        )
        return result.scalar_one_or_none()
    
    async def _fetch_menu_from_db(self, restaurant_id: str) -> Dict[str, Any]:
        """Fetch active menu and items from database."""
        # Get active menu
        menu_result = await self.session.execute(
            select(Menu).where(
                Menu.restaurant_id == restaurant_id,
                Menu.is_active == True
            )
        )
        menu = menu_result.scalar_one_or_none()
        
        if not menu:
            raise MenuNotFoundError(f"No active menu for restaurant {restaurant_id}")
        
        # Get menu items
        items_result = await self.session.execute(
            select(MenuItem).where(
                MenuItem.menu_id == menu.id,
                MenuItem.is_available == True
            ).order_by(MenuItem.sort_order, MenuItem.name)
        )
        items = items_result.scalars().all()
        
        return {
            "restaurant_id": restaurant_id,
            "menu_id": menu.id,
            "version": menu.version,
            "name": menu.name,
            "items": [
                {
                    "id": item.id,
                    "name": item.name,
                    "description": item.description,
                    "price": float(item.price),
                    "category": item.category,
                    "image_url": item.image_url,
                    "is_available": item.is_available
                }
                for item in items
            ]
        }
```

### Cache Invalidation Strategy

```python
# src/app/modules/restaurants/services/menu_service.py

class MenuService:
    async def update_menu(self, restaurant_id: str, updates: Dict[str, Any]) -> None:
        """
        Update menu items and increment version for cache invalidation.
        
        Invalidation strategy: Version increment (better than key deletion)
        """
        # Get restaurant
        restaurant = await self._get_restaurant(restaurant_id)
        if not restaurant:
            raise RestaurantNotFoundError(f"Restaurant {restaurant_id} not found")
        
        # Update menu items
        for item_update in updates.get("items", []):
            item_id = item_update["id"]
            item = await self.session.get(MenuItem, item_id)
            if item:
                for field, value in item_update.items():
                    if field != "id" and hasattr(item, field):
                        setattr(item, field, value)
                item.updated_at = datetime.utcnow()
        
        # Increment menu version (invalidates old cache keys)
        restaurant.menu_version += 1
        restaurant.updated_at = datetime.utcnow()
        
        await self.session.commit()
        
        # Log version change for monitoring
        logger.info("Menu version incremented", extra={
            "restaurant_id": restaurant_id,
            "new_version": restaurant.menu_version,
            "updated_items": len(updates.get("items", []))
        })
        
        # Optional: Publish event for real-time updates
        await self._publish_menu_update_event(restaurant_id, restaurant.menu_version)
    
    async def _publish_menu_update_event(self, restaurant_id: str, new_version: int) -> None:
        """Publish menu update event to Redis pub/sub."""
        event = {
            "restaurant_id": restaurant_id,
            "new_version": new_version,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        await self.redis.publish(
            f"menu.updated.{restaurant_id}",
            json.dumps(event)
        )
```

---

## Availability Management

### Operating Hours Logic

```python
# src/app/modules/restaurants/services/availability_service.py

from datetime import datetime, time
from typing import Optional

class AvailabilityService:
    def __init__(self, session: AsyncSession, redis: Redis):
        self.session = session
        self.redis = redis
    
    async def is_restaurant_open(self, restaurant_id: str) -> bool:
        """
        Check if restaurant is currently open.
        
        Cache key: restaurant:{id}:status
        TTL: 5 minutes
        """
        cache_key = f"restaurant:{restaurant_id}:status"
        
        # Try cache first
        cached_status = await self.redis.get(cache_key)
        if cached_status is not None:
            return cached_status == "open"
        
        # Cache miss: calculate from database
        is_open = await self._calculate_open_status(restaurant_id)
        
        # Cache result
        await self.redis.set(
            cache_key,
            "open" if is_open else "closed",
            ex=300  # 5 minutes TTL
        )
        
        return is_open
    
    async def _calculate_open_status(self, restaurant_id: str) -> bool:
        """Calculate if restaurant is open based on current time and hours."""
        now = datetime.now()
        current_day = now.weekday()  # 0=Monday, 6=Sunday
        current_time = now.time()
        
        # Get today's hours
        result = await self.session.execute(
            select(RestaurantHours).where(
                RestaurantHours.restaurant_id == restaurant_id,
                RestaurantHours.day_of_week == current_day,
                RestaurantHours.is_closed == False
            )
        )
        hours = result.scalar_one_or_none()
        
        if not hours:
            return False
        
        # Check if current time is within operating hours
        return hours.open_time <= current_time <= hours.close_time
    
    async def get_restaurant_status(self, restaurant_id: str) -> Dict[str, Any]:
        """Get detailed restaurant status including next open time."""
        is_open = await self.is_restaurant_open(restaurant_id)
        
        if is_open:
            return {
                "is_open": True,
                "status": "open"
            }
        
        # Calculate next open time
        next_open = await self._calculate_next_open_time(restaurant_id)
        
        return {
            "is_open": False,
            "status": "closed",
            "next_open": next_open.isoformat() if next_open else None
        }
    
    async def _calculate_next_open_time(self, restaurant_id: str) -> Optional[datetime]:
        """Calculate when restaurant opens next."""
        now = datetime.now()
        current_day = now.weekday()
        
        # Check remaining days of week
        for day_offset in range(7):
            check_day = (current_day + day_offset) % 7
            
            result = await self.session.execute(
                select(RestaurantHours).where(
                    RestaurantHours.restaurant_id == restaurant_id,
                    RestaurantHours.day_of_week == check_day,
                    RestaurantHours.is_closed == False
                )
            )
            hours = result.scalar_one_or_none()
            
            if hours:
                if day_offset == 0 and hours.open_time > now.time():
                    # Opens later today
                    next_open = datetime.combine(now.date(), hours.open_time)
                elif day_offset > 0:
                    # Opens on future day
                    next_date = now.date() + timedelta(days=day_offset)
                    next_open = datetime.combine(next_date, hours.open_time)
                else:
                    continue
                
                return next_open
        
        return None  # No hours configured
```

---

## API Design

### REST Endpoints

```python
# src/app/modules/restaurants/api/routes.py

from fastapi import APIRouter, Depends, Query
from typing import List, Optional

router = APIRouter()

@router.get("/restaurants")
async def list_restaurants(
    cuisine: Optional[str] = Query(None),
    location: Optional[str] = Query(None),
    is_open: Optional[bool] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    cursor: Optional[str] = Query(None),
    service: RestaurantService = Depends(get_restaurant_service)
) -> Dict[str, Any]:
    """List restaurants with filtering and pagination."""
    return await service.list_restaurants(
        filters={"cuisine": cuisine, "location": location, "is_open": is_open},
        limit=limit,
        cursor=cursor
    )

@router.get("/restaurants/{restaurant_id}")
async def get_restaurant(
    restaurant_id: str,
    service: RestaurantService = Depends(get_restaurant_service)
) -> Dict[str, Any]:
    """Get restaurant details."""
    return await service.get_restaurant(restaurant_id)

@router.get("/restaurants/{restaurant_id}/menu")
async def get_restaurant_menu(
    restaurant_id: str,
    service: MenuService = Depends(get_menu_service)
) -> Dict[str, Any]:
    """Get restaurant menu (cached)."""
    return await service.get_restaurant_menu(restaurant_id)

@router.get("/restaurants/{restaurant_id}/status")
async def get_restaurant_status(
    restaurant_id: str,
    service: AvailabilityService = Depends(get_availability_service)
) -> Dict[str, Any]:
    """Get restaurant availability status."""
    return await service.get_restaurant_status(restaurant_id)
```

### Request/Response Schemas

```python
# src/app/modules/restaurants/api/schemas.py

from pydantic import BaseModel
from typing import List, Optional
from decimal import Decimal

class RestaurantResponse(BaseModel):
    id: str
    name: str
    cuisine: str
    location: str
    latitude: Optional[float]
    longitude: Optional[float]
    is_open: bool
    rating: Optional[float]
    avg_delivery_time: Optional[int]

class MenuItemResponse(BaseModel):
    id: str
    name: str
    description: Optional[str]
    price: Decimal
    category: Optional[str]
    image_url: Optional[str]
    is_available: bool

class MenuResponse(BaseModel):
    restaurant_id: str
    menu_id: str
    version: int
    name: str
    items: List[MenuItemResponse]

class RestaurantStatusResponse(BaseModel):
    is_open: bool
    status: str
    next_open: Optional[str]  # ISO format datetime
```

---

## Testing Requirements

### Unit Tests

```python
# tests/unit/test_menu_service.py

import pytest
from unittest.mock import AsyncMock, MagicMock
import json

@pytest.mark.asyncio
async def test_get_menu_cache_hit():
    """Test menu fetch from cache."""
    session_mock = AsyncMock()
    redis_mock = AsyncMock()
    
    service = MenuService(session_mock, redis_mock)
    
    # Mock cache hit
    cached_data = {"restaurant_id": "rest_1", "items": []}
    redis_mock.get.return_value = json.dumps(cached_data)
    
    result = await service.get_restaurant_menu("rest_1")
    
    assert result == cached_data
    redis_mock.get.assert_called_once_with("menu:rest_1:v1")  # Assuming version 1
    session_mock.execute.assert_not_called()  # DB not accessed

@pytest.mark.asyncio
async def test_get_menu_cache_miss():
    """Test menu fetch from database and cache population."""
    session_mock = AsyncMock()
    redis_mock = AsyncMock()
    
    service = MenuService(session_mock, redis_mock)
    
    # Mock cache miss
    redis_mock.get.return_value = None
    
    # Mock restaurant lookup
    restaurant_mock = MagicMock()
    restaurant_mock.menu_version = 1
    session_mock.execute.return_value.scalar_one_or_none.return_value = restaurant_mock
    
    # Mock menu data
    menu_data = {"restaurant_id": "rest_1", "version": 1, "items": []}
    service._fetch_menu_from_db = AsyncMock(return_value=menu_data)
    
    result = await service.get_restaurant_menu("rest_1")
    
    assert result == menu_data
    redis_mock.set.assert_called_once()
    service._fetch_menu_from_db.assert_called_once()

@pytest.mark.asyncio
async def test_menu_update_increments_version():
    """Test menu update increments version for cache invalidation."""
    session_mock = AsyncMock()
    redis_mock = AsyncMock()
    
    service = MenuService(session_mock, redis_mock)
    
    # Mock restaurant
    restaurant_mock = MagicMock()
    restaurant_mock.menu_version = 5
    session_mock.get.return_value = restaurant_mock
    
    # Mock menu item
    item_mock = MagicMock()
    session_mock.get.return_value = item_mock
    
    updates = {"items": [{"id": "item_1", "price": 15.99}]}
    
    await service.update_menu("rest_1", updates)
    
    assert restaurant_mock.menu_version == 6  # Incremented
    session_mock.commit.assert_called_once()

@pytest.mark.asyncio
async def test_restaurant_open_status_caching():
    """Test restaurant status caching."""
    session_mock = AsyncMock()
    redis_mock = AsyncMock()
    
    service = AvailabilityService(session_mock, redis_mock)
    
    # Mock cache miss
    redis_mock.get.return_value = None
    
    # Mock database check (restaurant is open)
    service._calculate_open_status = AsyncMock(return_value=True)
    
    result = await service.is_restaurant_open("rest_1")
    
    assert result is True
    redis_mock.set.assert_called_once_with(
        "restaurant:rest_1:status",
        "open",
        ex=300
    )
```

### Integration Tests

```python
# tests/integration/test_restaurants_api.py

import pytest
import time
from httpx import AsyncClient

@pytest.mark.integration
async def test_menu_fetch_performance(client: AsyncClient):
    """Test menu fetch meets performance targets."""
    
    # First request (cache miss)
    start = time.perf_counter()
    response = await client.get("/api/v1/restaurants/rest_1/menu")
    first_latency = (time.perf_counter() - start) * 1000
    
    assert response.status_code == 200
    assert first_latency < 200  # Allow cache miss latency
    
    # Wait for cache to populate
    await asyncio.sleep(0.1)
    
    # Subsequent requests (cache hits)
    latencies = []
    for _ in range(10):
        start = time.perf_counter()
        response = await client.get("/api/v1/restaurants/rest_1/menu")
        latency = (time.perf_counter() - start) * 1000
        latencies.append(latency)
        assert response.status_code == 200
    
    # Verify cache hit performance
    avg_latency = sum(latencies) / len(latencies)
    max_latency = max(latencies)
    
    assert avg_latency < 10, f"Average cache hit latency {avg_latency}ms exceeds 10ms target"
    assert max_latency < 50, f"Max cache hit latency {max_latency}ms exceeds 50ms target"

@pytest.mark.integration
async def test_menu_update_invalidates_cache(client: AsyncClient):
    """Test menu update invalidates old cache entries."""
    
    # Get menu (populates cache)
    response1 = await client.get("/api/v1/restaurants/rest_1/menu")
    original_version = response1.json()["version"]
    
    # Update menu (should increment version)
    update_response = await client.patch(
        "/api/v1/restaurants/rest_1/menu",
        json={"items": [{"id": "item_1", "price": 15.99}]}
    )
    assert update_response.status_code == 200
    
    # Get menu again (should have new version)
    response2 = await client.get("/api/v1/restaurants/rest_1/menu")
    new_version = response2.json()["version"]
    
    assert new_version > original_version
```

---

## Code Review Checklist

- [ ] **Caching**: Is cache-aside pattern implemented correctly (check cache before DB)?
- [ ] **Invalidation**: Do menu updates increment version to invalidate old cache keys?
- [ ] **TTL**: Are appropriate TTLs set (menu: 1h, status: 5m)?
- [ ] **Indexes**: Are query patterns supported by database indexes?
- [ ] **Performance**: Do cached requests meet <10ms target?
- [ ] **Availability**: Does operating hours logic handle edge cases correctly?
- [ ] **Validation**: Are menu item prices and other fields properly validated?
- [ ] **Testing**: Are cache hit/miss scenarios tested? Is performance validated?

---

## Performance Targets

- Menu fetch (cache hit): <10ms
- Menu fetch (cache miss): <200ms (P99)
- Restaurant status check: <50ms
- Cache hit rate: >80%

---

## Monitoring & Observability

### Key Metrics

```python
# src/app/modules/restaurants/metrics.py

from prometheus_client import Counter, Histogram, Gauge

# Cache metrics
menu_cache_hits = Counter("menu_cache_hits_total", "Menu cache hits")
menu_cache_misses = Counter("menu_cache_misses_total", "Menu cache misses")
menu_cache_hit_ratio = Gauge("menu_cache_hit_ratio", "Menu cache hit ratio")

# Performance metrics
menu_fetch_duration = Histogram(
    "menu_fetch_duration_seconds",
    "Time to fetch menu",
    buckets=[0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0]
)

# Business metrics
menu_updates = Counter("menu_updates_total", "Menu updates")
restaurant_status_checks = Counter("restaurant_status_checks_total", "Status checks")
```

### Structured Logging

```json
{
  "timestamp": "2025-12-30T10:15:30Z",
  "level": "info",
  "module": "restaurants",
  "event": "menu_cache_hit",
  "request_id": "req_xyz789",
  "restaurant_id": "rest_1",
  "cache_key": "menu:rest_1:v42",
  "duration_ms": 5
}
```

---

## File Structure

```
src/app/modules/restaurants/
├── __init__.py
├── api/
│   ├── __init__.py
│   ├── routes.py          # FastAPI routes
│   └── schemas.py         # Pydantic schemas
├── domain/
│   ├── __init__.py
│   ├── restaurant.py      # Restaurant entity
│   ├── menu.py            # Menu entities
│   └── availability.py    # Operating hours logic
├── services/
│   ├── __init__.py
│   ├── restaurant_service.py  # Restaurant CRUD
│   ├── menu_service.py       # Menu caching and updates
│   └── availability_service.py # Open/closed status
├── exceptions.py          # Custom exceptions
├── metrics.py             # Prometheus metrics
└── migrations/
    └── versions/          # Alembic migrations
```

---

**Dependencies**: shared (cache, database), users (restaurant owners)  
**Performance Target**: <200ms P99 menu fetch  
**Cache Strategy**: Version-based invalidation, 1h TTL for menus