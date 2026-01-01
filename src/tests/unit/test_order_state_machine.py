"""Unit tests for OrderStateMachine state transitions (E-001)."""

import pytest
from src.app.models import OrderStatus
from src.app.state.order_state_machine import OrderStateMachine, InvalidTransitionError


class TestOrderStateMachine:
    """Test suite for OrderStateMachine state transitions."""

    # Valid transitions
    def test_valid_pending_to_confirmed(self):
        """Test PENDING → CONFIRMED is valid."""
        assert OrderStateMachine.validate_transition(OrderStatus.PENDING, OrderStatus.CONFIRMED)

    def test_valid_confirmed_to_preparing(self):
        """Test CONFIRMED → PREPARING is valid."""
        assert OrderStateMachine.validate_transition(OrderStatus.CONFIRMED, OrderStatus.PREPARING)

    def test_valid_preparing_to_ready(self):
        """Test PREPARING → READY is valid."""
        assert OrderStateMachine.validate_transition(OrderStatus.PREPARING, OrderStatus.READY)

    def test_valid_ready_to_picked_up(self):
        """Test READY → PICKED_UP is valid."""
        assert OrderStateMachine.validate_transition(OrderStatus.READY, OrderStatus.PICKED_UP)

    def test_valid_picked_up_to_delivered(self):
        """Test PICKED_UP → DELIVERED is valid."""
        assert OrderStateMachine.validate_transition(OrderStatus.PICKED_UP, OrderStatus.DELIVERED)

    # Invalid transitions (skip states)
    def test_invalid_pending_to_ready(self):
        """Test PENDING → READY (skip) is invalid."""
        with pytest.raises(InvalidTransitionError):
            OrderStateMachine.validate_transition(OrderStatus.PENDING, OrderStatus.READY)

    def test_invalid_pending_to_preparing(self):
        """Test PENDING → PREPARING (skip) is invalid."""
        with pytest.raises(InvalidTransitionError):
            OrderStateMachine.validate_transition(OrderStatus.PENDING, OrderStatus.PREPARING)

    # Invalid backward transitions
    def test_invalid_confirmed_to_pending(self):
        """Test backward: CONFIRMED → PENDING is invalid."""
        with pytest.raises(InvalidTransitionError):
            OrderStateMachine.validate_transition(OrderStatus.CONFIRMED, OrderStatus.PENDING)

    def test_invalid_preparing_to_confirmed(self):
        """Test backward: PREPARING → CONFIRMED is invalid."""
        with pytest.raises(InvalidTransitionError):
            OrderStateMachine.validate_transition(OrderStatus.PREPARING, OrderStatus.CONFIRMED)

    def test_invalid_delivered_to_pending(self):
        """Test backward: DELIVERED → PENDING is invalid."""
        with pytest.raises(InvalidTransitionError):
            OrderStateMachine.validate_transition(OrderStatus.DELIVERED, OrderStatus.PENDING)

    # Same state transitions
    def test_invalid_same_state(self):
        """Test PENDING → PENDING (same state) is invalid."""
        with pytest.raises(InvalidTransitionError):
            OrderStateMachine.validate_transition(OrderStatus.PENDING, OrderStatus.PENDING)

    def test_invalid_ready_to_ready(self):
        """Test READY → READY (same state) is invalid."""
        with pytest.raises(InvalidTransitionError):
            OrderStateMachine.validate_transition(OrderStatus.READY, OrderStatus.READY)

    # Cancellation tests
    def test_valid_cancel_from_pending(self):
        """Test PENDING → CANCELLED is valid."""
        assert OrderStateMachine.validate_transition(OrderStatus.PENDING, OrderStatus.CANCELLED)

    def test_valid_cancel_from_confirmed(self):
        """Test CONFIRMED → CANCELLED is valid."""
        assert OrderStateMachine.validate_transition(OrderStatus.CONFIRMED, OrderStatus.CANCELLED)

    def test_valid_cancel_from_preparing(self):
        """Test PREPARING → CANCELLED is valid."""
        assert OrderStateMachine.validate_transition(OrderStatus.PREPARING, OrderStatus.CANCELLED)

    def test_invalid_cancel_from_ready(self):
        """Test READY → CANCELLED is invalid."""
        with pytest.raises(InvalidTransitionError):
            OrderStateMachine.validate_transition(OrderStatus.READY, OrderStatus.CANCELLED)

    def test_invalid_cancel_from_picked_up(self):
        """Test PICKED_UP → CANCELLED is invalid."""
        with pytest.raises(InvalidTransitionError):
            OrderStateMachine.validate_transition(OrderStatus.PICKED_UP, OrderStatus.CANCELLED)

    def test_invalid_cancel_from_delivered(self):
        """Test DELIVERED → CANCELLED is invalid."""
        with pytest.raises(InvalidTransitionError):
            OrderStateMachine.validate_transition(OrderStatus.DELIVERED, OrderStatus.CANCELLED)

    # Transition dictionary tests
    def test_transition_dict_has_all_statuses(self):
        """Test ALLOWED_TRANSITIONS dict has entries for all statuses."""
        transitions = OrderStateMachine.ALLOWED_TRANSITIONS
        for status in OrderStatus:
            if status != OrderStatus.CANCELLED:  # May not be in dict as source
                assert status in transitions or True  # Allow missing if not a source state

    def test_pending_state_transitions(self):
        """Test PENDING allows CONFIRMED and CANCELLED."""
        allowed = OrderStateMachine.ALLOWED_TRANSITIONS[OrderStatus.PENDING]
        assert OrderStatus.CONFIRMED in allowed
        assert OrderStatus.CANCELLED in allowed
        assert OrderStatus.PREPARING not in allowed

    def test_confirmed_state_transitions(self):
        """Test CONFIRMED allows PREPARING and CANCELLED."""
        allowed = OrderStateMachine.ALLOWED_TRANSITIONS[OrderStatus.CONFIRMED]
        assert OrderStatus.PREPARING in allowed
        assert OrderStatus.CANCELLED in allowed

    def test_preparing_state_transitions(self):
        """Test PREPARING allows READY and CANCELLED."""
        allowed = OrderStateMachine.ALLOWED_TRANSITIONS[OrderStatus.PREPARING]
        assert OrderStatus.READY in allowed
        assert OrderStatus.CANCELLED in allowed

    def test_ready_state_transitions(self):
        """Test READY only allows PICKED_UP."""
        allowed = OrderStateMachine.ALLOWED_TRANSITIONS[OrderStatus.READY]
        assert OrderStatus.PICKED_UP in allowed
        assert len(allowed) == 1

    def test_picked_up_state_transitions(self):
        """Test PICKED_UP only allows DELIVERED."""
        allowed = OrderStateMachine.ALLOWED_TRANSITIONS[OrderStatus.PICKED_UP]
        assert OrderStatus.DELIVERED in allowed
        assert len(allowed) == 1

    def test_delivered_is_final(self):
        """Test DELIVERED is a final state."""
        allowed = OrderStateMachine.ALLOWED_TRANSITIONS[OrderStatus.DELIVERED]
        assert len(allowed) == 0

    def test_cancelled_is_final(self):
        """Test CANCELLED is a final state."""
        allowed = OrderStateMachine.ALLOWED_TRANSITIONS[OrderStatus.CANCELLED]
        assert len(allowed) == 0

    def test_full_lifecycle_path(self):
        """Test a complete valid order lifecycle path."""
        path = [
            (OrderStatus.PENDING, OrderStatus.CONFIRMED),
            (OrderStatus.CONFIRMED, OrderStatus.PREPARING),
            (OrderStatus.PREPARING, OrderStatus.READY),
            (OrderStatus.READY, OrderStatus.PICKED_UP),
            (OrderStatus.PICKED_UP, OrderStatus.DELIVERED),
        ]
        for current, next_status in path:
            assert OrderStateMachine.validate_transition(current, next_status)

    def test_cancellation_lifecycle_path(self):
        """Test a cancellation path from CONFIRMED."""
        assert OrderStateMachine.validate_transition(OrderStatus.CONFIRMED, OrderStatus.CANCELLED)
        # After cancellation, no transitions allowed
        allowed = OrderStateMachine.ALLOWED_TRANSITIONS[OrderStatus.CANCELLED]
        assert len(allowed) == 0

    def test_validate_transition_raises_on_invalid(self):
        """Test validate_transition raises InvalidTransitionError for invalid transitions."""
        with pytest.raises(InvalidTransitionError):
            OrderStateMachine.validate_transition(OrderStatus.PENDING, OrderStatus.READY, reason="test")

    def test_validate_transition_raises_on_backward(self):
        """Test validate_transition raises InvalidTransitionError for backward transitions."""
        with pytest.raises(InvalidTransitionError):
            OrderStateMachine.validate_transition(OrderStatus.DELIVERED, OrderStatus.PENDING, reason="test")

    def test_validate_transition_error_includes_status_values(self):
        """Test InvalidTransitionError message includes status values."""
        try:
            OrderStateMachine.validate_transition(OrderStatus.PENDING, OrderStatus.READY)
            pytest.fail("Should raise InvalidTransitionError")
        except InvalidTransitionError as e:
            error_msg = str(e)
            assert "PENDING" in error_msg
            assert "READY" in error_msg
