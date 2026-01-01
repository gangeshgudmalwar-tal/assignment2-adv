"""Idempotency key repository for API deduplication."""

from typing import Optional, Dict, Any
import json
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from src.app.models import IdempotencyKey
from src.app.db.repository import BaseRepository


class IdempotencyRepository(BaseRepository[IdempotencyKey]):
    """Repository for idempotency key operations."""
    
    def __init__(self, session: AsyncSession):
        """Initialize with IdempotencyKey model."""
        super().__init__(session, IdempotencyKey)
    
    async def record_response(
        self,
        idempotency_key: str,
        user_id: int,
        request_method: str,
        request_path: str,
        response_status: int,
        response_body: str,
        response_headers: Optional[Dict[str, Any]] = None,
    ) -> IdempotencyKey:
        """
        Record API response for idempotency.
        
        Args:
            idempotency_key: Idempotency key
            user_id: User ID
            request_method: HTTP method (GET, POST, PATCH)
            request_path: Request path
            response_status: HTTP response status code
            response_body: Response body (JSON)
            response_headers: Optional response headers dict
            
        Returns:
            IdempotencyKey record
        """
        # Try to get existing
        existing = await self.get_cached_response(idempotency_key)
        if existing:
            return existing
        
        # Create new record
        headers_json = None
        if response_headers:
            headers_json = json.dumps(response_headers)
        
        record = IdempotencyKey(
            key=idempotency_key,
            user_id=user_id,
            request_method=request_method,
            request_path=request_path,
            response_status=response_status,
            response_body=response_body,
            response_headers=headers_json,
        )
        return await self.create(record)
    
    async def get_cached_response(
        self,
        idempotency_key: str,
    ) -> Optional[Dict[str, Any]]:
        """
        Get cached response for idempotency key.
        
        Args:
            idempotency_key: Idempotency key
            
        Returns:
            Dict with {status, body, headers} or None
        """
        stmt = select(IdempotencyKey).where(IdempotencyKey.key == idempotency_key)
        result = await self.db.execute(stmt)
        record = result.scalar_one_or_none()
        
        if not record:
            return None
        
        # Parse response
        response = {
            "status": record.response_status,
            "body": record.response_body,
            "headers": {},
        }
        
        if record.response_headers:
            response["headers"] = json.loads(record.response_headers)
        
        return response
