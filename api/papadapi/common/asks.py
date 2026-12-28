"""Ask to join a private collection. A keeper says yes or no.

The answer to a stranger never names the collection: only that somebody was asked.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.common.activity import Did, Kind, write_down
from papadapi.common.models import Group, JoinRequest, Membership
from papadapi.common.permissions import managed_groups, role_in

if TYPE_CHECKING:
    from django.db.models import QuerySet
    from rest_framework.request import Request

    from papadapi.users.models import User


class AskForm(serializers.Serializer):
    words = serializers.CharField(max_length=300, allow_blank=True, default="")


class AnswerForm(serializers.Serializer):
    # Never a keeper at once: a stranger first shows what they do
    answer = serializers.ChoiceField(
        ["no", Membership.Role.LISTENER.value, Membership.Role.CONTRIBUTOR.value]
    )


class ForKeeperSerializer(serializers.ModelSerializer):
    who = serializers.CharField(source="user.username")
    full_name = serializers.CharField(source="user.get_full_name")
    hello = serializers.FileField(source="user.hello", use_url=True)
    group_name = serializers.CharField(source="group.name")

    class Meta:
        model = JoinRequest
        fields = (
            "id",
            "who",
            "full_name",
            "hello",
            "words",
            "group",
            "group_name",
            "created_at",
        )


class AskToJoinView(APIView):
    permission_classes = [IsAuthenticated]

    def _group(self, request: Request, group_id: int) -> Group:
        group = get_object_or_404(Group, pk=group_id, is_active=True, is_public=False)
        if role_in(request.user, group) is not None:
            self.permission_denied(request)
        return group

    def get(self, request: Request, group_id: int) -> Response:
        group = self._group(request, group_id)
        mine = JoinRequest.objects.filter(group=group, user=request.user.pk).first()
        state = "" if mine is None else "no" if mine.refused else "waiting"
        return Response({"state": state})

    def post(self, request: Request, group_id: int) -> Response:
        """Once: a person who was refused cannot ask again and again."""
        group = self._group(request, group_id)
        form = AskForm(data=request.data)
        form.is_valid(raise_exception=True)
        mine, _ = JoinRequest.objects.get_or_create(
            group=group,
            user=cast("User", request.user),
            defaults={"words": form.validated_data["words"]},
        )
        return Response(
            {"state": "no" if mine.refused else "waiting"},
            status=status.HTTP_201_CREATED,
        )


class JoinRequestsView(APIView):
    """What waits for me as a keeper, the oldest first."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        waiting = waiting_requests(cast("User", request.user))
        rows = waiting.select_related("user", "group").order_by("created_at")
        context = {"request": request}
        return Response(ForKeeperSerializer(rows, many=True, context=context).data)


def waiting_requests(me: User) -> QuerySet[JoinRequest]:
    return JoinRequest.objects.filter(
        group__in=managed_groups(me).filter(is_active=True),
        refused=False,
        user__is_active=True,
    )


class JoinRequestView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request: Request, pk: int) -> Response:
        me = cast("User", request.user)
        # Locked: two keepers can answer at the same moment
        asked = get_object_or_404(
            JoinRequest.objects.select_for_update(),
            pk=pk,
            refused=False,
            group__in=managed_groups(me),
        )
        form = AnswerForm(data=request.data)
        form.is_valid(raise_exception=True)
        answer = form.validated_data["answer"]
        if answer == "no":
            asked.refused = True
            asked.save(update_fields=["refused"])
        else:
            asked.group.users.add(asked.user, through_defaults={"role": answer})
            write_down(me, asked.group, Did.ADDED, Kind.PERSON, asked.user.username)
            asked.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
