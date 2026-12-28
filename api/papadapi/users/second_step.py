"""A second step at login: a code from the phone of the person.

It is the open standard TOTP (RFC 6238), so every authenticator app works, also
without a network. Spare codes on paper help when the phone is lost. It guards
all doors: the login of the app, the printed card (none works beside it) and
the login of the administration.
"""

from __future__ import annotations

import base64
import hmac
import secrets
from datetime import datetime, timedelta
from hashlib import sha256
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import quote, urlencode

from django.conf import settings
from django.contrib.admin.forms import AdminAuthenticationForm
from django.db import transaction
from django.forms import CharField
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.serializers import (
    TokenObtainPairSerializer,
    TokenObtainSerializer,
)
from rest_framework_simplejwt.views import TokenObtainPairView

from papadapi.common.body import fields_of

from .models import LoginCard, SecondStep, User

if TYPE_CHECKING:
    from django.contrib.auth.base_user import AbstractBaseUser
    from rest_framework.request import Request

GUESSES = 5
_WAIT = timedelta(minutes=15)
_SPARE = 8
_SECONDS = 30


def _code(secret: str, turn: int) -> str:
    key = base64.b32decode(secret)
    digest = hmac.digest(key, turn.to_bytes(8, "big"), "sha1")
    start = digest[-1] & 15
    number = int.from_bytes(digest[start : start + 4], "big") & 0x7FFFFFFF
    return f"{number % 10**6:06}"


def _turn(moment: datetime) -> int:
    return int(moment.timestamp()) // _SECONDS


def code_at(secret: str, moment: datetime) -> str:
    return _code(secret, _turn(moment))


def _fingerprint(spare: str) -> str:
    return sha256(spare.encode()).hexdigest()


def has_second_step(user: AbstractBaseUser) -> bool:
    return SecondStep.objects.filter(user=user.pk, on_since__isnull=False).exists()


def _accept(step: SecondStep, sent: str) -> bool:
    """Is it the code of now, or a spare one? Each works once. It locks the row."""
    now = timezone.now()
    if step.wrong >= GUESSES and step.wrong_at and now - step.wrong_at < _WAIT:
        return False
    code = "".join(sent.split()).lower()
    # The clock of a phone can be a little early or late
    for turn in range(_turn(now) - 1, _turn(now) + 2):
        right = secrets.compare_digest(_code(step.secret, turn).encode(), code.encode())
        if right and turn > step.last_turn:
            step.last_turn, step.wrong = turn, 0
            step.save()
            return True
    if _fingerprint(code) in step.spare:
        step.spare.remove(_fingerprint(code))
        step.wrong = 0
        step.save()
        return True
    recent = step.wrong_at and now - step.wrong_at < _WAIT
    step.wrong = step.wrong + 1 if recent else 1
    step.wrong_at = now
    step.save()
    return False


def passes(user: AbstractBaseUser, code: str) -> bool:
    """True for a person without a second step, and for a right code."""
    with transaction.atomic():
        rows = SecondStep.objects.select_for_update()
        step = rows.filter(user=user.pk, on_since__isnull=False).first()
        return step is None or _accept(step, code)


# ── The doors ─────────────────────────────────────────────────────────────────


class _WithCode(TokenObtainSerializer):
    """Runs between the check of the password and the making of the tokens."""

    def validate(self, attrs: dict[str, Any]) -> dict[Any, Any]:
        data = super().validate(attrs)
        code = str(self.initial_data.get("code", ""))
        if self.user and not passes(self.user, code):
            raise AuthenticationFailed(
                {"detail": "The code of your phone is needed.", "needs": "code"}
            )
        return data


class _PairWithCode(TokenObtainPairSerializer, _WithCode):
    pass


class LoginView(TokenObtainPairView):
    serializer_class = _PairWithCode


class AdministrationLogin(AdminAuthenticationForm):
    code = CharField(
        required=False,
        label="Code of your phone",
        help_text="Only if you have a safer login.",
    )

    def confirm_login_allowed(self, user: User) -> None:
        super().confirm_login_allowed(user)
        if not passes(user, self.cleaned_data.get("code", "")):
            raise self.get_invalid_login_error()


# ── Turning it on and off ─────────────────────────────────────────────────────


class MySecondStepView(APIView):
    permission_classes = [IsAuthenticated]

    def _password_is_right(self, request: Request) -> bool:
        me = cast("User", request.user)
        return me.check_password(str(fields_of(request).get("password", "")))

    def get(self, request: Request) -> Response:
        return Response({"on": has_second_step(cast("User", request.user))})

    def post(self, request: Request) -> Response:
        """A secret for the phone. It is not on before the phone showed its code."""
        me = cast("User", request.user)
        if has_second_step(me):
            return Response(status=status.HTTP_409_CONFLICT)
        if not self._password_is_right(request):
            return _wrong("password")
        secret = base64.b32encode(secrets.token_bytes(20)).decode()
        SecondStep.objects.update_or_create(
            user=me, defaults={"secret": secret, "last_turn": 0, "wrong": 0}
        )
        site = settings.SITE_NAME
        query = urlencode({"secret": secret, "issuer": site}, quote_via=quote)
        address = f"otpauth://totp/{quote(f'{site}:{me.username}')}?{query}"
        return Response({"secret": secret, "address": address}, status=201)

    @transaction.atomic
    def put(self, request: Request) -> Response:
        """The first code turns it on. The spare codes are in this answer only."""
        me = cast("User", request.user)
        step = SecondStep.objects.select_for_update().filter(user=me).first()
        if step is None or step.on_since:
            return Response(status=status.HTTP_409_CONFLICT)
        if not _accept(step, str(fields_of(request).get("code", ""))):
            return _wrong("code")
        spare = [secrets.token_hex(4) for _ in range(_SPARE)]
        step.spare = [_fingerprint(code) for code in spare]
        step.on_since = timezone.now()
        step.save()
        LoginCard.objects.filter(user=me).delete()
        return Response({"spare": spare})

    def delete(self, request: Request) -> Response:
        me = cast("User", request.user)
        if not self._password_is_right(request):
            return _wrong("password")
        if not passes(me, str(fields_of(request).get("code", ""))):
            return _wrong("code")
        SecondStep.objects.filter(user=me).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _wrong(field: str) -> Response:
    return Response({field: "Wrong."}, status=status.HTTP_400_BAD_REQUEST)
