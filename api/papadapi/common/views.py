from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, cast

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count, Exists, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect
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
from rest_framework.views import APIView

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from django.db.models import QuerySet
    from rest_framework.request import Request
    from rest_framework.serializers import BaseSerializer

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common.activity import Did, Kind, write_down
from papadapi.common.answers import Answers, answer_to
from papadapi.common.bin import erase_time
from papadapi.common.body import fields_of
from papadapi.common.functions import is_truthy
from papadapi.common.permissions import (
    IsGroupOwnerMemberOrReadOnly,
    other_keepers,
    role_in,
    visible_items,
)
from papadapi.common.serializers import CustomPageNumberPagination
from papadapi.common.stats import daily_counts
from papadapi.common.tag_graph import tag_graph
from papadapi.users.models import User
from papadapi.users.permissions import IsSuperUser

from .models import Group, Membership, Question, TagPicture, Tags
from .serializers import (
    GroupInListSerializer,
    GroupSerializer,
    QuestionsSerializer,
    TagsSerializer,
)


def _user_from(data: Mapping[str, Any]) -> User:
    """Return the person named in ``data["user"]``, or answer 400."""
    try:
        return User.objects.get(id=str(data.get("user")))
    except (User.DoesNotExist, DjangoValidationError) as e:
        raise ValidationError({"user": "Unknown user."}) from e


def _change_answers(group: Group, change: Callable[[Answers], Answers]) -> None:
    """Apply *change* to the answers of every recording in *group*."""
    recordings = list(MediaStore.objects.filter(group=group))
    for media in recordings:
        media.extra_group_response = change(media.extra_group_response or [])
    MediaStore.objects.bulk_update(
        recordings, ["extra_group_response"], batch_size=500
    )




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


# A name exists once, so no two tags have the same place
TAG_ORDER = ("-count", "name")


