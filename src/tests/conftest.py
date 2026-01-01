"""Pytest configuration and fixtures."""

import os
import sys

# Set testing mode before importing app
os.environ["TESTING"] = "true"

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from httpx import AsyncClient
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

from src.app.main import app
from src.app.models import Base
from src.app.db.session import get_db


# Use in-memory SQLite for testing
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def test_engine():
    """Create test database engine."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        connect_args={"check_same_thread": False},
    )
    
    # Create tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield engine
    
    # Cleanup
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    
    await engine.dispose()


@pytest_asyncio.fixture
async def test_db_session(test_engine):
    """Create test database session."""
    async_session = async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    
    async with async_session() as session:
        yield session


@pytest_asyncio.fixture
async def test_client(test_db_session):
    """Create test HTTP client."""
    def override_get_db():
        return test_db_session
    
    app.dependency_overrides[get_db] = override_get_db
    
    async with AsyncClient(app=app, base_url="http://test") as client:
        yield client
    
    app.dependency_overrides.clear()


@pytest.fixture
def sample_customer_data():
    """Sample customer data."""
    return {
        "email": "customer@example.com",
        "phone": "9876543210",
        "password_hash": "hashed_password",
        "first_name": "John",
        "last_name": "Doe",
        "role": "customer",
    }


@pytest.fixture
def sample_restaurant_data():
    """Sample restaurant data."""
    return {
        "email": "restaurant@example.com",
        "phone": "9999999999",
        "password_hash": "hashed_password",
        "first_name": "Taj",
        "last_name": "Mahal",
        "role": "restaurant",
    }


@pytest.fixture
def sample_driver_data():
    """Sample driver data."""
    return {
        "email": "driver@example.com",
        "phone": "8888888888",
        "password_hash": "hashed_password",
        "first_name": "Ram",
        "last_name": "Kumar",
        "role": "driver",
        "license_number": "DL-2025-12345",
        "vehicle_number": "KA-01-AB-1234",
        "is_available": True,
    }


# Enhanced test fixtures for E-001 coverage
@pytest.fixture
def mock_db():
    """Mock database session for unit tests."""
    mock = AsyncMock()
    mock.query = AsyncMock()
    mock.add = AsyncMock()
    mock.commit = AsyncMock()
    mock.rollback = AsyncMock()
    mock.flush = AsyncMock()
    return mock


@pytest.fixture
def mock_redis():
    """Mock Redis client for unit tests."""
    mock = AsyncMock()
    mock.get = AsyncMock(return_value=None)
    mock.set = AsyncMock()
    mock.delete = AsyncMock()
    mock.exists = AsyncMock(return_value=False)
    mock.expire = AsyncMock()
    return mock


@pytest.fixture
def mock_kafka():
    """Mock Kafka producer for unit tests."""
    mock = AsyncMock()
    mock.send_and_wait = AsyncMock()
    return mock


# Test user fixtures
@pytest.fixture
def test_user_customer():
    """Create a test customer user."""
    return {
        "user_id": 1,
        "email": "customer@example.com",
        "name": "Test Customer",
        "role": "CUSTOMER",
        "phone": "+919876543210",
        "is_verified": True,
    }


@pytest.fixture
def test_user_customer_2():
    """Create a second test customer user."""
    return {
        "user_id": 2,
        "email": "customer2@example.com",
        "name": "Test Customer 2",
        "role": "CUSTOMER",
        "phone": "+919876543211",
        "is_verified": True,
    }


@pytest.fixture
def test_user_restaurant():
    """Create a test restaurant user."""
    return {
        "user_id": 10,
        "restaurant_id": 1,
        "email": "restaurant@example.com",
        "name": "Test Restaurant",
        "role": "RESTAURANT",
        "phone": "+919876543220",
        "is_verified": True,
    }


@pytest.fixture
def test_user_driver():
    """Create a test driver user."""
    return {
        "user_id": 20,
        "driver_id": 1,
        "email": "driver@example.com",
        "name": "Test Driver",
        "role": "DRIVER",
        "phone": "+919876543230",
        "is_verified": True,
        "license_number": "DL123456",
    }


# Test data fixtures
@pytest.fixture
def test_restaurant():
    """Create a test restaurant object."""
    return {
        "id": 1,
        "name": "Pizza Palace",
        "owner_id": 10,
        "latitude": Decimal("19.0760"),
        "longitude": Decimal("72.8777"),
        "is_open": True,
        "delivery_fee": Decimal("50.00"),
        "created_at": datetime.utcnow(),
    }


@pytest.fixture
def test_menu_items():
    """Create test menu items."""
    return [
        {
            "id": 1,
            "restaurant_id": 1,
            "name": "Margherita Pizza",
            "description": "Classic pizza with mozzarella and basil",
            "price": Decimal("299.99"),
            "is_available": True,
            "created_at": datetime.utcnow(),
        },
        {
            "id": 2,
            "restaurant_id": 1,
            "name": "Garlic Bread",
            "description": "Crispy garlic bread",
            "price": Decimal("99.99"),
            "is_available": True,
            "created_at": datetime.utcnow(),
        },
    ]


@pytest.fixture
def test_order_payload():
    """Create a valid order placement payload."""
    return {
        "restaurant_id": 1,
        "items": [
            {"menu_item_id": 1, "quantity": 2, "special_instructions": "No onions"},
            {"menu_item_id": 2, "quantity": 1},
        ],
        "delivery_address": "123 Main St, Mumbai 400001",
        "phone_number": "+919876543210",
        "delivery_notes": "Ring doorbell twice"
    }


# Order fixtures with different statuses
@pytest.fixture
def seed_order_pending():
    """Order in PENDING status."""
    return {
        "order_id": 1,
        "customer_id": 1,
        "restaurant_id": 1,
        "status": "PENDING",
        "total_amount": Decimal("599.99"),
        "delivery_address": "123 Main St, Mumbai 400001",
        "created_at": datetime.utcnow(),
    }


@pytest.fixture
def seed_order_confirmed():
    """Order in CONFIRMED status."""
    return {
        "order_id": 2,
        "customer_id": 1,
        "restaurant_id": 1,
        "status": "CONFIRMED",
        "total_amount": Decimal("599.99"),
        "delivery_address": "456 Oak Ave, Mumbai 400002",
        "created_at": datetime.utcnow() - timedelta(minutes=5),
        "updated_at": datetime.utcnow() - timedelta(minutes=4),
    }


@pytest.fixture
def seed_order_confirmed_different_restaurant():
    """Order in CONFIRMED status for different restaurant."""
    return {
        "order_id": 3,
        "customer_id": 1,
        "restaurant_id": 2,
        "status": "CONFIRMED",
        "total_amount": Decimal("599.99"),
        "delivery_address": "789 Pine Rd, Mumbai 400003",
        "created_at": datetime.utcnow() - timedelta(minutes=10),
    }


@pytest.fixture
def seed_order_preparing():
    """Order in PREPARING status."""
    return {
        "order_id": 4,
        "customer_id": 1,
        "restaurant_id": 1,
        "status": "PREPARING",
        "total_amount": Decimal("599.99"),
        "delivery_address": "101 Elm St, Mumbai 400004",
        "created_at": datetime.utcnow() - timedelta(minutes=10),
        "updated_at": datetime.utcnow() - timedelta(minutes=5),
    }


@pytest.fixture
def seed_order_ready():
    """Order in READY status."""
    return {
        "order_id": 5,
        "customer_id": 1,
        "restaurant_id": 1,
        "status": "READY",
        "total_amount": Decimal("599.99"),
        "delivery_address": "202 Birch Ln, Mumbai 400005",
        "created_at": datetime.utcnow() - timedelta(minutes=15),
        "updated_at": datetime.utcnow() - timedelta(minutes=2),
    }


@pytest.fixture
def seed_order_picked_up():
    """Order in PICKED_UP status."""
    return {
        "order_id": 6,
        "customer_id": 1,
        "restaurant_id": 1,
        "status": "PICKED_UP",
        "total_amount": Decimal("599.99"),
        "delivery_address": "303 Cedar Rd, Mumbai 400006",
        "driver_id": 1,
        "created_at": datetime.utcnow() - timedelta(minutes=20),
        "updated_at": datetime.utcnow() - timedelta(minutes=1),
    }


@pytest.fixture
def seed_order_delivered():
    """Order in DELIVERED status."""
    return {
        "order_id": 7,
        "customer_id": 1,
        "restaurant_id": 1,
        "status": "DELIVERED",
        "total_amount": Decimal("599.99"),
        "delivery_address": "404 Maple Dr, Mumbai 400007",
        "driver_id": 1,
        "created_at": datetime.utcnow() - timedelta(minutes=30),
        "updated_at": datetime.utcnow(),
    }


@pytest.fixture
def seed_order_with_items():
    """Order with items included."""
    return {
        "order_id": 1,
        "customer_id": 1,
        "restaurant_id": 1,
        "status": "PENDING",
        "total_amount": Decimal("699.97"),
        "delivery_address": "123 Main St, Mumbai 400001",
        "items": [
            {
                "menu_item_id": 1,
                "quantity": 2,
                "unit_price": Decimal("299.99"),
                "special_instructions": "Extra cheese"
            },
            {
                "menu_item_id": 2,
                "quantity": 1,
                "unit_price": Decimal("99.99"),
                "special_instructions": None
            },
        ],
        "item_count": 2,
        "created_at": datetime.utcnow(),
    }


@pytest.fixture
def seed_order_with_payment():
    """Order with payment included."""
    return {
        "order_id": 1,
        "customer_id": 1,
        "restaurant_id": 1,
        "status": "PENDING",
        "total_amount": Decimal("599.99"),
        "delivery_address": "123 Main St, Mumbai 400001",
        "payment": {
            "status": "completed",
            "amount": Decimal("599.99"),
            "method": "card",
            "transaction_id": "txn_123456",
        },
        "created_at": datetime.utcnow(),
    }


# Pytest configuration
def pytest_configure(config):
    """Configure pytest markers."""
    config.addinivalue_line(
        "markers", "asyncio: mark test as async"
    )
    config.addinivalue_line(
        "markers", "integration: mark test as integration test"
    )
    config.addinivalue_line(
        "markers", "unit: mark test as unit test"
    )
    config.addinivalue_line(
        "markers", "slow: mark test as slow"
    )
