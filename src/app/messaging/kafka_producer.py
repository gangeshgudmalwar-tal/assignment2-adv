"""Kafka producer for event publishing."""

import json
import uuid
from typing import Any, Optional
from datetime import datetime, timezone

from aiokafka import AIOKafkaProducer

from src.app.config import get_settings
from src.app.observability.logging import logger


class KafkaProducer:
    """Kafka producer wrapper for event publishing."""

    def __init__(self, bootstrap_servers: str = "localhost:9092"):
        """
        Initialize Kafka producer.

        Args:
            bootstrap_servers: Kafka broker addresses
        """
        self.bootstrap_servers = bootstrap_servers
        self.producer: Optional[AIOKafkaProducer] = None

    async def start(self) -> None:
        """Start Kafka producer."""
        try:
            self.producer = AIOKafkaProducer(
                bootstrap_servers=self.bootstrap_servers,
                acks="all",
                enable_idempotence=True,
                compression_type="snappy",
                value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            )
            await self.producer.start()
            logger.info(
                "kafka_producer_started",
                bootstrap_servers=self.bootstrap_servers,
            )
        except Exception as e:
            logger.error("kafka_producer_start_failed", error=str(e))
            raise

    async def stop(self) -> None:
        """Stop Kafka producer."""
        if self.producer:
            await self.producer.stop()
            logger.info("kafka_producer_stopped")

    async def publish_event(
        self,
        topic: str,
        event_type: str,
        aggregate_id: int,
        payload: dict,
        event_id: Optional[str] = None,
    ) -> str:
        """
        Publish event to Kafka topic.

        Args:
            topic: Kafka topic name
            event_type: Type of event
            aggregate_id: Aggregate ID (order_id, driver_id, etc.)
            payload: Event payload
            event_id: Event ID (auto-generated if not provided)

        Returns:
            Event ID

        Raises:
            Exception: If publish fails or producer not started
        """
        if not self.producer:
            raise Exception("Kafka producer not started")

        event_id = event_id or str(uuid.uuid4())

        message = {
            "event_id": event_id,
            "event_type": event_type,
            "aggregate_id": aggregate_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": payload,
        }

        try:
            await self.producer.send_and_wait(
                topic,
                value=message,
                key=str(aggregate_id).encode("utf-8"),
            )
            logger.info(
                "event_published",
                event_id=event_id,
                event_type=event_type,
                topic=topic,
                aggregate_id=aggregate_id,
            )
            return event_id
        except Exception as e:
            logger.error(
                "event_publish_failed",
                error=str(e),
                event_type=event_type,
                topic=topic,
            )
            raise


# Topic names
TOPICS = {
    "orders.commands": "orders.commands",
    "orders.events": "orders.events",
    "assign_driver.commands": "assign_driver.commands",
    "assign_driver.retries": "assign_driver.retries",
    "assign_driver.dlq": "assign_driver.dlq",
    "gps.locations": "gps.locations",
    "notifications.events": "notifications.events",
}
