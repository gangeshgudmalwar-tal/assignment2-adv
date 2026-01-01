"""Application configuration management."""

from functools import lru_cache
from typing import Optional
from pydantic import BaseModel, ConfigDict


class Settings(BaseModel):
    """Application settings."""

    model_config = ConfigDict(env_file=".env", case_sensitive=False, extra="allow")

    # Application
    app_name: str = "SwiftEats"
    app_version: str = "1.0.0"
    environment: str = "development"

    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/swifteats"
    
    # Redis
    redis_url: str = "redis://localhost:6379"
    redis_ttl: int = 3600

    # JWT
    jwt_secret: str = "test-secret-key-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expiration_hours: int = 24

    # Payment Gateway
    payment_gateway_url: str = "http://mock-payment:8080"
    payment_timeout: int = 5

    # RabbitMQ
    rabbitmq_url: str = "amqp://guest:guest@localhost:5672/"

    # Kafka
    kafka_brokers: list[str] = ["localhost:9092"]
    kafka_group_id: str = "swifteats-group"

    # API
    api_prefix: str = "/api/v1"
    
    # CORS
    cors_origins: list[str] = ["*"]


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
