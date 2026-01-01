"""
Integration tests for order retrieval API (E-001).
Tests GET /api/v1/orders/{id} endpoint with authorization and data validation.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


class TestOrderRetrieval:
    """Tests for retrieving individual orders."""

    @pytest.mark.asyncio
    async def test_get_order_returns_complete_order(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test GET /api/v1/orders/{id} returns complete order data."""
        # First create an order
        create_payload = {
            "restaurant_id": 1,
            "items": [{"menu_item_id": 1, "quantity": 1}],
            "delivery_address": "123 Main St, Mumbai 400001",
            "phone_number": "+919876543210"
        }
        
        create_response = await async_client.post(
            "/api/v1/orders",
            json=create_payload,
            headers={"Idempotency-Key": "order-retrieve-001"}
        )
        order_id = create_response.json()["order"]["order_id"]
        
        # Then retrieve it
        response = await async_client.get(f"/api/v1/orders/{order_id}")
        
        assert response.status_code == 200
        data = response.json()["order"]
        
        assert data["order_id"] == order_id
        assert data["delivery_address"] == "123 Main St, Mumbai 400001"

    @pytest.mark.asyncio
    async def test_order_includes_items_array(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test order response includes items array with all fields."""
        create_payload = {
            "restaurant_id": 1,
            "items": [
                {"menu_item_id": 1, "quantity": 2},
                {"menu_item_id": 2, "quantity": 1}
            ],
            "delivery_address": "456 Oak Ave, Mumbai 400002",
            "phone_number": "+919876543211"
        }
        
        create_response = await async_client.post(
            "/api/v1/orders",
            json=create_payload,
            headers={"Idempotency-Key": "order-items-001"}
        )
        order_id = create_response.json()["order"]["order_id"]
        
        response = await async_client.get(f"/api/v1/orders/{order_id}")
        
        assert response.status_code == 200
        data = response.json()["order"]
        
        assert "items" in data
        assert len(data["items"]) == 2
        
        for item in data["items"]:
            assert "menu_item_id" in item
            assert "quantity" in item

    @pytest.mark.asyncio
    async def test_404_for_nonexistent_order(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test GET with non-existent order_id returns 404."""
        response = await async_client.get("/api/v1/orders/99999")
        
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "ORDER_NOT_FOUND"

    @pytest.mark.asyncio
    async def test_order_timestamps_included(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test order includes created_at and updated_at timestamps."""
        create_payload = {
            "restaurant_id": 1,
            "items": [{"menu_item_id": 1, "quantity": 1}],
            "delivery_address": "789 Pine Rd, Mumbai 400003",
            "phone_number": "+919876543212"
        }
        
        create_response = await async_client.post(
            "/api/v1/orders",
            json=create_payload,
            headers={"Idempotency-Key": "order-timestamps-001"}
        )
        order_id = create_response.json()["order"]["order_id"]
        
        response = await async_client.get(f"/api/v1/orders/{order_id}")
        
        assert response.status_code == 200
        data = response.json()["order"]
        
        assert "created_at" in data
        assert "updated_at" in data
        assert data["created_at"] is not None
        assert data["updated_at"] is not None
