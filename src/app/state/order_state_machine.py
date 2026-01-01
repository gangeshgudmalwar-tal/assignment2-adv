"""Order state machine for status transitions."""

from enum import Enum
from typing import Set, Optional

from src.app.models import OrderStatus
from src.app.observability.logging import logger


class InvalidTransitionError(Exception):
    """Raised when an invalid state transition is attempted."""

    pass


class OrderStateMachine:
    """Manages valid order status transitions."""

    # Define allowed transitions: state -> set of allowed next states
    ALLOWED_TRANSITIONS: dict[OrderStatus, Set[OrderStatus]] = {
        OrderStatus.PENDING: {OrderStatus.CONFIRMED, OrderStatus.CANCELLED},
        OrderStatus.CONFIRMED: {OrderStatus.PREPARING, OrderStatus.CANCELLED},
        OrderStatus.PREPARING: {OrderStatus.READY, OrderStatus.CANCELLED},
        OrderStatus.READY: {OrderStatus.PICKED_UP},
        OrderStatus.PICKED_UP: {OrderStatus.DELIVERED},
        OrderStatus.DELIVERED: set(),  # Final state
        OrderStatus.CANCELLED: set(),  # Final state
    }

    @classmethod
    def validate_transition(
        cls,
        current_status: OrderStatus,
        new_status: OrderStatus,
        request_id: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> bool:
        """
        Validate if a status transition is allowed.

        Args:
            current_status: Current order status
            new_status: Desired new status
            request_id: Request ID for logging
            reason: Reason for transition (for logging)

        Returns:
            True if transition is valid

        Raises:
            InvalidTransitionError: If transition is not allowed
        """
        allowed_next = cls.ALLOWED_TRANSITIONS.get(current_status, set())

        if new_status not in allowed_next:
            error_msg = (
                f"Invalid transition from {current_status.value} to {new_status.value}"
            )
            logger.error(
                "order_status_transition_invalid",
                error=error_msg,
                request_id=request_id,
                current_status=current_status.value,
                new_status=new_status.value,
                reason=reason,
            )
            raise InvalidTransitionError(error_msg)

        logger.info(
            "order_status_transition_valid",
            request_id=request_id,
            current_status=current_status.value,
            new_status=new_status.value,
            reason=reason,
        )
        return True
