"""Database session management."""

import os
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool

from src.app.config import get_settings
from src.app.models import Base
from src.app.observability.logging import logger

settings = get_settings()

# Use SQLite for testing/development if asyncpg not available
db_url = settings.database_url
if "postgresql" in db_url and os.environ.get("TESTING") != "true":
    # Use asyncpg for production PostgreSQL
    engine = create_async_engine(
        db_url,
        echo=False,
        poolclass=NullPool,
    )
else:
    # Use aiosqlite for testing and development
    test_url = "sqlite+aiosqlite:///:memory:" if os.environ.get("TESTING") else "sqlite+aiosqlite:///./test.db"
    engine = create_async_engine(
        test_url,
        echo=False,
        connect_args={"check_same_thread": False} if "sqlite" in test_url else {},
    )

# Create session factory
async_session = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncSession:
    """Get database session dependency."""
    async with async_session() as session:
        yield session


async def init_db():
    """Initialize database tables."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("db_initialized")
