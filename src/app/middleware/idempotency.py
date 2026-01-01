"""Idempotency middleware for request deduplication."""

import json
from typing import Optional

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from src.app.db.session import AsyncSessionLocal
from src.app.db.idempotency_repository import IdempotencyRepository
from src.app.observability.logging import logger


class IdempotencyMiddleware(BaseHTTPMiddleware):
    """Middleware for handling Idempotency-Key header."""

    async def dispatch(self, request: Request, call_next) -> Response:
        """
        Process request with idempotency handling.

        Args:
            request: FastAPI request
            call_next: Next middleware

        Returns:
            Response
        """
        # Only handle mutating requests
        if request.method not in ["POST", "PUT", "PATCH", "DELETE"]:
            return await call_next(request)

        # Get idempotency key from header
        idempotency_key = request.headers.get("Idempotency-Key")
        request_id = request.headers.get("X-Request-Id")

        # If no idempotency key, proceed normally
        if not idempotency_key:
            return await call_next(request)

        # TODO: Extract user_id from JWT token
        user_id = 1  # Placeholder

        async with AsyncSessionLocal() as db_session:
            idempotency_repo = IdempotencyRepository(db_session)

            # Check if request was already processed
            cached_response = await idempotency_repo.get_cached_response(
                idempotency_key
            )

            if cached_response:
                logger.info(
                    "idempotency_cache_hit",
                    idempotency_key=idempotency_key,
                    request_id=request_id,
                )
                # Return cached response
                return Response(
                    content=cached_response["body"],
                    status_code=cached_response["status"],
                    headers=cached_response.get("headers", {}),
                )

            # Process request
            response = await call_next(request)

            # Read response body
            body = b""
            async for chunk in response.body_iterator:
                body += chunk

            # Record in idempotency table
            try:
                await idempotency_repo.record_response(
                    idempotency_key=idempotency_key,
                    user_id=user_id,
                    request_method=request.method,
                    request_path=request.url.path,
                    request_body_hash=hash(await request.body()),
                    status=response.status_code,
                    response_body=body.decode("utf-8"),
                    response_headers=dict(response.headers),
                )
                await db_session.commit()
                logger.info(
                    "idempotency_recorded",
                    idempotency_key=idempotency_key,
                    request_id=request_id,
                )
            except Exception as e:
                logger.error(
                    "idempotency_record_error",
                    error=str(e),
                    idempotency_key=idempotency_key,
                )
                # Continue even if recording fails

            # Return actual response with body
            return Response(
                content=body,
                status_code=response.status_code,
                headers=dict(response.headers),
            )
