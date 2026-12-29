"""A login that goes on: the app brings its renewal token and gets a new pair.

A renewal does not end the token it was given: on a bad network the phone may never
get the new one. The new one names the one before it, and ends it when the phone shows
the new one for the first time. Until then the old one gives that same new one again,
so one login never becomes two that live side by side.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid5

from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.utils import datetime_from_epoch
from rest_framework_simplejwt.views import TokenRefreshView

from papadapi.common.throttling import ReadThrottle, RenewalThrottle
from papadapi.users.models import User

_BEFORE = "before"


class _LoginToken(RefreshToken):
    # Every request carries the access token, and nobody reads this there
    no_copy_claims = (*RefreshToken.no_copy_claims, _BEFORE)  # type: ignore[assignment]


class _Renewal(TokenRefreshSerializer):
    token_class = _LoginToken

    def validate(self, attrs: dict[str, Any]) -> dict[str, str]:
        try:
            answer = super().validate(attrs)
        except User.DoesNotExist as gone:
            # The app puts a login away only when it gets a 401
            raise InvalidToken("This account is gone.") from gone
        # The lines above refused every token that is forged, over or ended
        shown = _LoginToken(attrs["refresh"], verify=False)
        _end(shown.get(_BEFORE))
        return {**answer, "refresh": _next(shown)}


class RenewalView(TokenRefreshView):
    serializer_class = _Renewal
    throttle_classes = [ReadThrottle, RenewalThrottle]


def _end(jti: str | None) -> None:
    # Without a row its time is over, see erase_daily
    token = jti and OutstandingToken.objects.filter(jti=jti).first()
    if token:
        BlacklistedToken.objects.get_or_create(token=token)


def _next(token: _LoginToken) -> str:
    """The one that follows this one: each time the same, with the same end."""
    token[_BEFORE] = token["jti"]
    token["jti"] = uuid5(UUID(token["jti"]), "next").hex
    token.set_exp()
    token.set_iat()
    row, _ = OutstandingToken.objects.get_or_create(
        jti=token["jti"],
        defaults={
            "user_id": token["user_id"],
            "token": str(token),
            "created_at": token.current_time,
            "expires_at": datetime_from_epoch(token["exp"]),
        },
    )
    return row.token
