from __future__ import annotations

from typing import Any

from rest_framework import serializers
from rest_framework.pagination import PageNumberPagination

from papadapi.archive.models import MediaStore
from papadapi.common.functions import find_tags

from .models import Group, Membership, Question, TagPicture, Tags


class CustomPageNumberPagination(PageNumberPagination):
    page_size_query_param = "page_size"  # items per page


class TagsSerializer(serializers.ModelSerializer):
    # Written out: the field of the model refuses a name that is there already
    name = serializers.CharField(max_length=100)

    def create(self, validated_data: dict[str, Any]) -> Tags:
        """A tag that is there already is the answer, not a fault."""
        [tag] = find_tags([validated_data["name"]])
        return tag

    class Meta:
        model = Tags
        fields = ("id", "name", "count")
        read_only_fields = ("count",)


class QuestionsSerializer(serializers.ModelSerializer):
    def create(self, validated_data: dict[str, Any]) -> Question:
        question = Question.objects.create(**validated_data)
        return question

    class Meta:
        model = Question
        fields = ("id", "question", "question_type", "question_mandatory")


class MemberSerializer(serializers.ModelSerializer):
    """A person, as in UserSerializer, with their role in this collection."""

    id = serializers.UUIDField(source="user.id")
    username = serializers.CharField(source="user.username")
    first_name = serializers.CharField(source="user.first_name")
    last_name = serializers.CharField(source="user.last_name")

    class Meta:
        model = Membership
        fields = ("id", "username", "first_name", "last_name", "role")


class GroupInListSerializer(serializers.ModelSerializer):
    """A collection in the list; the view counts for all of them in one trip."""

    media_count = serializers.IntegerField(read_only=True)
    users_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Group
        fields = (
            "id",
            "name",
            "description",
            "is_active",
            "is_public",
            "users_count",
            "delete_wait_for",
            "delete_at",
            "mark",
            "map_picture",
            "created_at",
            "updated_at",
            "media_count",
        )


class GroupSerializer(serializers.ModelSerializer):
    users = serializers.SerializerMethodField()
    extra_group_questions = QuestionsSerializer(many=True)
    media_count = serializers.SerializerMethodField()
    tag_pictures = serializers.SerializerMethodField()

    def create(self, validated_data: dict[str, Any]) -> Group:
        group = Group.objects.create(**validated_data)
        return group

    class Meta:
        model = Group
        fields = (
            "id",
            "name",
            "description",
            "is_active",
            "is_public",
            "users",
            "extra_group_questions",
            "delete_wait_for",
            "delete_at",
            "tag_pictures",
            "mark",
            "map_picture",
            "created_at",
            "updated_at",
            "media_count",
        )

    def to_representation(self, instance: Group) -> dict[str, Any]:
        whole = super().to_representation(instance)
        return {**whole, "users_count": len(whole["users"])}

    def get_users(self, obj: Group) -> list[dict[str, Any]]:
        """Read now: a prefetch in the view would show people before the change."""
        people = obj.memberships.select_related("user").order_by("id")
        return MemberSerializer(people, many=True).data  # type: ignore[return-value]

    def get_media_count(self, obj: Group) -> int:
        return MediaStore.objects.filter(group=obj.id, is_delete=False).count()

    def get_tag_pictures(self, obj: Group) -> list[dict[str, Any]]:
        """Only those that lead to a recording which everybody here can open."""
        heard = MediaStore.objects.filter(group=obj, is_public=True, is_delete=False)
        rows = TagPicture.objects.filter(
            group=obj, tag__in=heard.values("tags")
        ).order_by("tag__name")
        return [
            {"id": row.tag_id, "name": row.tag.name, "picture": row.picture}
            for row in rows.select_related("tag")
        ]
