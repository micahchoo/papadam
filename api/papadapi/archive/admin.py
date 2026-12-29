from __future__ import annotations

from typing import TYPE_CHECKING

from django.contrib import admin, messages
from django.db import transaction

if TYPE_CHECKING:
    from django.db.models import QuerySet
    from django.http import HttpRequest

from papadapi.archive.models import MediaStore
from papadapi.common.admin import BaseAdmin
from papadapi.common.bin import WITH_ITS_RECORDING, binned, restored


@admin.register(MediaStore)
class MediaStoreAdmin(BaseAdmin):
    list_display = (
        "get_uuid_formatted",
        "name",
        "group",
        "is_delete",
        "created_at",
        "updated_at",
        "is_instance_admin_withheld",
    )
    list_filter = ("group", "is_delete", "is_instance_admin_withheld")
    actions = ["admin_withhold_media", "admin_unblock_media"]

    @admin.action(description="Withhold selected media")
    @transaction.atomic
    def admin_withhold_media(
        self, request: HttpRequest, queryset: QuerySet[MediaStore],
    ) -> None:

        # Read first: with a filter on the page, it holds none of them afterwards
        chosen = list(queryset)
        # Without a time nobody else can take it back from the bin, and it is not erased
        queryset.update(
            is_instance_admin_withheld=True, is_delete=True, delete_at=None
        )
        # update() sends no signal, and the lists show a note by its own marks
        for media in chosen:
            if media.delete_at:
                # It was in the bin: its notes must now wait for the administrator too
                restored.send(MediaStore, item=media, delete_at=media.delete_at)
            binned.send(MediaStore, item=media, delete_at=WITH_ITS_RECORDING)
        self.message_user(
            request, "selected media successfully withheld", messages.SUCCESS
        )

    @admin.action(description="Unblock selected media")
    @transaction.atomic
    def admin_unblock_media(
        self, request: HttpRequest, queryset: QuerySet[MediaStore],
    ) -> None:

        chosen = list(queryset)
        queryset.update(is_instance_admin_withheld=False, is_delete=False)
        for media in chosen:
            restored.send(MediaStore, item=media, delete_at=WITH_ITS_RECORDING)
        self.message_user(
            request, "selected meida successfully unblocked", messages.SUCCESS
        )


admin.site.disable_action("delete_selected")
