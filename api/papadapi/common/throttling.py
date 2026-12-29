"""Request limits.

One page needs about four reads, and a whole school can share one address. So
reads have room. Writes stay strict: a password attempt is a write.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import jwt
from rest_framework.exceptions import APIException
from rest_framework.permissions import SAFE_METHODS
from rest_framework.throttling import SimpleRateThrottle
from rest_framework_simplejwt.settings import api_settings as tokens

from papadapi.common.body import fields_of

if TYPE_CHECKING:
    from rest_framework.request import Request
    from rest_framework.views import APIView

_MOST_BYTES_OF_RENEWAL = 4096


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


class RenewalThrottle(WriteThrottle):
    """A renewal of a login counts for the person whose token it brings.

    Nobody is logged in yet at this address, so by address a whole school would use up
    its password attempts with renewals. What brings no token of ours still does.
    """

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        key = super().get_cache_key(request, view)
        person = key and _owner_of_token(request)
        if not person:
            return key
        self.rate = self.user_rate
        self.num_requests, self.duration = self.parse_rate(self.rate)
        return f"throttle_renewal_user-{person}"


def _owner_of_token(request: Request) -> object:
    # A token has about 300 bytes. Nobody may make us read more before we count.
    if int(request.META.get("CONTENT_LENGTH") or 0) > _MOST_BYTES_OF_RENEWAL:
        return None
    try:
        claims = jwt.decode(
            str(fields_of(request).get("refresh")),
            tokens.SIGNING_KEY,
            algorithms=[tokens.ALGORITHM],
            # An old one opens nothing, but it still says whose it is
            options={"verify_exp": False},
        )
    except (APIException, jwt.PyJWTError):
        return None
    return claims.get(tokens.USER_ID_CLAIM)
