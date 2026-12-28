"""A visitor records once through a link, with no account.

What a guest sends is for the members only until a keeper opens it to
everybody. So a link in the wrong hands can publish nothing. The guest can take
it back at once with the paper slip, a signed word, that they get for it.
"""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from papadapi.common.activity import Did, Kind, write_down
from papadapi.common.body import fields_of
from papadapi.common.models import Group
from papadapi.common.permissions import managed_groups, user_can_manage

from .conversion import start_conversion
from .models import GuestLink, MediaStore

if TYPE_CHECKING:
    from django.db.models import QuerySet
    from rest_framework.request import Request

    from papadapi.users.models import User

VALID_DAYS = 7
MOST_BYTES = 200 * 1024 * 1024
_SALT = "guest-recording"
_UNDO_SECONDS = 24 * 3600


class LinkSerializer(serializers.ModelSerializer):
    people = serializers.ChoiceField([1, 30], write_only=True)
    chats = serializers.SerializerMethodField()

    def get_chats(self, link: GuestLink) -> dict[str, str]:
        """The same link for people who already have Telegram or WhatsApp."""
        found = {}
        if settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_BOT_NAME:
            bot = quote(settings.TELEGRAM_BOT_NAME)
            found["telegram"] = f"https://t.me/{bot}?start={link.token}"
        if settings.WHATSAPP_TOKEN and settings.WHATSAPP_NUMBER:
            text = quote(f"{link.group.name} {link.token}")
            found["whatsapp"] = f"https://wa.me/{settings.WHATSAPP_NUMBER}?text={text}"
        return found

    class Meta:
        model = GuestLink
        fields = ("token", "left", "expires_at", "people", "chats")
        read_only_fields = ("token", "left", "expires_at")


class GuestForm(serializers.Serializer):
    who = serializers.CharField(max_length=200)
    name = serializers.CharField(max_length=300, allow_blank=True, default="")
    upload = serializers.FileField()

    def validate_upload(self, file: Any) -> Any:
        if not str(file.content_type).startswith(("audio/", "video/")):
            raise serializers.ValidationError("Sound or video is needed.")
        if file.size > MOST_BYTES:
            raise serializers.ValidationError("This is too large.")
        return file


def usable_links() -> QuerySet[GuestLink]:
    now = timezone.now()
    return GuestLink.objects.filter(
        expires_at__gt=now, left__gt=0, group__is_active=True
    )


class GroupGuestLinkView(APIView):
    """The link of one collection: see it, make a new one, stop it."""

    permission_classes = [IsAuthenticated]

    def _group(self, request: Request, group_id: int) -> Group:
        group = get_object_or_404(Group, pk=group_id, is_active=True)
        if not user_can_manage(request.user, group):
            self.permission_denied(request)
        return group

    def get(self, request: Request, group_id: int) -> Response:
        link = usable_links().filter(group=self._group(request, group_id)).first()
        return Response({"link": link and LinkSerializer(link).data})

    def post(self, request: Request, group_id: int) -> Response:
        group = self._group(request, group_id)
        form = LinkSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        GuestLink.objects.filter(group=group).delete()
        link = GuestLink.objects.create(
            group=group,
            left=form.validated_data["people"],
            expires_at=timezone.now() + timedelta(days=VALID_DAYS),
        )
        return Response({"link": LinkSerializer(link).data})

    def delete(self, request: Request, group_id: int) -> Response:
        GuestLink.objects.filter(group=self._group(request, group_id)).delete()
        return Response({"link": None})


class GuestView(APIView):
    """What a guest sees, and sends."""

    permission_classes = [AllowAny]

    def get(self, request: Request, token: str) -> Response:
        link = get_object_or_404(usable_links().select_related("group"), token=token)
        return Response({"group_name": link.group.name})

    def post(self, request: Request, token: str) -> Response:
        link = get_object_or_404(usable_links().select_related("group"), token=token)
        form = GuestForm(data=request.data)
        form.is_valid(raise_exception=True)
        said = form.validated_data
        name = said["name"] or said["who"]
        media = take_from_guest(link.token, said["who"], name, said["upload"])
        if media is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        undo = signing.dumps(str(media.uuid), salt=_SALT)
        return Response({"undo": undo}, status=status.HTTP_201_CREATED)


def take_from_guest(token: str, who: str, name: str, file: Any) -> MediaStore | None:
    """Keep it for the members. None when the link is used up, old or stopped."""
    with transaction.atomic():
        link = usable_links().select_related("group").filter(token=token).first()
        # In the database, so that two guests cannot use the last place
        if not link or not usable_links().filter(pk=link.pk).update(left=F("left") - 1):
            return None
        media = MediaStore(
            name=name[:300],
            speaker=who[:200],
            group=link.group,
            from_guest=True,
            is_public=False,
            orig_name=(file.name or "")[:500],
            orig_size=file.size,
            file_extension=file.content_type[:50],
        )
        media.upload = file
        media.save()
        write_down(None, link.group, Did.ADDED, Kind.RECORDING, media.name, media.uuid)
    start_conversion(media)
    return media


def take_out_again(media: MediaStore) -> None:
    if media.is_delete:
        return
    media.put_in_bin()
    write_down(None, media.group, Did.REMOVED, Kind.RECORDING, media.name, media.uuid)


class GuestUndoView(APIView):
    """The guest thinks again. Not after a day: the slip may lie around."""

    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        try:
            slip = str(fields_of(request).get("undo", ""))
            uuid = signing.loads(slip, salt=_SALT, max_age=_UNDO_SECONDS)
        except signing.BadSignature:
            return Response(status=status.HTTP_404_NOT_FOUND)
        media = get_object_or_404(MediaStore, uuid=uuid, from_guest=True)
        take_out_again(media)
        return Response(status=status.HTTP_204_NO_CONTENT)


def new_from_guests(me: User) -> QuerySet[MediaStore]:
    """For the keepers, for as long as nobody opened it or removed it."""
    lately = timezone.now() - timedelta(days=30)
    return MediaStore.objects.filter(
        from_guest=True,
        is_public=False,
        is_delete=False,
        created_at__gt=lately,
        group__is_active=True,
        group__in=managed_groups(me),
    ).order_by("-created_at")
