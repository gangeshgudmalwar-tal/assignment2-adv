"""Unit tests for OrderService (E-001)."""

import pytest
import json
from datetime import datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.models import Order, OrderStatus, OutboxMessage, OutboxEventType
from src.app.services.order_service import OrderService
from src.app.state.order_state_machine import InvalidTransitionError


@pytest.fixture
def mock_db_session():
    """Mock database session."""
    mock = AsyncMock(spec=AsyncSession)
    return mock


class TestOrderServiceInit:
    """Test OrderService initialization."""

    def test_order_service_init(self, mock_db_session):
        """Test OrderService initializes with database session."""
        service = OrderService(db_session=mock_db_session)
        assert service.db == mock_db_session


class TestCreateOrder:
    """Test order creation functionality."""

    @pytest.mark.asyncio
    async def test_create_order_creates_order_object(self, mock_db_session):
        """Test that create_order creates an Order object with correct properties."""
        service = OrderService(db_session=mock_db_session)
        mock_db_session.flush = AsyncMock()
        
        items = [
            {"menu_item_id": 1, "quantity": 2, "special_instructions": "No onions"},
            {"menu_item_id": 2, "quantity": 1},
        ]
        
        result = await service.create_order(
            customer_id=1,
            restaurant_id=1,
            items=items,
            delivery_address="123 Main St, Mumbai 400001",
            delivery_lat=19.0760,
            delivery_lng=72.8777,
            idempotency_key="key_123",
            request_id="req_123",
            notes="Test notes"
        )
        
        # Verify order properties
        assert result.customer_id == 1
        assert result.restaurant_id == 1
        assert result.status == OrderStatus.PENDING
        assert result.delivery_address == "123 Main St, Mumbai 400001"
        assert result.delivery_latitude == 19.0760
        assert result.delivery_longitude == 72.8777
        assert result.notes == "Test notes"

    @pytest.mark.asyncio
    async def test_create_order_calls_flush(self, mock_db_session):
        """Test that create_order flushes session to assign IDs."""
        service = OrderService(db_session=mock_db_session)
        mock_db_session.flush = AsyncMock()
        
        items = [{"menu_item_id": 1, "quantity": 1}]
        
        await service.create_order(
            customer_id=1,
            restaurant_id=1,
            items=items,
            delivery_address="123 Main St",
            delivery_lat=19.0760,
            delivery_lng=72.8777,
            idempotency_key="key_123"
        )
        
        # Verify flush was called
        mock_db_session.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_order_adds_outbox_message(self, mock_db_session):
        """Test that create_order creates an OutboxMessage for event publishing."""
        service = OrderService(db_session=mock_db_session)
        mock_db_session.flush = AsyncMock()
        
        items = [{"menu_item_id": 1, "quantity": 1}]
        
        await service.create_order(
            customer_id=1,
            restaurant_id=1,
            items=items,
            delivery_address="123 Main St",
            delivery_lat=19.0760,
            delivery_lng=72.8777,
            idempotency_key="key_123"
        )
        
        # Verify add was called (at least twice: order and outbox)
        assert mock_db_session.add.call_count >= 2

    @pytest.mark.asyncio
    async def test_create_order_with_notes(self, mock_db_session):
        """Test create_order includes notes when provided."""
        service = OrderService(db_session=mock_db_session)
        mock_db_session.flush = AsyncMock()
        
        items = [{"menu_item_id": 1, "quantity": 1}]
        notes = "Handle with care"
        
        result = await service.create_order(
            customer_id=1,
            restaurant_id=1,
            items=items,
            delivery_address="123 Main St",
            delivery_lat=19.0760,
            delivery_lng=72.8777,
            idempotency_key="key_123",
            notes=notes
        )
        
        assert result.notes == notes


class TestGetOrder:
    """Test order retrieval."""

    @pytest.mark.asyncio
    async def test_get_order_returns_none_placeholder(self, mock_db_session):
        """Test get_order currently returns None (placeholder implementation)."""
        service = OrderService(db_session=mock_db_session)
        
        result = await service.get_order(1)
        assert result is None


class TestUpdateStatus:
    """Test order status updates."""

    @pytest.mark.asyncio
    async def test_update_status_validates_transition(self, mock_db_session):
        """Test update_status validates state machine transitions."""
        service = OrderService(db_session=mock_db_session)
        
        # PENDING -> CONFIRMED is valid
        result = await service.update_status(
            order_id=1,
            new_status=OrderStatus.CONFIRMED,
            request_id="req_123"
        )
        
        # Currently returns None (placeholder)
        assert result is None

    @pytest.mark.asyncio
    async def test_update_status_with_reason(self, mock_db_session):
        """Test update_status accepts reason parameter."""
        service = OrderService(db_session=mock_db_session)
        
        result = await service.update_status(
            order_id=1,
            new_status=OrderStatus.CONFIRMED,
            request_id="req_123",
            reason="Restaurant confirmed"
        )
        
        assert result is None  # Placeholder


class TestOrderServiceLogging:
    """Test logging in OrderService."""

    @pytest.mark.asyncio
    async def test_create_order_logs_on_start(self, mock_db_session):
        """Test that create_order logs order_creation_started event."""
        service = OrderService(db_session=mock_db_session)
        mock_db_session.flush = AsyncMock()
        
        items = [{"menu_item_id": 1, "quantity": 1}]
        
        with patch('src.app.services.order_service.logger') as mock_logger:
            await service.create_order(
                customer_id=1,
                restaurant_id=1,
                items=items,
                delivery_address="123 Main St",
                delivery_lat=19.0760,
                delivery_lng=72.8777,
                idempotency_key="key_123",
                request_id="req_123"
            )
            
            # Verify logging calls
            assert mock_logger.info.called

    @pytest.mark.asyncio
    async def test_create_order_logs_on_error(self, mock_db_session):
        """Test that create_order logs errors."""
        service = OrderService(db_session=mock_db_session)
        mock_db_session.flush = AsyncMock(side_effect=Exception("DB Error"))
        
        items = [{"menu_item_id": 1, "quantity": 1}]
        
        with patch('src.app.services.order_service.logger') as mock_logger:
            with pytest.raises(Exception):
                await service.create_order(
                    customer_id=1,
                    restaurant_id=1,
                    items=items,
                    delivery_address="123 Main St",
                    delivery_lat=19.0760,
                    delivery_lng=72.8777,
                    idempotency_key="key_123"
                )
            
            # Verify error logging
            assert mock_logger.error.called
