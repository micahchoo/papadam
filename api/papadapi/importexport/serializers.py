from typing import Any

from rest_framework import serializers

# Common
# Archive
from papadapi.importexport.models import IERequest


class ExportGroupDataSerializer(serializers.ModelSerializer):
    class Meta:
        model = IERequest
        fields = (
            "request_id",
            "requested_at",
            "request_type",
            "is_authorized",
            "is_complete",
            "ie_metadata",
            "completed_at",
            "detail",
            "requested_file",
        )
        read_only_fields = ("request_id", "requested_at", "completed_at")


class ImportScopeSerializer(serializers.Serializer):
    """Where an import goes, and what to change about a new collection."""

    type = serializers.ChoiceField(choices=["auto", "group", "archive", "annotation"])
    name = serializers.CharField(required=False, max_length=100)
    description = serializers.CharField(required=False, allow_blank=True)
    is_public = serializers.BooleanField(required=False)
    import_into_group = serializers.IntegerField(required=False)
    import_for_media = serializers.UUIDField(required=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        needs = {"archive": "import_into_group", "annotation": "import_for_media"}
        field = needs.get(attrs["type"])
        if field and field not in attrs:
            raise serializers.ValidationError({field: "This field is required."})
        return attrs
