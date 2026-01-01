"""Outbox dispatcher for transactional event publishing."""

import asyncio
import json
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from src.app.db.outbox_repository import OutboxRepository
from src.app.db.session import AsyncSessionLocal
from src.app.messaging.kafka_producer import KafkaProducer, TOPICS
from src.app.observability.logging import logger


class OutboxDispatcher:
    """Dispatcher for publishing outbox messages to Kafka."""

    def __init__(self, producer: KafkaProducer, interval_seconds: int = 5):
        """
        Initialize dispatcher.

        Args:
            producer: KafkaProducer instance
            interval_seconds: Polling interval
        """
        self.producer = producer
        self.interval_seconds = interval_seconds
        self.running = False

    async def start(self) -> None:
        """Start dispatcher background task."""
        await self.producer.start()
        self.running = True
        asyncio.create_task(self._dispatch_loop())
        logger.info("outbox_dispatcher_started", interval_seconds=self.interval_seconds)

    async def stop(self) -> None:
        """Stop dispatcher."""
        self.running = False
        await self.producer.stop()
        logger.info("outbox_dispatcher_stopped")

    async def _dispatch_loop(self) -> None:
        """Background loop that continuously publishes unpublished messages."""
        while self.running:
            try:
                await self._publish_unpublished()
                await asyncio.sleep(self.interval_seconds)
            except Exception as e:
                logger.error("outbox_dispatch_loop_error", error=str(e))
                await asyncio.sleep(self.interval_seconds)

    async def _publish_unpublished(self) -> None:
        """
        Publish all unpublished outbox messages.

        Query outbox table for unpublished messages, publish to Kafka,
        mark as published with idempotency (is_published flag).
        """
        async with AsyncSessionLocal() as db_session:
            try:
                outbox_repo = OutboxRepository(db_session)

                # Get unpublished messages
                unpublished = await outbox_repo.get_unpublished(limit=100)

                for message in unpublished:
                    try:
                        # Determine topic based on event type
                        topic = self._get_topic_for_event(message.event_type)

                        # Parse payload
                        payload = json.loads(message.payload)

                        # Publish to Kafka
                        await self.producer.publish_event(
                            topic=topic,
                            event_type=message.event_type,
                            aggregate_id=message.aggregate_id,
                            payload=payload,
                            event_id=str(message.id),
                        )

                        # Mark as published
                        await outbox_repo.mark_published(
                            message.id,
                            datetime.now(timezone.utc).isoformat(),
                        )

                    except Exception as e:
                        logger.error(
                            "outbox_message_publish_error",
                            message_id=message.id,
                            error=str(e),
                        )
                        # Update retry count
                        message.retry_count += 1
                        message.last_error = str(e)
                        if message.retry_count >= 3:
                            logger.warning(
                                "outbox_message_max_retries",
                                message_id=message.id,
                            )
                        await db_session.flush()

                # Commit all updates
                await db_session.commit()

                if unpublished:
                    logger.info(
                        "outbox_messages_published",
                        count=len(unpublished),
                    )

            except Exception as e:
                logger.error("outbox_publish_batch_error", error=str(e))
                await db_session.rollback()

    def _get_topic_for_event(self, event_type: str) -> str:
        """
        Map event type to Kafka topic.

        Args:
            event_type: Event type string

        Returns:
            Kafka topic name
        """
        mapping = {
            "order.created": TOPICS["orders.events"],
            "order.confirmed": TOPICS["orders.events"],
            "order.cancelled": TOPICS["orders.events"],
            "order.delivered": TOPICS["orders.events"],
            "payment.completed": TOPICS["notifications.events"],
            "payment.failed": TOPICS["notifications.events"],
            "restaurant.updated": TOPICS["notifications.events"],
            "driver.location_updated": TOPICS["gps.locations"],
        }
        return mapping.get(event_type, TOPICS["orders.events"])
