"""Payment repository with idempotency support."""

from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from src.app.models import Payment, PaymentStatus
from src.app.db.repository import BaseRepository


class PaymentRepository(BaseRepository[Payment]):
    """Repository for Payment operations."""
    
    def __init__(self, session: AsyncSession):
        """Initialize with Payment model."""
        super().__init__(session, Payment)
    
    async def create_idempotent(
        self,
        order_id: int,
        idempotency_key: str,
        amount: float,
        method: str = "CARD",
    ) -> Payment:
        """
        Create payment idempotently.
        
        If idempotency_key exists, returns existing payment.
        Otherwise creates new payment in PENDING status.
        
        Args:
            order_id: Order ID
            idempotency_key: Idempotency key for deduplication
            amount: Payment amount
            method: Payment method (CARD, UPI, WALLET)
            
        Returns:
            Payment (existing or newly created)
        """
        # Try to get existing payment
        existing = await self.get_by_idempotency_key(idempotency_key)
        if existing:
            return existing
        
        # Create new payment
        payment = Payment(
            order_id=order_id,
            idempotency_key=idempotency_key,
            amount=amount,
            method=method,
            status=PaymentStatus.PENDING.value,
        )
        return await self.create(payment)
    
    async def get_by_idempotency_key(self, idempotency_key: str) -> Optional[Payment]:
        """
        Get payment by idempotency key.
        
        Args:
            idempotency_key: Idempotency key
            
        Returns:
            Payment or None
        """
        stmt = select(Payment).where(Payment.idempotency_key == idempotency_key)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def update_status(
        self,
        payment_id: int,
        status: PaymentStatus,
        transaction_id: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> Optional[Payment]:
        """
        Update payment status with optional transaction ID and error message.
        
        Args:
            payment_id: Payment ID
            status: New payment status
            transaction_id: Payment gateway transaction ID (on success)
            error_message: Error message (on failure)
            
        Returns:
            Updated Payment or None if not found
        """
        payment = await self.get(payment_id)
        if payment:
            payment.status = status.value
            if transaction_id:
                payment.transaction_id = transaction_id
            if error_message:
                payment.error_message = error_message
            await self.db.flush()
        return payment
