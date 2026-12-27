"""Request limits.

One page needs about four reads, and a whole school can share one address. So
reads have room. Writes stay strict: a password attempt is a write.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rest_framework.permissions import SAFE_METHODS
from rest_framework.throttling import SimpleRateThrottle

if TYPE_CHECKING:
    from rest_framework.request import Request
    from rest_framework.views import APIView


class _MethodThrottle(SimpleRateThrottle):
    """A limit per person, or per address for visitors, for one kind of request."""

    reads: bool
    anon_rate: str
    user_rate: str

    def __init__(self) -> None:
        # The rate depends on the request, so get_cache_key replaces this one
        self.rate = self.anon_rate

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        if (request.method in SAFE_METHODS) != self.reads:
            return None
        known = request.user and request.user.is_authenticated
        self.rate = self.user_rate if known else self.anon_rate
        self.num_requests, self.duration = self.parse_rate(self.rate)
        ident = f"user-{request.user.pk}" if known else self.get_ident(request)
        return f"throttle_{self.scope}_{ident}"


class ReadThrottle(_MethodThrottle):
    scope = "read"
    reads = True
    anon_rate = "6000/hour"
    user_rate = "6000/hour"


class WriteThrottle(_MethodThrottle):
    scope = "write"
    reads = False
    anon_rate = "100/hour"
    user_rate = "1000/hour"
