"""Structured JSON logging for SwiftEats."""

import json
import logging
import sys
from typing import Any, Optional
from datetime import datetime, timezone


class StructuredLogger:
    """JSON-based structured logger for distributed tracing."""

    def __init__(self, name: str = "swifteats"):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.INFO)
        
        # JSON handler
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))
        self.logger.addHandler(handler)

    def log(
        self,
        level: str,
        event: str,
        request_id: Optional[str] = None,
        user_id: Optional[int] = None,
        **kwargs: Any,
    ) -> None:
        """Log structured event as JSON."""
        log_data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": level.upper(),
            "event": event,
            "request_id": request_id,
            "user_id": user_id,
            **kwargs,
        }
        
        log_level = getattr(logging, level.upper(), logging.INFO)
        self.logger.log(log_level, json.dumps(log_data))

    def info(
        self,
        event: str,
        request_id: Optional[str] = None,
        user_id: Optional[int] = None,
        **kwargs: Any,
    ) -> None:
        """Log info level event."""
        self.log("info", event, request_id, user_id, **kwargs)

    def error(
        self,
        event: str,
        error: Optional[str] = None,
        request_id: Optional[str] = None,
        user_id: Optional[int] = None,
        **kwargs: Any,
    ) -> None:
        """Log error level event."""
        self.log("error", event, request_id, user_id, error=error, **kwargs)

    def warning(
        self,
        event: str,
        request_id: Optional[str] = None,
        user_id: Optional[int] = None,
        **kwargs: Any,
    ) -> None:
        """Log warning level event."""
        self.log("warning", event, request_id, user_id, **kwargs)


# Global logger instance
logger = StructuredLogger()
