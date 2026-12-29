"""A login that goes on: the app brings its renewal token and gets a new pair."""

from __future__ import annotations

from typing import Any

from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.views import TokenRefreshView

from papadapi.common.throttling import ReadThrottle, RenewalThrottle
from papadapi.users.models import User


class _OfSomebody(TokenRefreshSerializer):
    def validate(self, attrs: dict[str, Any]) -> dict[str, str]:
        try:
            return super().validate(attrs)
        except User.DoesNotExist as gone:
            # The app puts a login away only when it gets a 401
            raise InvalidToken("This account is gone.") from gone


class RenewalView(TokenRefreshView):
    serializer_class = _OfSomebody
    throttle_classes = [ReadThrottle, RenewalThrottle]
