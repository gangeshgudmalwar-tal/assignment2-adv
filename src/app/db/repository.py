"""Generic base repository with async support."""

from typing import TypeVar, Generic, Optional, List, Type
from abc import ABC, abstractmethod

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import DeclarativeBase

T = TypeVar("T", bound=DeclarativeBase)


class BaseRepository(ABC, Generic[T]):
    """
    Generic async repository base class.
    
    Provides standard CRUD operations for any SQLAlchemy model.
    All methods are async and transaction-aware.
    """
    
    def __init__(self, session: AsyncSession, model_class: Type[T]):
        """
        Initialize repository.
        
        Args:
            session: SQLAlchemy AsyncSession
            model_class: The SQLAlchemy model class (e.g., Order, User)
        """
        self.db = session
        self.model_class = model_class
    
    async def create(self, entity: T) -> T:
        """
        Create and persist entity.
        
        Args:
            entity: Model instance to create
            
        Returns:
            Persisted entity with ID assigned (after flush)
        """
        self.db.add(entity)
        await self.db.flush()  # Assign ID
        return entity
    
    async def get(self, entity_id: int) -> Optional[T]:
        """
        Get entity by ID.
        
        Args:
            entity_id: Primary key value
            
        Returns:
            Entity or None if not found
        """
        stmt = select(self.model_class).where(self.model_class.id == entity_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def update(self, entity: T) -> T:
        """
        Update existing entity.
        
        Args:
            entity: Entity with updated fields
            
        Returns:
            Updated entity
        """
        self.db.add(entity)
        await self.db.flush()
        return entity
    
    async def delete(self, entity_id: int) -> bool:
        """
        Delete entity by ID.
        
        Args:
            entity_id: Primary key value
            
        Returns:
            True if deleted, False if not found
        """
        entity = await self.get(entity_id)
        if entity:
            await self.db.delete(entity)
            await self.db.flush()
            return True
        return False
    
    async def list(self, skip: int = 0, limit: int = 20) -> List[T]:
        """
        List entities with pagination.
        
        Args:
            skip: Offset (default 0)
            limit: Limit (default 20)
            
        Returns:
            List of entities
        """
        stmt = (
            select(self.model_class)
            .offset(skip)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()
    
    async def count(self) -> int:
        """
        Count total entities.
        
        Returns:
            Total count
        """
        stmt = select(func.count(self.model_class.id))
        result = await self.db.execute(stmt)
        return result.scalar() or 0


class TransactionContext:
    """Context manager for database transactions."""
    
    def __init__(self, session: AsyncSession):
        """
        Initialize transaction context.
        
        Args:
            session: SQLAlchemy AsyncSession
        """
        self.session = session
    
    async def __aenter__(self):
        """Enter async context."""
        self.transaction = await self.session.begin()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Exit async context with rollback on exception."""
        if exc_type:
            await self.session.rollback()
        else:
            await self.session.commit()
