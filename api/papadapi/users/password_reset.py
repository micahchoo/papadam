from __future__ import annotations

import logging
from smtplib import SMTPException
from typing import TYPE_CHECKING

from djoser.conf import settings as djoser_settings
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import User

if TYPE_CHECKING:
    from rest_framework.request import Request

logger = logging.getLogger(__name__)


class ResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetRequestView(APIView):
    """Email a reset link to every active account that has this address.

    Replaces djoser's view, which fails when a family shares one address.
    An unknown address gets the same answer, so nobody can test who is here.
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request: Request) -> Response:
        data = ResetRequestSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        email = data.validated_data["email"]
        try:
            for user in User.objects.filter(email__iexact=email, is_active=True):
                message = djoser_settings.EMAIL.password_reset(request, {"user": user})
                message.send([user.email])
        except (SMTPException, OSError):
            logger.exception("The mail server refused a password reset")
            return Response(
                {"detail": "The mail server did not accept the message."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
