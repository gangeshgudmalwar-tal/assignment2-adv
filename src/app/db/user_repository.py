"""User repository with driver lookup support."""

from typing import Optional, List
import math
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from src.app.models import User, UserRole
from src.app.db.repository import BaseRepository


class UserRepository(BaseRepository[User]):
    """Repository for User operations."""
    
    def __init__(self, session: AsyncSession):
        """Initialize with User model."""
        super().__init__(session, User)
    
    async def get_by_email(self, email: str) -> Optional[User]:
        """
        Get user by email.
        
        Args:
            email: User email
            
        Returns:
            User or None
        """
        stmt = select(User).where(User.email == email)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_by_id(self, user_id: int) -> Optional[User]:
        """
        Get user by ID.
        
        Args:
            user_id: User ID
            
        Returns:
            User or None
        """
        return await self.get(user_id)
    
    async def get_available_drivers(
        self,
        latitude: float,
        longitude: float,
        radius_km: float = 5.0,
    ) -> List[User]:
        """
        Get available drivers within radius.
        
        Uses simple Haversine distance calculation.
        Filters by role=DRIVER and is_available=true.
        
        Args:
            latitude: Search center latitude
            longitude: Search center longitude
            radius_km: Search radius in kilometers (default 5)
            
        Returns:
            List of available drivers within radius
        """
        # Get all available drivers
        stmt = select(User).where(
            and_(
                User.role == UserRole.DRIVER.value,
                User.is_available == True,
                User.latitude.isnot(None),
                User.longitude.isnot(None),
            )
        )
        result = await self.db.execute(stmt)
        all_drivers = result.scalars().all()
        
        # Filter by distance using Haversine formula
        nearby_drivers = []
        for driver in all_drivers:
            distance = self._haversine_distance(
                latitude, longitude,
                driver.latitude, driver.longitude
            )
            if distance <= radius_km:
                nearby_drivers.append(driver)
        
        return nearby_drivers
    
    @staticmethod
    def _haversine_distance(
        lat1: float, lon1: float,
        lat2: float, lon2: float,
    ) -> float:
        """
        Calculate Haversine distance between two coordinates.
        
        Args:
            lat1, lon1: First point (latitude, longitude)
            lat2, lon2: Second point (latitude, longitude)
            
        Returns:
            Distance in kilometers
        """
        R = 6371  # Earth's radius in kilometers
        
        lat1_rad = math.radians(lat1)
        lon1_rad = math.radians(lon1)
        lat2_rad = math.radians(lat2)
        lon2_rad = math.radians(lon2)
        
        dlat = lat2_rad - lat1_rad
        dlon = lon2_rad - lon1_rad
        
        a = (
            math.sin(dlat / 2) ** 2 +
            math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2) ** 2
        )
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        
        return R * c
