"""Outbox message repository for reliable event publishing."""

from typing import List, Optional
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from src.app.models import OutboxMessage, OutboxEventType
from src.app.db.repository import BaseRepository


class OutboxRepository(BaseRepository[OutboxMessage]):
    """Repository for outbox message operations."""
    
    def __init__(self, session: AsyncSession):
        """Initialize with OutboxMessage model."""
        super().__init__(session, OutboxMessage)
    
    async def write_message(
        self,
        event_type: OutboxEventType,
        aggregate_id: int,
        aggregate_type: str,
        payload: str,  # JSON string
    ) -> OutboxMessage:
        """
        Write event to outbox.
        
        Args:
            event_type: Event type (ORDER_CREATED, etc.)
            aggregate_id: Aggregate ID (e.g., order_id)
            aggregate_type: Aggregate type (e.g., "Order")
            payload: Event payload as JSON string
            
        Returns:
            Created OutboxMessage
        """
        message = OutboxMessage(
            event_type=event_type.value,
            aggregate_id=aggregate_id,
            aggregate_type=aggregate_type,
            payload=payload,
            is_published=False,
        )
        return await self.create(message)
    
    async def get_unpublished(self, limit: int = 100) -> List[OutboxMessage]:
        """
        Get unpublished messages sorted by creation time.
        
        Args:
            limit: Maximum messages to return
            
        Returns:
            List of unpublished OutboxMessages
        """
        stmt = (
            select(OutboxMessage)
            .where(OutboxMessage.is_published == False)
            .order_by(OutboxMessage.created_at.asc())
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()
    
    async def mark_published(
        self,
        message_id: int,
        published_at: Optional[datetime] = None,
    ) -> Optional[OutboxMessage]:
        """
        Mark message as published.
        
        Args:
            message_id: Message ID
            published_at: Publication timestamp (defaults to now)
            
        Returns:
            Updated OutboxMessage or None
        """
        message = await self.get(message_id)
        if message:
            message.is_published = True
            message.published_at = published_at or datetime.utcnow()
            await self.db.flush()
        return message
