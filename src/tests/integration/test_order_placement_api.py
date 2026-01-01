"""
Integration tests for order placement API (E-001).
Tests POST /api/v1/orders endpoint with full workflow validation.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime
from unittest.mock import patch, AsyncMock
from decimal import Decimal


class TestOrderPlacementSuccess:
    """Tests for successful order placement scenarios."""

    @pytest.mark.asyncio
    async def test_post_orders_creates_order_with_201(
        self, async_client: AsyncClient, db_session: AsyncSession, test_user_customer
    ):
        """Test POST /api/v1/orders returns 201 and creates order in PENDING state."""
        payload = {
            "restaurant_id": 1,
            "items": [
                {"menu_item_id": 1, "quantity": 2, "special_instructions": "No onions"}
            ],
            "delivery_address": "123 Main St, Mumbai 400001",
            "phone_number": "+919876543210",
            "delivery_notes": "Ring doorbell twice"
        }
        
        response = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": "order-key-001"}
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["order"]["status"] == "PENDING"
        assert "order_id" in data["order"]

    @pytest.mark.asyncio
    async def test_idempotency_key_support(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test Idempotency-Key header prevents duplicate orders."""
        payload = {
            "restaurant_id": 1,
            "items": [{"menu_item_id": 1, "quantity": 1}],
            "delivery_address": "456 Oak Ave, Mumbai 400002",
            "phone_number": "+919876543213"
        }
        idempotency_key = "order-key-unique-004"
        
        # First request
        response1 = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": idempotency_key}
        )
        order_id_1 = response1.json()["order"]["order_id"]
        
        # Identical request with same key
        response2 = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": idempotency_key}
        )
        order_id_2 = response2.json()["order"]["order_id"]
        
        # Should return same order
        assert order_id_1 == order_id_2
        assert response2.status_code == 201

    @pytest.mark.asyncio
    async def test_order_items_linked_correctly(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test order items are linked to order and contain correct data."""
        payload = {
            "restaurant_id": 1,
            "items": [
                {"menu_item_id": 1, "quantity": 2, "special_instructions": "Extra spicy"},
                {"menu_item_id": 2, "quantity": 1}
            ],
            "delivery_address": "789 Pine Rd, Mumbai 400005",
            "phone_number": "+919876543214"
        }
        
        response = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": "order-key-005"}
        )
        
        assert response.status_code == 201
        data = response.json()
        assert "items" in data["order"]
        assert len(data["order"]["items"]) == 2

    @pytest.mark.asyncio
    async def test_response_includes_request_id(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test response includes request_id for tracing."""
        payload = {
            "restaurant_id": 1,
            "items": [{"menu_item_id": 1, "quantity": 1}],
            "delivery_address": "1010 Oak Ln, Mumbai 400015",
            "phone_number": "+919876543223"
        }
        
        response = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": "order-key-req-id"}
        )
        
        assert response.status_code == 201
        assert "X-Request-ID" in response.headers or "request_id" in response.json()


class TestOrderPlacementValidation:
    """Tests for order placement validation and error handling."""

    @pytest.mark.asyncio
    async def test_missing_idempotency_key_returns_400(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test missing Idempotency-Key header returns 400."""
        payload = {
            "restaurant_id": 1,
            "items": [{"menu_item_id": 1, "quantity": 1}],
            "delivery_address": "707 Dogwood Ln, Mumbai 400012",
            "phone_number": "+919876543220"
        }
        
        response = await async_client.post(
            "/api/v1/orders",
            json=payload
            # Missing Idempotency-Key header
        )
        
        assert response.status_code == 400
        assert "IDEMPOTENCY_KEY_REQUIRED" in response.json().get("error", {}).get("code", "")

    @pytest.mark.asyncio
    async def test_missing_required_fields_returns_422(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test missing required fields returns 422."""
        payload = {
            "restaurant_id": 1
            # Missing: items, delivery_address, phone_number
        }
        
        response = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": "order-key-missing"}
        )
        
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_empty_items_list_returns_400(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test empty items list returns 400."""
        payload = {
            "restaurant_id": 1,
            "items": [],  # Invalid: empty
            "delivery_address": "505 Walnut St, Mumbai 400010",
            "phone_number": "+919876543218"
        }
        
        response = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": "order-key-empty"}
        )
        
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_zero_quantity_item_returns_400(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test item with zero quantity returns 400."""
        payload = {
            "restaurant_id": 1,
            "items": [{"menu_item_id": 1, "quantity": 0}],
            "delivery_address": "606 Spruce Ave, Mumbai 400011",
            "phone_number": "+919876543219"
        }
        
        response = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": "order-key-qty"}
        )
        
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_unauthenticated_request_returns_401(
        self, client: AsyncClient
    ):
        """Test unauthenticated request returns 401."""
        payload = {
            "restaurant_id": 1,
            "items": [{"menu_item_id": 1, "quantity": 1}],
            "delivery_address": "808 Ash Rd, Mumbai 400013",
            "phone_number": "+919876543221"
        }
        
        response = await client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": "order-key-noauth"}
        )
        
        assert response.status_code == 401


class TestIdempotencyConflict:
    """Tests for idempotency conflict detection."""

    @pytest.mark.asyncio
    async def test_different_body_same_key_returns_409(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test same Idempotency-Key with different body returns 409."""
        idempotency_key = "idem-key-conflict-001"
        
        # First request
        payload1 = {
            "restaurant_id": 1,
            "items": [{"menu_item_id": 1, "quantity": 1}],
            "delivery_address": "222 Test Ave, Mumbai 400222",
            "phone_number": "+919876543225"
        }
        
        response1 = await async_client.post(
            "/api/v1/orders",
            json=payload1,
            headers={"Idempotency-Key": idempotency_key}
        )
        assert response1.status_code == 201
        
        # Second request with same key but different body
        payload2 = {
            "restaurant_id": 2,  # Different restaurant
            "items": [{"menu_item_id": 2, "quantity": 2}],
            "delivery_address": "333 Test Ave, Mumbai 400333",
            "phone_number": "+919876543226"
        }
        
        response2 = await async_client.post(
            "/api/v1/orders",
            json=payload2,
            headers={"Idempotency-Key": idempotency_key}
        )
        
        assert response2.status_code == 409
        assert "IDEMPOTENCY_CONFLICT" in response2.json().get("error", {}).get("code", "")
