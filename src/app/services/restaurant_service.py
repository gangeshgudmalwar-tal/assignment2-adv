"""Restaurant service with menu caching."""

from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from src.app.models import Restaurant, MenuItem, User, UserRole
from src.app.cache.redis_client import AsyncRedisClient
from src.app.observability.logging import logger


class RestaurantService:
    """Business logic for restaurant operations."""
    
    def __init__(self, db_session: AsyncSession, redis_client: AsyncRedisClient):
        """
        Initialize service.
        
        Args:
            db_session: SQLAlchemy AsyncSession
            redis_client: AsyncRedisClient for caching
        """
        self.db = db_session
        self.cache = redis_client
    
    async def get_menu(self, restaurant_id: int) -> Optional[List[MenuItem]]:
        """
        Get restaurant menu with caching.
        
        Uses cache-aside pattern:
        1. Try Redis cache
        2. If miss, query database
        3. Cache result with 1-hour TTL
        
        Args:
            restaurant_id: Restaurant ID
            
        Returns:
            List of MenuItems or None if restaurant not found
        """
        cache_key = AsyncRedisClient.MENU_KEY_TEMPLATE.format(restaurant_id=restaurant_id)
        
        # Try cache
        cached_menu = await self.cache.get_json(cache_key)
        if cached_menu is not None:
            logger.info("menu_cache_hit", restaurant_id=restaurant_id)
            return cached_menu
        
        logger.info("menu_cache_miss", restaurant_id=restaurant_id)
        
        # Query database
        stmt = (
            select(MenuItem)
            .where(MenuItem.restaurant_id == restaurant_id)
            .order_by(MenuItem.id)
        )
        result = await self.db.execute(stmt)
        menu_items = result.scalars().all()
        
        if not menu_items:
            return []
        
        # Convert to dict for caching
        menu_data = [
            {
                "id": item.id,
                "name": item.name,
                "description": item.description,
                "price": str(item.price),
                "is_available": item.is_available,
            }
            for item in menu_items
        ]
        
        # Cache with 1-hour TTL
        await self.cache.set_json(
            cache_key,
            menu_data,
            ttl=AsyncRedisClient.TTL_MENU,
        )
        
        logger.info("menu_cached", restaurant_id=restaurant_id, item_count=len(menu_data))
        
        return menu_items
    
    async def check_availability(
        self,
        restaurant_id: int,
        items: List[dict],  # [{menu_item_id, quantity}, ...]
    ) -> bool:
        """
        Check if items are available in restaurant.
        
        Args:
            restaurant_id: Restaurant ID
            items: List of items to check
            
        Returns:
            True if all items available, False otherwise
        """
        if not items:
            return False
        
        menu_item_ids = [item["menu_item_id"] for item in items]
        
        # Query menu items
        stmt = (
            select(MenuItem)
            .where(
                MenuItem.restaurant_id == restaurant_id,
                MenuItem.id.in_(menu_item_ids),
            )
        )
        result = await self.db.execute(stmt)
        available_items = result.scalars().all()
        
        # Check all items exist and are available
        available_ids = {item.id for item in available_items if item.is_available}
        required_ids = set(menu_item_ids)
        
        if available_ids != required_ids:
            missing = required_ids - available_ids
            logger.warning(
                "menu_items_unavailable",
                restaurant_id=restaurant_id,
                missing_item_ids=list(missing),
            )
            return False
        
        return True
    
    async def get_restaurant(self, restaurant_id: int) -> Optional[Restaurant]:
        """
        Get restaurant details.
        
        Args:
            restaurant_id: Restaurant ID
            
        Returns:
            Restaurant or None
        """
        stmt = select(Restaurant).where(Restaurant.id == restaurant_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def invalidate_menu_cache(self, restaurant_id: int) -> bool:
        """
        Invalidate menu cache for restaurant.
        
        Called when menu is updated.
        
        Args:
            restaurant_id: Restaurant ID
            
        Returns:
            True if cache was deleted
        """
        cache_key = AsyncRedisClient.MENU_KEY_TEMPLATE.format(restaurant_id=restaurant_id)
        deleted = await self.cache.delete(cache_key)
        
        if deleted:
            logger.info("menu_cache_invalidated", restaurant_id=restaurant_id)
        
        return deleted
    
    async def get_restaurant_status(self, restaurant_id: int) -> Optional[dict]:
        """
        Get cached restaurant status (open/closed).
        
        Args:
            restaurant_id: Restaurant ID
            
        Returns:
            Dict with {is_open, opens_at, closes_at} or None
        """
        cache_key = AsyncRedisClient.RESTAURANT_STATUS_KEY_TEMPLATE.format(
            restaurant_id=restaurant_id
        )
        
        # Try cache
        cached_status = await self.cache.get_json(cache_key)
        if cached_status is not None:
            return cached_status
        
        # Query database
        restaurant = await self.get_restaurant(restaurant_id)
        if not restaurant:
            return None
        
        status = {
            "is_open": restaurant.is_open,
            "opens_at": restaurant.opens_at,
            "closes_at": restaurant.closes_at,
        }
        
        # Cache with 5-minute TTL
        await self.cache.set_json(
            cache_key,
            status,
            ttl=AsyncRedisClient.TTL_RESTAURANT_STATUS,
        )
        
        return status
