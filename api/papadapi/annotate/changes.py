"""Corrections: somebody proposes better words, the author says yes or no.

A keeper can change every note without asking. Everybody else had only one way
to point at a mistake: a reply under it, which leaves the mistake in place.
"""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any, cast

from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.archive.models import MediaStore
from papadapi.common.activity import Did
from papadapi.common.models import Membership
from papadapi.common.permissions import (
    managed_groups,
    user_can_access_group,
    user_can_change,
    visible_items,
)

from .models import Annotation, NoteChange
from .permissions import to_uuid
from .views import write_down_note

if TYPE_CHECKING:
    import uuid
    from collections.abc import Iterable

    from django.db.models import QuerySet
    from rest_framework.request import Request

    from papadapi.users.models import User

_SHOW_ANSWER = timedelta(days=30)


class ProposalForm(serializers.Serializer):
    text = serializers.CharField(max_length=10_000)


class DecisionForm(serializers.Serializer):
    accept = serializers.BooleanField()


def changes_to_decide(me: User) -> QuerySet[NoteChange]:
    """For the author; for the keepers when the author is gone or only listens."""
    author = Membership.objects.filter(
        group=OuterRef("note__group"), user=OuterRef("note__created_by")
    ).exclude(role=Membership.Role.LISTENER)
    waiting = NoteChange.objects.filter(decision="", note__is_delete=False)
    waiting = waiting.annotate(author_can=Exists(author))
    return waiting.filter(
        Q(author_can=True, note__created_by=me)
        | Q(author_can=False, note__group__in=managed_groups(me))
    )


def recordings_of(notes: Iterable[Annotation]) -> dict[str, tuple[str, str]]:
    """The uuid and the name of each recording that is still there.

    The key is what its notes hold: an old note holds a full address, not a uuid.
    """
    held = {
        note.media_reference_id: uuid
        for note in notes
        if (uuid := to_uuid(note.media_reference_id))
    }
    names = dict(
        MediaStore.objects.filter(
            uuid__in=set(held.values()), is_delete=False
        ).values_list("uuid", "name")
    )
    return {
        text: (str(uuid), names[uuid]) for text, uuid in held.items() if uuid in names
    }


def _describe(changes: QuerySet[NoteChange]) -> list[dict[str, Any]]:
    found = list(changes.select_related("note", "proposed_by"))
    recordings = recordings_of(c.note for c in found)
    return [
        {
            "uuid": str(c.uuid),
            "who": c.proposed_by.username,
            "now": c.note.annotation_text,
            "text": c.text,
            "decision": c.decision,
            "recording": recordings[c.note.media_reference_id][0],
            "recording_name": recordings[c.note.media_reference_id][1],
            "group": c.note.group_id,
        }
        for c in found
        if c.note.media_reference_id in recordings
    ]


class ProposeChangeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        seen = Annotation.objects.filter(visible_items(request.user), is_delete=False)
        note = get_object_or_404(seen, uuid=uuid)
        if not note.group or not user_can_access_group(
            request.user, note.group, is_safe_method=False
        ):
            self.permission_denied(request, "You may only listen here.")
        form = ProposalForm(data=request.data)
        form.is_valid(raise_exception=True)
        text = form.validated_data["text"]
        if text == note.annotation_text:
            raise serializers.ValidationError({"text": "Nothing is different."})
        # A person who thinks again replaces their own proposal
        NoteChange.objects.update_or_create(
            note=note,
            proposed_by=cast("User", request.user),
            decision="",
            defaults={"text": text},
        )
        return Response(status=status.HTTP_201_CREATED)


class ChangesView(APIView):
    """What waits for me, and what became of my own proposals."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        me = cast("User", request.user)
        mine = NoteChange.objects.filter(
            visible_items_of_note(me),
            proposed_by=me,
            decided_at__gt=timezone.now() - _SHOW_ANSWER,
            note__is_delete=False,
        )
        return Response(
            {
                "waiting": _describe(changes_to_decide(me)),
                "decided": _describe(mine.order_by("-decided_at")),
            }
        )


def visible_items_of_note(me: User) -> Q:
    seen = Annotation.objects.filter(visible_items(me)).values("pk")
    return Q(note__in=seen)


class ChangeView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request: Request, uuid: uuid.UUID) -> Response:
        # Locked: two taps must not decide twice
        waiting = NoteChange.objects.select_for_update().filter(
            decision="", note__is_delete=False
        )
        change = get_object_or_404(waiting, uuid=uuid)
        note = change.note
        if not note.group or not user_can_change(
            request.user, note.group, note.created_by_id
        ):
            # Not even that it exists
            return Response(status=status.HTTP_404_NOT_FOUND)
        form = DecisionForm(data=request.data)
        form.is_valid(raise_exception=True)
        accept = form.validated_data["accept"]
        if accept:
            note.annotation_text = change.text
            note.save()
            write_down_note(request, Did.CHANGED, note)
        kind = NoteChange.Decision
        change.decision = kind.ACCEPTED if accept else kind.DECLINED
        change.decided_at = timezone.now()
        change.save()
        return Response(status=status.HTTP_204_NO_CONTENT)
