"""Error handling schemas."""

from typing import Optional, Dict, Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    """Standard error response format."""

    code: str = "INTERNAL_ERROR"
    message: str = "An error occurred"
    details: Optional[Dict[str, Any]] = None
    request_id: Optional[str] = None


class ErrorResponse(BaseModel):
    """Top-level error response."""

    error: ErrorDetail
