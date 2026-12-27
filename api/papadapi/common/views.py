from __future__ import annotations

import json
from datetime import timedelta
from typing import TYPE_CHECKING, Any, cast

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count, F, Q, Value
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from rest_framework import generics, mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import (
    AllowAny,
    IsAuthenticated,
    IsAuthenticatedOrReadOnly,
)
from rest_framework.renderers import TemplateHTMLRenderer
from rest_framework.response import Response

if TYPE_CHECKING:
    from collections.abc import Mapping

    from django.db.models import QuerySet
    from rest_framework.request import Request

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common.functions import get_final_tags_count, get_related_tags, is_truthy
from papadapi.common.permissions import (
    IsGroupOwnerMemberOrReadOnly,
    other_keepers,
    role_in,
    visible_items,
)
from papadapi.common.serializers import CustomPageNumberPagination
from papadapi.users.models import User
from papadapi.users.permissions import IsSuperUser

from .models import Group, Membership, Question, Tags
from .serializers import (
    GroupSerializer,
    GroupStatsSerializer,
    TagsSerializer,
    UpdateGroupSerializer,
)


def _user_from(data: Mapping[str, Any]) -> User:
    """Return the person named in ``data["user"]``, or answer 400."""
    try:
        return User.objects.get(id=str(data.get("user")))
    except (User.DoesNotExist, DjangoValidationError) as e:
        raise ValidationError({"user": "Unknown user."}) from e


# A keeper who closed the wrong collection has at least this long to notice
MIN_DAYS_BEFORE_ERASE = 7


def _waiting_days(raw: object) -> int:
    try:
        days = int(str(raw))
    except ValueError:
        days = -1
    if not 0 <= days <= 365:
        raise ValidationError({"delete_wait_for": "Give a number from 0 to 365."})
    return days


def _keep_one_keeper(group: Group, leaving: User) -> None:
    """Refuse a change that would leave *group* with nobody to manage it."""
    if role_in(leaving, group) != Membership.Role.KEEPER:
        return
    if not other_keepers(group, leaving).exists():
        raise PermissionDenied(
            "This is the only keeper of the collection. Make another member a "
            "keeper first."
        )


