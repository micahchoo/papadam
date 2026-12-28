from django.contrib import admin, messages
from django.contrib.auth.models import Group
from django.db.models import QuerySet
from django.http import HttpRequest

from papadapi.common.admin import BaseAdmin
from papadapi.users.models import SecondStep, User
from papadapi.users.second_step import AdministrationLogin

admin.site.unregister(Group)
admin.site.login_form = AdministrationLogin
admin.site.login_template = "admin/login_with_code.html"


@admin.register(SecondStep)
class SecondStepAdmin(admin.ModelAdmin):
    """Phone and paper are both lost: delete the row, and the password is enough."""

    list_display = ("user", "on_since")
    fields = ("user", "on_since")
    readonly_fields = ("user", "on_since")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False



@admin.register(User)
class UserAdmin(BaseAdmin):
    list_display = ("name", "username", "is_active", "last_login", "date_joined")
    list_filter = ("is_superuser",)
    actions = ["admin_withhold_user", "admin_unblock_user"]

    @admin.action(description="Withhold selected user")
    def admin_withhold_user(
        self, request: HttpRequest, queryset: QuerySet[User],
    ) -> None:
        queryset.update(is_active=False)
        self.message_user(
            request, "selected User successfully withheld", messages.SUCCESS
        )

    @admin.action(description="Unblock selected user")
    def admin_unblock_user(
        self, request: HttpRequest, queryset: QuerySet[User],
    ) -> None:
        queryset.update(is_active=True)
        self.message_user(
            request, "selected User successfully unblocked", messages.SUCCESS
        )

    @admin.display(
        description="Full Name"
    )
    def name(self, obj: User) -> str | None:
        if obj:
            return str(obj.first_name + obj.last_name)
        return None

