from __future__ import annotations

from django.core.files.storage import default_storage
from rest_framework import serializers

from papadapi.archive.conversion import conversion_failed
from papadapi.archive.models import MediaStore
from papadapi.common.serializers import GroupSerializer, TagsSerializer
from papadapi.users.serializers import UserSerializer


class MediaStoreSerializer(serializers.ModelSerializer):
    tags = TagsSerializer(many=True, read_only=True)
    group = GroupSerializer(read_only=True)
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
            "sound_shape",
        )
        read_only_fields = (
            "sound_shape",
            "cover",
            "uuid",
            "created_at",
            "updated_at",
            "consent_at",
        )
        depth = 1
