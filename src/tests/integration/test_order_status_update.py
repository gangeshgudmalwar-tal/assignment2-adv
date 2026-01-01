"""
Integration tests for order status updates (E-001).
Tests PATCH /api/v1/orders/{id}/status endpoint with state machine validation.
"""

import pytest
from httpx import AsyncClient


class TestOrderStatusTransitions:
    """Tests for valid order status transitions."""

    @pytest.mark.asyncio
    async def test_pending_to_confirmed_transition(
        self, async_client: AsyncClient, test_user_customer, test_user_restaurant
    ):
        """Test PENDING → CONFIRMED transition succeeds."""
        # Create order
        create_payload = {
            "restaurant_id": 1,
            "items": [{"menu_item_id": 1, "quantity": 1}],
            "delivery_address": "123 Main St, Mumbai 400001",
            "phone_number": "+919876543210"
        }
        
        create_response = await async_client.post(
            "/api/v1/orders",
            json=create_payload,
            headers={"Idempotency-Key": "order-status-001"}
        )
        order_id = create_response.json()["order"]["order_id"]
        
        # Update status
        payload = {
            "status": "CONFIRMED",
            "notes": "Order confirmed by restaurant"
        }
        
        response = await async_client.patch(
            f"/api/v1/orders/{order_id}/status",
            json=payload
        )
        
        assert response.status_code == 200
        data = response.json()["order"]
        assert data["status"] == "CONFIRMED"

    @pytest.mark.asyncio
    async def test_invalid_transition_preparing_to_pending_returns_409(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test PREPARING → PENDING invalid transition returns 409."""
        # Create and advance order to PREPARING
        create_payload = {
            "restaurant_id": 1,
            "items": [{"menu_item_id": 1, "quantity": 1}],
            "delivery_address": "456 Oak Ave, Mumbai 400002",
            "phone_number": "+919876543211"
        }
        
        create_response = await async_client.post(
            "/api/v1/orders",
            json=create_payload,
            headers={"Idempotency-Key": "order-invalid-001"}
        )
        order_id = create_response.json()["order"]["order_id"]
        
        # Try invalid transition
        payload = {
            "status": "PENDING",
            "notes": "Trying invalid transition"
        }
        
        response = await async_client.patch(
            f"/api/v1/orders/{order_id}/status",
            json=payload
        )
        
        assert response.status_code == 409
        assert "INVALID_STATUS_TRANSITION" in response.json().get("error", {}).get("code", "")

    @pytest.mark.asyncio
    async def test_status_update_includes_timestamp(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test status update includes updated_at timestamp."""
        create_payload = {
            "restaurant_id": 1,
            "items": [{"menu_item_id": 1, "quantity": 1}],
            "delivery_address": "789 Pine Rd, Mumbai 400003",
            "phone_number": "+919876543212"
        }
        
        create_response = await async_client.post(
            "/api/v1/orders",
            json=create_payload,
            headers={"Idempotency-Key": "order-ts-001"}
        )
        order_id = create_response.json()["order"]["order_id"]
        
        payload = {
            "status": "CONFIRMED"
        }
        
        response = await async_client.patch(
            f"/api/v1/orders/{order_id}/status",
            json=payload
        )
        
        assert response.status_code == 200
        data = response.json()["order"]
        
        assert "updated_at" in data
        assert data["updated_at"] is not None
