"""
front_door.py  --  every request passes through here before any route.

1. The shared secret. Only the website knows it, so anyone who finds this
   server's address gets nothing.
2. Who is asking. The connection always comes from the website's own host, so
   the website passes on the visitor's cookie and address in headers. They are
   believed only because the secret came with them. X-Forwarded-For is never
   read: anyone can write it.
3. The general limit on requests.
"""

import hmac
import logging
import math

from fastapi.responses import JSONResponse

from settings import api_secret
from visitor_limits import REQUESTS

SECRET_HEADER = "X-Transferly-Secret"
VISITOR_HEADER = "X-Transferly-Visitor"
ADDRESS_HEADER = "X-Transferly-Address"

# The host calls this to see whether the server is alive, and can't send a secret.
OPEN_PATHS = {"/health"}

log = logging.getLogger(__name__)


def problem_detail(message, retry_after=None, **extra):
    """(detail, headers) of an error. retry_after is in seconds."""
    if retry_after is None:
        return {"message": message, **extra}, None
    seconds = max(1, math.ceil(retry_after))
    return {"message": message, "retry_after": seconds, **extra}, {"Retry-After": str(seconds)}


class FrontDoor:
    """HTTP middleware. Leaves request.state.trusted and request.state.visitor for the routes."""

    def __init__(self, limits):
        self.limits = limits

    async def __call__(self, request, call_next):
        request.state.trusted = self.trusts(request)
        if request.url.path in OPEN_PATHS:
            return await call_next(request)

        if not request.state.trusted:
            given = "a wrong" if SECRET_HEADER in request.headers else "no"
            log.warning("Refused %s: %s secret", request.url.path, given)
            return self._refuse(401, "Only the Transferly website can use this.")

        visitor = self.limits.visitor(
            request.headers.get(VISITOR_HEADER), request.headers.get(ADDRESS_HEADER)
        )
        refusal = self.limits.take(REQUESTS, visitor)
        if refusal:
            log.warning("Refused %s: %s", request.url.path, refusal.message)
            return self._refuse(429, *refusal)
        request.state.visitor = visitor
        return await call_next(request)

    @staticmethod
    def trusts(request):
        secret = api_secret()
        if secret:
            given = request.headers.get(SECRET_HEADER, "")
            return hmac.compare_digest(given.encode("utf-8"), secret.encode("utf-8"))
        # No secret is for local work only, so answer this machine and nobody else.
        # A forwarding header means the request came through a proxy from somewhere.
        local = request.client is not None and request.client.host in ("127.0.0.1", "::1")
        return local and "X-Forwarded-For" not in request.headers

    @staticmethod
    def _refuse(status, message, retry_after=None):
        detail, headers = problem_detail(message, retry_after)
        return JSONResponse({"detail": detail}, status_code=status, headers=headers)
