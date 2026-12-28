"""Log in by showing a printed card to the camera, without a password.

The card holds a long secret. The server keeps only its fingerprint, so a copy
of the database opens no account. A new password, or a new card, ends the old
card. An administrator gets none: a lost card would open the whole site. Nor does a
person with a second step at login: the card would be a way around it.
"""

from __future__ import annotations

import secrets
from hashlib import sha256
from typing import TYPE_CHECKING, cast

from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from papadapi.common.body import fields_of

from .models import LoginCard, User
from .second_step import has_second_step

if TYPE_CHECKING:
    from rest_framework.request import Request


def _fingerprint(secret: str) -> str:
    # The secret is random and long, so a slow password hash adds nothing
    return sha256(secret.encode()).hexdigest()


class MyCardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        card = LoginCard.objects.filter(user=request.user.pk).first()
        if card and not _still_good(card):
            card = None
        return Response(
            {
                "exists": card is not None,
                "created_at": card and card.created_at,
                "used_at": card and card.used_at,
            }
        )

    def post(self, request: Request) -> Response:
        """A new card. The secret is in this answer and never again."""
        me = cast("User", request.user)
        if me.is_superuser or me.is_staff or has_second_step(me):
            self.permission_denied(request)
        # Else a phone that was left open would give a way in for ever
        if not me.check_password(str(fields_of(request).get("password", ""))):
            return Response(
                {"password": "Wrong password."}, status=status.HTTP_400_BAD_REQUEST
            )
        secret = secrets.token_urlsafe(24)
        LoginCard.objects.update_or_create(
            user=me,
            defaults={
                "fingerprint": _fingerprint(secret),
                "password_was": me.get_session_auth_hash(),
                "created_at": timezone.now(),
                "used_at": None,
            },
        )
        return Response({"secret": secret}, status=status.HTTP_201_CREATED)

    def delete(self, request: Request) -> Response:
        LoginCard.objects.filter(user=request.user.pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _still_good(card: LoginCard) -> bool:
    user = card.user
    if has_second_step(user):
        return False
    same = constant_time_compare(card.password_was, user.get_session_auth_hash())
    return same and user.is_active and not (user.is_superuser or user.is_staff)


class CardLoginView(APIView):
    permission_classes = [AllowAny]
    # An old login in the browser must not get in the way
    authentication_classes: list[type] = []

    def post(self, request: Request) -> Response:
        cards = LoginCard.objects.select_related("user")
        secret = str(fields_of(request).get("secret", ""))
        card = get_object_or_404(cards, fingerprint=_fingerprint(secret))
        if not _still_good(card):
            return Response(status=status.HTTP_404_NOT_FOUND)
        card.used_at = timezone.now()
        card.save(update_fields=["used_at"])
        refresh = RefreshToken.for_user(card.user)
        return Response(
            {"access": str(refresh.access_token), "refresh": str(refresh)}
        )
