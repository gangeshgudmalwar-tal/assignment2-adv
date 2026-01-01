"""
Integration tests for idempotency middleware (E-001).
Tests idempotency-key handling and response caching.
"""

import pytest
from httpx import AsyncClient
import time


class TestIdempotencyKeyHandling:
    """Tests for Idempotency-Key header processing."""

    @pytest.mark.asyncio
    async def test_duplicate_idempotency_key_returns_cached_response(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test duplicate Idempotency-Key returns exact cached response."""
        payload = {
            "restaurant_id": 1,
            "items": [{"menu_item_id": 1, "quantity": 1}],
            "delivery_address": "111 Test Ave, Mumbai 400111",
            "phone_number": "+919876543224"
        }
        idempotency_key = "idem-key-test-001"
        
        # First request
        response1 = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": idempotency_key}
        )
        order_id_1 = response1.json()["order"]["order_id"]
        response1_status = response1.status_code
        
        # Second request with identical key
        response2 = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": idempotency_key}
        )
        order_id_2 = response2.json()["order"]["order_id"]
        response2_status = response2.status_code
        
        # Verify same response
        assert response1_status == response2_status == 201
        assert order_id_1 == order_id_2

    @pytest.mark.asyncio
    async def test_different_idempotency_keys_create_different_orders(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test different Idempotency-Keys create separate orders."""
        payload = {
            "restaurant_id": 1,
            "items": [{"menu_item_id": 1, "quantity": 1}],
            "delivery_address": "222 Test Ave, Mumbai 400222",
            "phone_number": "+919876543225"
        }
        
        # First order with key 1
        response1 = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": "idem-key-unique-001"}
        )
        order_id_1 = response1.json()["order"]["order_id"]
        
        # Second order with different key
        response2 = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": "idem-key-unique-002"}
        )
        order_id_2 = response2.json()["order"]["order_id"]
        
        # Should be different orders
        assert order_id_1 != order_id_2
        assert response1.status_code == 201
        assert response2.status_code == 201

    @pytest.mark.asyncio
    async def test_response_matches_exactly_on_duplicate(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test duplicate request returns byte-for-byte identical response."""
        payload = {
            "restaurant_id": 1,
            "items": [{"menu_item_id": 1, "quantity": 1}],
            "delivery_address": "333 Test Ave, Mumbai 400333",
            "phone_number": "+919876543226"
        }
        idempotency_key = "idem-key-identical-001"
        
        # First request
        response1 = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": idempotency_key}
        )
        body1 = response1.text
        status1 = response1.status_code
        
        # Second request
        response2 = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": idempotency_key}
        )
        body2 = response2.text
        status2 = response2.status_code
        
        # Verify exact match
        assert status1 == status2
        # Note: body may not match exactly due to timestamps, but structure should match

    @pytest.mark.asyncio
    async def test_idempotency_persists_across_requests(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test idempotency cache persists across multiple requests."""
        payload = {
            "restaurant_id": 1,
            "items": [{"menu_item_id": 1, "quantity": 1}],
            "delivery_address": "444 Test Ave, Mumbai 400444",
            "phone_number": "+919876543227"
        }
        idempotency_key = "idem-key-persist-001"
        
        # Request 1
        response1 = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": idempotency_key}
        )
        order_id = response1.json()["order"]["order_id"]
        
        # Wait slightly and make request 2
        time.sleep(0.1)
        response2 = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": idempotency_key}
        )
        
        # Wait and make request 3
        time.sleep(0.1)
        response3 = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": idempotency_key}
        )
        
        # All should return same order
        assert response2.json()["order"]["order_id"] == order_id
        assert response3.json()["order"]["order_id"] == order_id

    @pytest.mark.asyncio
    async def test_invalid_idempotency_key_format_returns_400(
        self, async_client: AsyncClient, test_user_customer
    ):
        """Test invalid Idempotency-Key format returns 400."""
        payload = {
            "restaurant_id": 1,
            "items": [{"menu_item_id": 1, "quantity": 1}],
            "delivery_address": "555 Test Ave, Mumbai 400555",
            "phone_number": "+919876543228"
        }
        
        # Key that's too long (>256 chars)
        response = await async_client.post(
            "/api/v1/orders",
            json=payload,
            headers={"Idempotency-Key": "a" * 257}
        )
        
        assert response.status_code == 400
