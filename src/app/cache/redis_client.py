"""Async Redis client wrapper for caching."""

import json
from typing import Optional, Any
import redis.asyncio as redis

from src.app.observability.logging import logger


class AsyncRedisClient:
    """Async Redis client wrapper with JSON serialization."""
    
    # Cache key templates
    MENU_KEY_TEMPLATE = "menu:{restaurant_id}"
    ORDER_KEY_TEMPLATE = "order:{order_id}"
    DRIVER_LOCATION_KEY_TEMPLATE = "driver:{driver_id}:location"
    IDEMPOTENCY_KEY_TEMPLATE = "idempotency:{key}"
    RESTAURANT_STATUS_KEY_TEMPLATE = "restaurant:{restaurant_id}:status"
    
    # TTL values (in seconds)
    TTL_MENU = 3600  # 1 hour
    TTL_RESTAURANT_STATUS = 300  # 5 minutes
    TTL_DRIVER_LOCATION = 300  # 5 minutes (max 5 min before refresh)
    TTL_IDEMPOTENCY = 86400  # 24 hours
    
    def __init__(self, redis_url: str = "redis://localhost:6379"):
        """
        Initialize Redis client.
        
        Args:
            redis_url: Redis connection URL
        """
        self.redis_url = redis_url
        self.client: Optional[redis.Redis] = None
    
    async def connect(self) -> None:
        """
        Connect to Redis.
        
        Should be called in application startup.
        """
        try:
            self.client = await redis.from_url(
                self.redis_url,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=5,
            )
            # Test connection
            await self.client.ping()
            logger.info("redis_connected", url=self.redis_url)
        except Exception as e:
            logger.error("redis_connection_failed", error=str(e), url=self.redis_url)
            raise
    
    async def close(self) -> None:
        """
        Close Redis connection.
        
        Should be called in application shutdown.
        """
        if self.client:
            await self.client.close()
            logger.info("redis_disconnected")
    
    async def get(self, key: str) -> Optional[str]:
        """
        Get string value from cache.
        
        Args:
            key: Cache key
            
        Returns:
            Value or None if not found
        """
        if not self.client:
            return None
        
        try:
            value = await self.client.get(key)
            return value
        except Exception as e:
            logger.error("cache_get_error", error=str(e), key=key)
            return None
    
    async def set(
        self,
        key: str,
        value: str,
        ttl: int = 3600,
    ) -> bool:
        """
        Set string value in cache with TTL.
        
        Args:
            key: Cache key
            value: String value
            ttl: Time-to-live in seconds
            
        Returns:
            True on success
        """
        if not self.client:
            return False
        
        try:
            await self.client.setex(key, ttl, value)
            return True
        except Exception as e:
            logger.error("cache_set_error", error=str(e), key=key)
            return False
    
    async def delete(self, key: str) -> bool:
        """
        Delete key from cache.
        
        Args:
            key: Cache key
            
        Returns:
            True if key existed
        """
        if not self.client:
            return False
        
        try:
            deleted = await self.client.delete(key)
            return bool(deleted)
        except Exception as e:
            logger.error("cache_delete_error", error=str(e), key=key)
            return False
    
    async def exists(self, key: str) -> bool:
        """
        Check if key exists in cache.
        
        Args:
            key: Cache key
            
        Returns:
            True if exists
        """
        if not self.client:
            return False
        
        try:
            exists = await self.client.exists(key)
            return bool(exists)
        except Exception as e:
            logger.error("cache_exists_error", key=key, error=str(e))
            return False
    
    async def get_json(self, key: str) -> Optional[Any]:
        """
        Get and deserialize JSON from cache.
        
        Args:
            key: Cache key
            
        Returns:
            Deserialized object or None
        """
        value = await self.get(key)
        if value is None:
            return None
        
        try:
            return json.loads(value)
        except json.JSONDecodeError as e:
            logger.error("cache_json_decode_error", key=key, error=str(e))
            return None
    
    async def set_json(
        self,
        key: str,
        obj: Any,
        ttl: int = 3600,
    ) -> bool:
        """
        Serialize and cache JSON object.
        
        Args:
            key: Cache key
            obj: Object to serialize
            ttl: Time-to-live in seconds
            
        Returns:
            True on success
        """
        try:
            json_value = json.dumps(obj)
            return await self.set(key, json_value, ttl)
        except (TypeError, ValueError) as e:
            logger.error("cache_json_encode_error", key=key, error=str(e))
            return False
    
    async def delete_pattern(self, pattern: str) -> int:
        """
        Delete all keys matching pattern.
        
        Args:
            pattern: Key pattern (e.g., "menu:*")
            
        Returns:
            Number of keys deleted
        """
        if not self.client:
            return 0
        
        try:
            keys = await self.client.keys(pattern)
            if keys:
                deleted = await self.client.delete(*keys)
                return deleted
            return 0
        except Exception as e:
            logger.error("cache_delete_pattern_error", error=str(e), pattern=pattern)
            return 0