class TagsViewSet(
    mixins.CreateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """
    List all tags
    """

    queryset = Tags.objects.all()
    serializer_class = TagsSerializer
    pagination_class = CustomPageNumberPagination
    permission_classes = [IsAuthenticatedOrReadOnly]

    def get_paginated_response(self, data: list[dict[str, Any]]) -> Response:
        return Response(data)

    def get_queryset(self) -> QuerySet[Tags]:
        """Hide tags that are used only in collections the user cannot see."""
        visible = visible_items(self.request.user)
        unused = Q(mediastore__isnull=True, annotation__isnull=True)
        return (
            Tags.objects.filter(
                unused
                | Q(mediastore__in=MediaStore.objects.filter(visible))
                | Q(annotation__in=Annotation.objects.filter(visible))
            )
            .distinct()
            .order_by("-count", "name")
        )


class GroupViewSet(
    mixins.CreateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """
    List all tags
    """

    queryset = Group.objects.filter(is_public=True, is_active=True)
    serializer_class = GroupSerializer
    pagination_class = CustomPageNumberPagination
    permission_classes = [IsAuthenticatedOrReadOnly]

    def get_queryset(self) -> QuerySet[Group]:
        """Collections for the browse page.

        ``?membership=joined``    → collections the user belongs to.
        ``?membership=available`` → public collections they can still join
                                     (default; preserves the original behaviour).
        Anonymous users always get the public list.
        """
        user = self.request.user
        public = Group.objects.filter(is_public=True, is_active=True)
        if user.is_anonymous:
            found = public
        elif self.request.query_params.get("membership") == "joined":
            # Private and closed ones too: a keeper must be able to open it again
            found = Group.objects.filter(users=user)
        else:
            found = public.exclude(users=user)
        # Without an order, pages can repeat or skip a collection
        return found.order_by("name", "id").prefetch_related("memberships__user")

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        data = request.data
        name = data["name"]
        description = data["description"]
        extra_questions = (
            json.loads(data["group_extra_questions"])
            if "group_extra_questions" in data
            else None
        )
        delete_wait_for = data.get("delete_wait_for", 0)
        is_active = True
        is_public = data.get("is_public", True)
        g = Group.objects.create(
            name=name,
            description=description,
            is_active=is_active,
            delete_wait_for=delete_wait_for,
            is_public=is_public,
        )
        g.save()
        if extra_questions and len(extra_questions["extra"]) > 0:
            for question in extra_questions["extra"]:
                q = Question.objects.create(
                    question=question["question"],
                    question_mandatory=question["mandatory"],
                    question_type=question["type"],
                )
                q.save()
                g.extra_group_questions.add(q)
        g.users.add(
            cast("User", request.user),
            through_defaults={"role": Membership.Role.KEEPER},
        )
        if data.get("users"):
            users = data["users"].split(",")
            if len(data["users"]) > 0:
                for user in users:
                    u = User.objects.get(id=user)
                    if u not in g.users.all():
                        g.users.add(u)
        serializer = GroupSerializer(g)
        return Response(serializer.data)

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def join(self, request: Request, pk: str | None = None) -> Response:
        """Join a public collection. A private one answers as if it did not exist."""
        public = Group.objects.filter(is_public=True, is_active=True)
        group = get_object_or_404(public, pk=pk)
        group.users.add(cast("User", request.user))
        return Response(UpdateGroupSerializer(group).data)


class GroupManagementViewSet(
    mixins.UpdateModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Consolidated viewset for group mutation operations.

    Handles: update group, add/remove user, add/remove/update custom question.
    """

    queryset = Group.objects.all()
    serializer_class = UpdateGroupSerializer
    pagination_class = CustomPageNumberPagination
    permission_classes = [IsGroupOwnerMemberOrReadOnly]
    lookup_field = "id"
    lookup_url_kwarg = "id"

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        data = request.data
        g = self.get_object()

        g.name = data.get("name", g.name)
        g.description = data.get("description", g.description)
        if "delete_wait_for" in data:
            g.delete_wait_for = _waiting_days(data["delete_wait_for"])
        if "is_public" in data:
            g.is_public = is_truthy(data["is_public"])
        if "is_active" in data:
            g.is_active = is_truthy(data["is_active"])
            if g.is_active:
                g.delete_at = None
        g.save()
        if data.get("users"):
            for user_id in data["users"].split(","):
                try:
                    u = User.objects.get(id=user_id)
                except (User.DoesNotExist, DjangoValidationError):
                    return Response(
                        {"users": f"Unknown user id: {user_id}"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                g.users.add(u)
        serializer = UpdateGroupSerializer(g)
        return Response(serializer.data)

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Close the collection now; erase it when the waiting time is over."""
        g = self.get_object()
        g.is_active = False
        g.delete_at = timezone.now() + timedelta(
            days=max(g.delete_wait_for, MIN_DAYS_BEFORE_ERASE)
        )
        g.save()
        return Response(UpdateGroupSerializer(g).data)

    @action(
        detail=False, methods=["put"],
        url_path=r"add_user/(?P<id>[^/.]+)", url_name="add-user",
    )
    def add_user(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        self.kwargs["id"] = kwargs["id"]
        data = request.data
        g = self.get_object()

        u = _user_from(data)
        g.users.add(u)
        serializer = UpdateGroupSerializer(g)
        return Response(serializer.data)

    @action(
        detail=False, methods=["put"],
        url_path=r"remove_user/(?P<id>[^/.]+)", url_name="remove-user",
    )
    def remove_user(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        self.kwargs["id"] = kwargs["id"]
        data = request.data
        g = self.get_object()

        u = _user_from(data)
        if g.users.filter(pk=u.pk).exists():
            _keep_one_keeper(g, u)
        g.users.remove(u)
        return Response(UpdateGroupSerializer(g).data)

    @action(
        detail=False, methods=["put"],
        url_path=r"set_role/(?P<id>[^/.]+)", url_name="set-role",
    )
    def set_role(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Make a member a listener, a contributor or a keeper."""
        self.kwargs["id"] = kwargs["id"]
        g = self.get_object()
        member = _user_from(request.data)
        role = request.data.get("role")
        if role not in Membership.Role.values:
            raise ValidationError({"role": "Unknown role."})
        if role != Membership.Role.KEEPER:
            _keep_one_keeper(g, member)
        get_object_or_404(g.memberships, user=member)
        g.memberships.filter(user=member).update(role=role)
        return Response(UpdateGroupSerializer(g).data)

    @action(
        detail=False, methods=["put"],
        url_path=r"remove_question/(?P<id>[^/.]+)",
        url_name="remove-question",
    )
    def remove_question(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Remove a custom question from group."""
        self.kwargs["id"] = kwargs["id"]
        data = request.data
        g = self.get_object()

        question_id = data["question_id"]
        question = get_object_or_404(g.extra_group_questions, id=question_id)
        g.extra_group_questions.remove(question)
        if is_truthy(data.get("remove_existing_data", False)):
            media_list = MediaStore.objects.filter(group=g)
            modified_media: list[MediaStore] = []
            for media in media_list:
                egr: list[dict[str, Any]] = media.extra_group_response or []
                for resp in egr:
                    if question.id == int(resp["question_id"]):
                        egr.remove(resp)
                media.extra_group_response = egr
                modified_media.append(media)
            if modified_media:
                MediaStore.objects.bulk_update(modified_media, ["extra_group_response"])
        serializer = UpdateGroupSerializer(g)
        return Response(serializer.data)

    @action(
        detail=False, methods=["put"],
        url_path=r"add_question/(?P<id>[^/.]+)",
        url_name="add-question",
    )
    def add_question(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        self.kwargs["id"] = kwargs["id"]
        data = request.data
        g = self.get_object()

        question = Question.objects.create(
            question=data["question"],
            question_mandatory=data["mandatory"],
            question_type=data["type"],
        )
        question.save()
        g.extra_group_questions.add(question)
        if is_truthy(data.get("add_default_value", False)):
            media_list = MediaStore.objects.filter(group=g)
            modified_media: list[MediaStore] = []
            for media in media_list:
                egr: list[dict[str, Any]] = media.extra_group_response or []
                egr.append(
                    {
                        "question_id": question.id,
                        "question": question.question,
                        "question_type": question.question_type,
                        "question_mandatory": question.question_mandatory,
                        "response": data.get("default_value", ""),
                    }
                )
                media.extra_group_response = egr
                modified_media.append(media)
            if modified_media:
                MediaStore.objects.bulk_update(modified_media, ["extra_group_response"])

        serializer = UpdateGroupSerializer(g)
        return Response(serializer.data)

    @action(
        detail=False, methods=["put"],
        url_path=r"update_question/(?P<id>[^/.]+)",
        url_name="update-question",
    )
    def update_question(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        self.kwargs["id"] = kwargs["id"]
        data = request.data
        g = self.get_object()

        question_id = data["question_id"]
        question = data["question"]
        q = get_object_or_404(g.extra_group_questions, id=question_id)
        q.question = question if question else q.question
        q.save()
        media_list = MediaStore.objects.filter(group=g)
        modified_media: list[MediaStore] = []
        for media in media_list:
            egr: list[dict[str, Any]] = media.extra_group_response or []
            for resp in egr:
                if q.id == int(resp["question_id"]):
                    resp["question"] = q.question
            media.extra_group_response = egr
            modified_media.append(media)
        if modified_media:
            MediaStore.objects.bulk_update(modified_media, ["extra_group_response"])
        serializer = UpdateGroupSerializer(g)
        return Response(serializer.data)


class InstanceGroupStats(viewsets.GenericViewSet, generics.ListAPIView):

    queryset = Group.objects.all()
    serializer_class = GroupStatsSerializer
    pagination_class = CustomPageNumberPagination
    permission_classes = [IsSuperUser]

    def get_paginated_response(self, data: list[dict[str, Any]]) -> Response:
        return Response(data)

    def get_queryset(self) -> QuerySet[Group]:
        data = (
            Group.objects.values("id")
            .annotate(created_date=TruncDate("created_at"))
            .order_by("created_date")
            .values("created_date")
            .annotate(**{"total": Count("created_date")})
        )
        return data  # type: ignore[return-value]


class GroupTagGraphView(viewsets.GenericViewSet, generics.RetrieveAPIView):
    queryset = Group.objects.all()
    serializer_class = GroupStatsSerializer
    pagination_class = CustomPageNumberPagination
    permission_classes = [IsGroupOwnerMemberOrReadOnly]
    lookup_field = "id"
    lookup_url_kwarg = "id"

    def get_paginated_response(self, data: list[dict[str, Any]]) -> Response:
        return Response(data)

    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        group_id = self.kwargs.get("id")
        if group_id:
            # 404 for an unknown group rather than silently returning an
            # empty graph with 200.
            get_object_or_404(Group, id=group_id)
            visible = visible_items(request.user)
            media_tags_count = (
                MediaStore.objects.filter(visible, group=group_id)
                .values("tags")
                .annotate(symbolSize=Count("tags"))
                .annotate(name=F('tags__name'))
                .annotate(id=F("tags__id"))
                .annotate(tag_in=Value("media"))
                .annotate(category=Value(0))
                .values("id", "name", "symbolSize", "tag_in", "category")
            )
            annotation_tags_count = (
                Annotation.objects.filter(visible, group=group_id)
                .values("tags")
                .annotate(symbolSize=Count("tags"))
                .annotate(name=F('tags__name'))
                .annotate(id=F("tags__id"))
                .annotate(tag_in=Value("annotation"))
                .annotate(value=Value(1))
                .annotate(category=Value(1))
                .values("id", "name", "symbolSize", "tag_in", "category")
            )

            tags_count = get_final_tags_count(
                list(media_tags_count), list(annotation_tags_count)
            )

            ## Now generate the links
            links: list[dict[str, int]] = []
            for tc in tags_count:
                tcid = tc["id"]
                links += get_related_tags(group_id, tcid, links)
            shown = {tc["id"] for tc in tags_count}
            links = [link for link in links if link["target"] in shown]
            return Response({
                "nodes": tags_count,
                "links": links,
                "categories": [
                    {"name": "Media"},
                    {"name": "Annotation"},
                    {"name": "Media+Annotation"},
                ],
            })
        return Response(status=status.HTTP_404_NOT_FOUND)


class RedirectToUIView(generics.GenericAPIView):
    renderer_classes = [TemplateHTMLRenderer]
    permission_classes = [AllowAny]

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return redirect("/ui" + request.path)  # type: ignore[return-value]


class HealthCheck(generics.GenericAPIView):
    permission_classes = [AllowAny]

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return Response(status=200)


class RuntimeConfigView(generics.GenericAPIView):
    """Serve runtime config to the SvelteKit SPA.

    The browser fetches /config.json on startup to discover the API and CRDT
    WebSocket URLs. Values come from PUBLIC_API_URL and PUBLIC_CRDT_URL env vars
    (set in service_config.env). Returns empty strings if not configured so the
    SPA can fall back gracefully in local dev.
    """

    permission_classes = [AllowAny]

    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        from django.conf import settings

        return Response(
            {
                "API_URL": getattr(settings, "PUBLIC_API_URL", ""),
                "CRDT_URL": getattr(settings, "PUBLIC_CRDT_URL", ""),
                # Without a mail server, "forgot password" cannot work
                "EMAIL": bool(settings.EMAIL_HOST),
            }
        )
