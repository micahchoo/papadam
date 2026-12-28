"""The sentences of the screens, corrected by people who speak the language.

A correction changes no screen by itself. A person takes the file of a language
and puts it in ``ui/messages/``, where the next version of the app reads it.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, cast

from django.db.models import Count
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import OwnWords

if TYPE_CHECKING:
    from rest_framework.request import Request

    from papadapi.users.models import User

_BLANK = re.compile(r"\{[^{}]*\}")


class _Form(serializers.Serializer[OwnWords]):
    key = serializers.RegexField(r"^[a-z0-9_]{1,100}$")
    english = serializers.CharField(max_length=2000)
    text = serializers.CharField(max_length=2000)

    def validate(self, attrs: dict[str, str]) -> dict[str, str]:
        # {name} is filled in later. Without it the sentence loses its meaning,
        # and with an unknown one the app does not build.
        if set(_BLANK.findall(attrs["text"])) != set(_BLANK.findall(attrs["english"])):
            raise serializers.ValidationError({"text": "Keep the words in { }."})
        return attrs


class OwnWordsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, language: str) -> Response:
        rows = OwnWords.objects.filter(language=language.lower())
        return Response(list(rows.values("key", "english", "text")))

    def put(self, request: Request, language: str) -> Response:
        form = _Form(data=request.data)
        form.is_valid(raise_exception=True)
        new = form.validated_data
        OwnWords.objects.update_or_create(
            language=language.lower(),
            key=new["key"],
            defaults={
                "english": new["english"],
                "text": new["text"],
                "changed_by": cast("User", request.user),
            },
        )
        return Response(new)


class LanguagesOfWordsView(APIView):
    """Which languages did somebody begin?"""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        rows = OwnWords.objects.values("language").annotate(count=Count("pk"))
        return Response(list(rows.order_by("language")))
