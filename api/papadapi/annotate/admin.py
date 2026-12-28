from __future__ import annotations

from typing import TYPE_CHECKING

from django.contrib import admin, messages
from django.db import transaction

if TYPE_CHECKING:
    from django.db.models import QuerySet
    from django.http import HttpRequest

from papadapi.annotate.models import Annotation
from papadapi.annotate.permissions import to_uuid
from papadapi.archive.models import MediaStore
from papadapi.common.admin import BaseAdmin
from papadapi.common.bin import WITH_ITS_RECORDING


@admin.register(Annotation)
class AnnotationAdmin(BaseAdmin):
    list_display = (
        "get_uuid_formatted",
        "media_reference_id",
        "annotation_text",
        "is_delete",
        "created_at",
        "updated_at",
        "is_instance_admin_withheld",
    )
    # Not the recording: the page would hold a link for each one that has a note
    list_filter = ("is_delete", "is_instance_admin_withheld")
    search_fields = ("=media_reference_id", "=uuid", "annotation_text")
    actions = ["admin_withhold_annotation", "admin_unblock_annotation"]

    @admin.action(description="Withhold selected annotation")
    def admin_withhold_annotation(
        self, request: HttpRequest, queryset: QuerySet[Annotation],
    ) -> None:

        # Without a time nothing else brings it back: not the bin, not its recording
        queryset.update(
            is_instance_admin_withheld=True, is_delete=True, delete_at=None
        )
        self.message_user(
            request, "selected annotation successfully withheld", messages.SUCCESS
        )

    @admin.action(description="Unblock selected annotation")
    @transaction.atomic
    def admin_unblock_annotation(
        self, request: HttpRequest, queryset: QuerySet[Annotation],
    ) -> None:

        chosen = list(queryset)
        queryset.update(is_instance_admin_withheld=False, is_delete=False)
        for note in chosen:
            uuid = to_uuid(note.media_reference_id)
            on = MediaStore.objects.filter(uuid=uuid).first() if uuid else None
            if on and on.is_delete:
                # It waits for its recording and comes back with it
                Annotation.objects.filter(pk=note.pk).update(
                    is_delete=True, delete_at=on.delete_at or WITH_ITS_RECORDING
                )
        self.message_user(
            request, "selected meida successfully unblocked", messages.SUCCESS
        )
