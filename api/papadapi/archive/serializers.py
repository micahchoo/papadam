from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.core.files.storage import default_storage
from django.utils import timezone
from rest_framework import serializers

from papadapi.archive.conversion import conversion_failed
from papadapi.archive.models import MediaStore
from papadapi.archive.when import is_when
from papadapi.common.models import Group
from papadapi.common.serializers import QuestionsSerializer, TagsSerializer
from papadapi.users.serializers import UserSerializer

if TYPE_CHECKING:
    from datetime import date


class CareSerializer(serializers.ModelSerializer):
    """The part of the edit form that is new: only what the form sends changes."""

    opens_on = serializers.DateField(allow_null=True)

    def to_internal_value(self, data: Any) -> Any:
        sent: dict[str, Any] = {
            name: data[name] for name in self.Meta.fields if name in data
        }
        if sent.get("opens_on") == "":
            sent["opens_on"] = None
        return super().to_internal_value(sent)

    def validate_happened(self, when: str) -> str:
        if when and not is_when(when):
            raise serializers.ValidationError("A year, a month or a day of the past.")
        return when

    def validate_opens_on(self, day: date | None) -> date | None:
        if day and day <= timezone.localdate():
            raise serializers.ValidationError("Choose a day after today.")
        return day

    class Meta:
        model = MediaStore
        fields = (
            "speaker",
            "language",
            "happened",
            "licence",
            "warning",
            "opens_on",
        )


class CollectionOfRecordingSerializer(serializers.ModelSerializer):
    """What a page about a recording needs of its collection. Everybody who may
    open the recording gets it, so the members are not in it."""

    extra_group_questions = QuestionsSerializer(many=True)

    class Meta:
        model = Group
        fields = (
            "id",
            "name",
            "is_public",
            "mark",
            "map_picture",
            "extra_group_questions",
        )


class MediaStoreSerializer(serializers.ModelSerializer):
    tags = TagsSerializer(many=True, read_only=True)
    group = CollectionOfRecordingSerializer(read_only=True)
    created_by = UserSerializer(read_only=True)
    transcript_vtt_url = serializers.SerializerMethodField()

    def get_transcript_vtt_url(self, obj: MediaStore) -> str:
        name = obj.transcript_name
        return default_storage.url(name) if name else ""

    # Empty until the conversion is finished: then play the upload
    stream_url = serializers.SerializerMethodField()

    conversion_failed = serializers.SerializerMethodField()

    def get_conversion_failed(self, obj: MediaStore) -> bool:
        return conversion_failed(obj)

    def get_stream_url(self, obj: MediaStore) -> str:
        return default_storage.url(obj.stream_name) if obj.stream_name else ""

    class Meta:
        model = MediaStore
        fields = (
            "id",
            "name",
            "description",
            "speaker",
            "language",
            "happened",
            "licence",
            "warning",
            "opens_on",
            "place",
            "map_x",
            "map_y",
            "upload",
            "stream_url",
            "conversion_failed",
            "tags",
            "uuid",
            "created_at",
            "updated_at",
            "group",
            "created_by",
            "orig_size",
            "orig_name",
            "file_extension",
            "media_processing_status",
            "is_public",
            "extra_group_response",
            "transcript_vtt_url",
            "delete_at",
            "consent_at",
            "cover",
            "cover_small",
            "sound_shape",
            "clean_sound",
            "chapters",
            "turns",
            "from_guest",
        )
        read_only_fields = (
            "place",
            "map_x",
            "map_y",
            "from_guest",
            "clean_sound",
            "chapters",
            "turns",
            "sound_shape",
            "cover",
            "cover_small",
            "uuid",
            "created_at",
            "updated_at",
            "consent_at",
        )
        depth = 1
