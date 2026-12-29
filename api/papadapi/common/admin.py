from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.contrib import admin
from django.contrib.admin.widgets import AdminTextareaWidget
from djrichtextfield.models import RichTextField

if TYPE_CHECKING:
    from django.db.models import Field
    from django.forms import Field as FormField
    from django.http import HttpRequest

from papadapi.common.models import Group, Tags


class BaseAdmin(admin.ModelAdmin):
    def formfield_for_dbfield(
        self, db_field: Field[Any, Any], request: HttpRequest, **kwargs: Any
    ) -> FormField | None:
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if field and isinstance(db_field, RichTextField):
            # Its own box asks for the script of an editor, and we have no editor
            field.widget = AdminTextareaWidget()
        return field

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        # Disable delete
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        # Disable delete
        return False

    @admin.display(
        description="UUID",
        ordering="uuid",
    )
    def get_uuid_formatted(self, obj: Any) -> str | None:
        if obj:
            return str(obj.uuid)
        return None



@admin.register(Group)
class GroupAdmin(BaseAdmin):
    list_display = ("name", "is_active", "is_public", "created_at", "updated_at")
    list_filter = ("is_active", "is_public")


@admin.register(Tags)
class TagAdmin(BaseAdmin):
    list_display = ("name", "count", "created_at", "updated_at")
