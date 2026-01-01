"""Restaurants API router."""

from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.db.session import get_db
from src.app.db.user_repository import UserRepository
from src.app.cache.redis_client import AsyncRedisClient
from src.app.services.restaurant_service import RestaurantService
from src.app.schemas.order_schemas import OrderItemResponse
from src.app.config import get_settings
from src.app.observability.logging import logger

router = APIRouter(prefix="/restaurants", tags=["restaurants"])
settings = get_settings()
redis_client = AsyncRedisClient(settings.redis_url)


@router.get("")
async def list_restaurants(
    skip: int = 0,
    limit: int = 20,
    request_id: Optional[str] = Header(None, alias="X-Request-Id"),
    db: AsyncSession = Depends(get_db),
):
    """
    List restaurants with pagination.

    Args:
        skip: Pagination offset
        limit: Pagination limit
        request_id: X-Request-Id header
        db: Database session

    Returns:
        List of restaurants
    """
    request_id = request_id or str(uuid.uuid4())

    try:
        from src.app.models import UserRole

        user_repo = UserRepository(db)
        # TODO: Implement list_by_role method
        # restaurants = await user_repo.list_by_role(UserRole.RESTAURANT, skip, limit)
        restaurants = []

        logger.info(
            "restaurants_listed",
            request_id=request_id,
            count=len(restaurants),
        )

        return {
            "data": restaurants,
            "skip": skip,
            "limit": limit,
            "total": len(restaurants),
        }

    except Exception as e:
        logger.error(
            "restaurants_list_error",
            error=str(e),
            request_id=request_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list restaurants",
        )


@router.get("/{restaurant_id}/menu")
async def get_restaurant_menu(
    restaurant_id: int,
    request_id: Optional[str] = Header(None, alias="X-Request-Id"),
    db: AsyncSession = Depends(get_db),
) -> List[dict]:
    """
    Get restaurant menu (cached).

    Args:
        restaurant_id: Restaurant ID
        request_id: X-Request-Id header
        db: Database session

    Returns:
        List of menu items

    Raises:
        HTTPException: If restaurant not found
    """
    request_id = request_id or str(uuid.uuid4())

    try:
        await redis_client.connect()
        
        restaurant_service = RestaurantService(db, redis_client)
        menu_items = await restaurant_service.get_menu(restaurant_id)

        if menu_items is None:
            logger.warning(
                "restaurant_not_found",
                request_id=request_id,
                restaurant_id=restaurant_id,
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Restaurant {restaurant_id} not found",
            )

        logger.info(
            "menu_retrieved",
            request_id=request_id,
            restaurant_id=restaurant_id,
            item_count=len(menu_items) if menu_items else 0,
        )

        return [item.__dict__ for item in menu_items] if menu_items else []

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "menu_get_error",
            error=str(e),
            request_id=request_id,
            restaurant_id=restaurant_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve menu",
        )
    finally:
        await redis_client.close()
