
from typing import Any

from djoser.serializers import UserDeleteSerializer
from rest_framework import serializers

from papadapi.common.models import Group
from papadapi.users.models import User


class UsersAPIGroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = Group
        fields = (
            "id",
            "name",
            "description",
            "is_public",
            "created_at",
            "updated_at",
        )


class UserMEApiSerializer(serializers.ModelSerializer):
    groups = serializers.SerializerMethodField()
    users_count = serializers.SerializerMethodField()
    current_password = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "current_password",
            "is_superuser",
            "groups",
            "users_count",
        )
        read_only_fields = ("username", "is_superuser")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Ask for the password before the recovery address changes.

        Whoever controls that address can reset the password.
        """
        password = attrs.pop("current_password", "")
        user = self.instance
        if (
            isinstance(user, User)
            and attrs.get("email", user.email) != user.email
            and not user.check_password(password)
        ):
            raise serializers.ValidationError(
                {"current_password": "Enter your password to change the email."}
            )
        return attrs

    def get_groups(self, obj: User) -> list[dict[str, object]]:
        groups_user_in = Group.objects.filter(users__in=[obj])
        return UsersAPIGroupSerializer(groups_user_in, many=True).data  # type: ignore[return-value]

    def get_users_count(self, obj: User) -> int:
        """Count of distinct users across all groups this user belongs to."""
        user_groups = Group.objects.filter(users__in=[obj])
        return User.objects.filter(group__in=user_groups).distinct().count()


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "username", "first_name", "last_name")
        read_only_fields = ("username",)


class DeleteAccountSerializer(UserDeleteSerializer):
    """Refuse to leave a collection behind that nobody can manage."""

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        user = self.context["request"].user
        alone = [
            group.name
            for group in Group.objects.filter(users=user)
            if group.users.count() == 1
        ]
        if alone:
            raise serializers.ValidationError({"only_member_of": alone})
        return attrs
