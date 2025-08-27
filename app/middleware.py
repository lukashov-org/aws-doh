from starlette.middleware.base import BaseHTTPMiddleware
from app.logging_config import logger

class PrintURLMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        logger.debug("HTTP %s %s", request.method, str(request.url))
        response = await call_next(request)
        return response