class TagsViewSet(
    mixins.CreateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """
    List all tags
    """

    queryset = Tags.objects.all()
    serializer_class = TagsSerializer
    pagination_class = CustomPageNumberPagination
    permission_classes = [IsAuthenticatedOrReadOnly]

    def paginate_queryset(
        self, queryset: QuerySet[Any] | Sequence[Any]
    ) -> list[Any] | None:
        # Only a client that names a page needs the count: that page may not
        # exist. The first page always does.
        if {"page", "page_size"} & self.request.query_params.keys():
            return super().paginate_queryset(queryset)
        size = CustomPageNumberPagination.page_size
        # To know what this person may see of every tag reads every recording and
        # note. The first tags of the same order are nearly always enough.
        most_used = Tags.objects.order_by(*TAG_ORDER).values("pk")[:50]
        seen = cast("QuerySet[Tags]", queryset)
        first = list(seen.filter(pk__in=most_used)[:size])
        return first if len(first) == size else list(seen[:size])

    def get_paginated_response(self, data: list[dict[str, Any]]) -> Response:
        return Response(data)

    def get_queryset(self) -> QuerySet[Tags]:
        """Hide tags that are used only on what the user cannot see."""
        visible = Q(visible_items(self.request.user), is_delete=False)
        # Exists, not a join: a join makes a row for each recording times each note
        recordings = MediaStore.objects.filter(tags=OuterRef("pk"))
        notes = Annotation.objects.filter(tags=OuterRef("pk"))
        # Unused goes first: measured on Postgres, the other order takes twice as long
        return Tags.objects.filter(
            (~Exists(recordings) & ~Exists(notes))
            | Exists(recordings.filter(visible))
            | Exists(notes.filter(visible))
        ).order_by(*TAG_ORDER)


def _how_many(things: QuerySet[Any]) -> Coalesce:
    """The number of *things* in each collection. Two joins would multiply them."""
    in_group = things.filter(group=OuterRef("pk")).order_by().values("group")
    return Coalesce(Subquery(in_group.annotate(n=Count("pk")).values("n")), 0)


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
        return found.order_by("name", "id").annotate(
            media_count=_how_many(MediaStore.objects.filter(is_delete=False)),
            users_count=_how_many(Membership.objects.all()),
        )

    def get_serializer_class(self) -> type[BaseSerializer[Any]]:
        return GroupInListSerializer if self.action == "list" else GroupSerializer

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        data = fields_of(request)
        name = data.get("name")
        if not name:
            raise ValidationError({"name": "A collection needs a name."})
        description = data.get("description", "")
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
        if role_in(request.user, group) is None:
            group.users.add(cast("User", request.user))
            me = request.user.get_username()
            write_down(request.user, group, Did.ADDED, Kind.PERSON, me)
        return Response(GroupSerializer(group).data)


class GroupManagementViewSet(
    mixins.UpdateModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Consolidated viewset for group mutation operations.

    Handles: update group, add/remove user, add/remove/update custom question.
    """

    queryset = Group.objects.all()
    serializer_class = GroupSerializer
    pagination_class = CustomPageNumberPagination
    permission_classes = [IsGroupOwnerMemberOrReadOnly]
    lookup_field = "id"
    lookup_url_kwarg = "id"

    def update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        data = fields_of(request)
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
        write_down(request.user, g, Did.CHANGED, Kind.COLLECTION, g.name)
        serializer = GroupSerializer(g)
        return Response(serializer.data)

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Close the collection now; erase it when the waiting time is over."""
        g = self.get_object()
        g.is_active = False
        g.delete_at = erase_time(g)
        g.save()
        return Response(GroupSerializer(g).data)

    @action(
        detail=False, methods=["put"],
        url_path=r"add_user/(?P<id>[^/.]+)", url_name="add-user",
    )
    def add_user(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        self.kwargs["id"] = kwargs["id"]
        data = fields_of(request)
        g = self.get_object()

        u = _user_from(data)
        if role_in(u, g) is None:
            g.users.add(u)
            write_down(request.user, g, Did.ADDED, Kind.PERSON, u.username)
        serializer = GroupSerializer(g)
        return Response(serializer.data)

    @action(
        detail=False, methods=["put"],
        url_path=r"remove_user/(?P<id>[^/.]+)", url_name="remove-user",
    )
    def remove_user(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        self.kwargs["id"] = kwargs["id"]
        data = fields_of(request)
        g = self.get_object()

        u = _user_from(data)
        if g.users.filter(pk=u.pk).exists():
            _keep_one_keeper(g, u)
            write_down(request.user, g, Did.REMOVED, Kind.PERSON, u.username)
        g.users.remove(u)
        return Response(GroupSerializer(g).data)

    @action(
        detail=False, methods=["put"],
        url_path=r"set_role/(?P<id>[^/.]+)", url_name="set-role",
    )
    def set_role(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Make a member a listener, a contributor or a keeper."""
        self.kwargs["id"] = kwargs["id"]
        g = self.get_object()
        member = _user_from(fields_of(request))
        role = fields_of(request).get("role")
        if role not in Membership.Role.values:
            raise ValidationError({"role": "Unknown role."})
        if role != Membership.Role.KEEPER:
            _keep_one_keeper(g, member)
        get_object_or_404(g.memberships, user=member)
        g.memberships.filter(user=member).update(role=role)
        write_down(request.user, g, Did.CHANGED, Kind.PERSON, member.username)
        return Response(GroupSerializer(g).data)

    @action(
        detail=False, methods=["put"],
        url_path=r"remove_question/(?P<id>[^/.]+)",
        url_name="remove-question",
    )
    def remove_question(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Remove a custom question from group."""
        self.kwargs["id"] = kwargs["id"]
        data = fields_of(request)
        g = self.get_object()

        question_id = data.get("question_id")
        question = get_object_or_404(g.extra_group_questions, id=question_id)
        g.extra_group_questions.remove(question)
        if is_truthy(data.get("remove_existing_data", False)):
            _change_answers(
                g,
                lambda old: [a for a in old if int(a["question_id"]) != question.id],
            )
        serializer = GroupSerializer(g)
        return Response(serializer.data)

    @action(
        detail=False, methods=["put"],
        url_path=r"add_question/(?P<id>[^/.]+)",
        url_name="add-question",
    )
    def add_question(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        self.kwargs["id"] = kwargs["id"]
        data = fields_of(request)
        g = self.get_object()

        form = QuestionsSerializer(
            data={
                "question": data.get("question"),
                "question_type": data.get("type"),
                "question_mandatory": is_truthy(data.get("mandatory", False)),
            }
        )
        form.is_valid(raise_exception=True)
        question = form.save()
        g.extra_group_questions.add(question)
        if is_truthy(data.get("add_default_value", False)):
            default = answer_to(question, str(data.get("default_value", "")))
            _change_answers(g, lambda old: [*old, default])

        serializer = GroupSerializer(g)
        return Response(serializer.data)

    @action(
        detail=False, methods=["put"],
        url_path=r"update_question/(?P<id>[^/.]+)",
        url_name="update-question",
    )
    def update_question(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        self.kwargs["id"] = kwargs["id"]
        data = fields_of(request)
        g = self.get_object()

        question_id = data.get("question_id")
        question = data.get("question")
        q = get_object_or_404(g.extra_group_questions, id=question_id)
        q.question = question if question else q.question
        q.save()
        _change_answers(
            g,
            lambda old: [
                {**a, "question": q.question} if int(a["question_id"]) == q.id else a
                for a in old
            ],
        )
        serializer = GroupSerializer(g)
        return Response(serializer.data)


class InstanceGroupStats(viewsets.GenericViewSet):
    permission_classes = [IsSuperUser]

    def list(self, request: Request) -> Response:
        return Response(daily_counts(Group.objects.all()))


class GroupTagGraphView(viewsets.GenericViewSet):
    permission_classes = [IsGroupOwnerMemberOrReadOnly]
    lookup_field = "id"

    def retrieve(self, request: Request, id: str) -> Response:
        group = get_object_or_404(Group, id=id)
        seen = Q(visible_items(request.user), group=group, is_delete=False)
        return Response(
            tag_graph(MediaStore.objects.filter(seen), Annotation.objects.filter(seen))
        )


class TagPictureView(APIView):
    """A keeper gives a tag a picture; an empty one takes it away."""

    permission_classes = [IsGroupOwnerMemberOrReadOnly]

    def put(self, request: Request, id: int) -> Response:
        group = get_object_or_404(Group, id=id)
        tag = get_object_or_404(Tags, id=fields_of(request).get("tag"))
        picture = fields_of(request).get("picture")
        if not isinstance(picture, str) or len(picture) > 16 or not _no_words(picture):
            return Response(
                {"picture": "One emoji is needed."}, status=status.HTTP_400_BAD_REQUEST
            )
        if picture:
            TagPicture.objects.update_or_create(
                group=group, tag=tag, defaults={"picture": picture}
            )
        else:
            TagPicture.objects.filter(group=group, tag=tag).delete()
        return Response(GroupSerializer(group).data)


def _no_words(text: str) -> bool:
    return not any(c.isascii() or c.isalnum() for c in text)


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
