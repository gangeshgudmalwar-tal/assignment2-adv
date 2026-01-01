"""Unit tests for order placement."""

import pytest
from decimal import Decimal

from src.app.db.order_repository import OrderRepository
from src.app.services.order_service import OrderService
from src.app.models import OrderStatus


@pytest.mark.asyncio
async def test_create_order_success(test_db_session, sample_customer_data, sample_restaurant_data):
    """Test successful order creation."""
    from src.app.models import User
    
    # Create customer and restaurant
    customer = User(**sample_customer_data)
    restaurant = User(**sample_restaurant_data)
    
    test_db_session.add(customer)
    test_db_session.add(restaurant)
    await test_db_session.flush()
    
    # Create order
    order_service = OrderService(test_db_session)
    order = await order_service.create_order(
        customer_id=customer.id,
        restaurant_id=restaurant.id,
        items=[
            {
                "menu_item_id": 1,
                "quantity": 2,
                "unit_price": Decimal("100.00"),
                "total_price": Decimal("200.00"),
                "special_instructions": None,
            }
        ],
        delivery_address="123 Main St",
        delivery_lat=12.9716,
        delivery_lng=77.5946,
        idempotency_key="test-idempotency-key",
        request_id="test-request-id",
    )
    
    assert order is not None
    assert order.status == OrderStatus.PENDING
    assert order.customer_id == customer.id
    assert order.restaurant_id == restaurant.id


@pytest.mark.asyncio
async def test_order_list_by_customer(test_db_session, sample_customer_data, sample_restaurant_data):
    """Test listing orders by customer."""
    from src.app.models import User, Order
    
    # Create users
    customer = User(**sample_customer_data)
    restaurant = User(**sample_restaurant_data)
    
    test_db_session.add(customer)
    test_db_session.add(restaurant)
    await test_db_session.flush()
    
    # Create orders
    order1 = Order(
        customer_id=customer.id,
        restaurant_id=restaurant.id,
        status=OrderStatus.PENDING,
        total_amount=Decimal("100.00"),
        delivery_address="123 Main St",
        delivery_latitude=12.9716,
        delivery_longitude=77.5946,
    )
    
    order2 = Order(
        customer_id=customer.id,
        restaurant_id=restaurant.id,
        status=OrderStatus.CONFIRMED,
        total_amount=Decimal("150.00"),
        delivery_address="456 Oak Ave",
        delivery_latitude=12.9720,
        delivery_longitude=77.5950,
    )
    
    test_db_session.add(order1)
    test_db_session.add(order2)
    await test_db_session.flush()
    
    # Query orders
    order_repo = OrderRepository(test_db_session)
    orders = await order_repo.list_by_customer(customer.id)
    
    assert len(orders) == 2
    assert orders[0].status in [OrderStatus.PENDING, OrderStatus.CONFIRMED]


@pytest.mark.asyncio
async def test_order_status_update(test_db_session, sample_customer_data, sample_restaurant_data):
    """Test updating order status."""
    from src.app.models import User, Order
    
    # Create users
    customer = User(**sample_customer_data)
    restaurant = User(**sample_restaurant_data)
    
    test_db_session.add(customer)
    test_db_session.add(restaurant)
    await test_db_session.flush()
    
    # Create order
    order = Order(
        customer_id=customer.id,
        restaurant_id=restaurant.id,
        status=OrderStatus.PENDING,
        total_amount=Decimal("100.00"),
        delivery_address="123 Main St",
        delivery_latitude=12.9716,
        delivery_longitude=77.5946,
    )
    
    test_db_session.add(order)
    await test_db_session.flush()
    
    # Update status
    order_repo = OrderRepository(test_db_session)
    updated_order = await order_repo.update_status(order.id, OrderStatus.CONFIRMED)
    
    assert updated_order.status == OrderStatus.CONFIRMED
