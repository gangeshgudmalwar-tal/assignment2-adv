"""Mock payment service."""

import asyncio
import random
from typing import Tuple, Optional
from decimal import Decimal
import uuid

from src.app.reliability.circuit_breaker import CircuitBreaker
from src.app.observability.logging import logger


class MockPaymentService:
    """Mock payment gateway service for MVP."""

    def __init__(
        self,
        success_rate: float = 0.9,
        latency_ms: int = 1500,
    ):
        """
        Initialize mock payment service.

        Args:
            success_rate: Probability of payment success (0.0-1.0)
            latency_ms: Simulated latency in milliseconds
        """
        self.success_rate = success_rate
        self.latency_ms = latency_ms
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=5,
            recovery_timeout=60,
            name="payment_service",
        )
        self.processed_payments: dict[str, dict] = {}  # Idempotency cache

    async def process_payment(
        self,
        order_id: int,
        idempotency_key: str,
        amount: Decimal,
    ) -> Tuple[str, Optional[str], Optional[str]]:
        """
        Process payment with idempotency support.

        Args:
            order_id: Order ID
            idempotency_key: Idempotency key for deduplication
            amount: Payment amount

        Returns:
            Tuple of (status, transaction_id, error_message)
            - status: 'success' or 'failed'
            - transaction_id: UUID if successful
            - error_message: Error message if failed

        Raises:
            Exception: If circuit breaker is open
        """
        # Check idempotency cache
        if idempotency_key in self.processed_payments:
            cached = self.processed_payments[idempotency_key]
            logger.info(
                "payment_cached",
                order_id=order_id,
                idempotency_key=idempotency_key,
                status=cached["status"],
            )
            return cached["status"], cached["transaction_id"], cached["error"]

        if not self.circuit_breaker.is_available():
            logger.error(
                "payment_circuit_open",
                order_id=order_id,
                idempotency_key=idempotency_key,
            )
            raise Exception("Payment service circuit breaker is OPEN")

        try:
            # Simulate latency
            await asyncio.sleep(self.latency_ms / 1000)

            # Simulate success/failure
            is_success = random.random() < self.success_rate

            if is_success:
                transaction_id = str(uuid.uuid4())
                status = "success"
                error_msg = None
                logger.info(
                    "payment_processed",
                    order_id=order_id,
                    amount=float(amount),
                    transaction_id=transaction_id,
                    status=status,
                )
            else:
                transaction_id = None
                status = "failed"
                error_msg = "Insufficient funds"
                logger.warning(
                    "payment_failed",
                    order_id=order_id,
                    error=error_msg,
                )

            # Cache result
            self.processed_payments[idempotency_key] = {
                "status": status,
                "transaction_id": transaction_id,
                "error": error_msg,
            }

            return status, transaction_id, error_msg

        except Exception as e:
            logger.error(
                "payment_error",
                order_id=order_id,
                error=str(e),
            )
            self.circuit_breaker.call(lambda: None)  # Record failure
            raise

    def can_process(self) -> bool:
        """Check if payment service is available."""
        return self.circuit_breaker.is_available()
