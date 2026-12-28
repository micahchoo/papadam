from __future__ import annotations

from typing import TYPE_CHECKING

from django.db.models import Q
from rest_framework.permissions import SAFE_METHODS, BasePermission

if TYPE_CHECKING:
    from django.contrib.auth.models import AnonymousUser
    from django.db.models import QuerySet
    from rest_framework.request import Request
    from rest_framework.views import APIView

    from papadapi.users.models import User

from papadapi.common.body import fields_of
from papadapi.common.models import Group, Membership


def visible_groups(user: User | AnonymousUser) -> QuerySet[Group]:
    """Every collection *user* may read: active public ones and their own.

    Lists and searches must start from this queryset. Filtering by a
    collection id that came from the request, without it, leaks private data.
    """
    public = Q(is_public=True, is_active=True)
    if user.is_anonymous:
        return Group.objects.filter(public)
    own = Group.objects.filter(users=user).values("pk")
    return Group.objects.filter(public | Q(pk__in=own))


def visible_items(user: User | AnonymousUser) -> Q:
    """Filter for the recordings, or the notes, that *user* may read.

    Members see all of their collection. Others see what is public in a
    public collection. A note is as public as its recording.
    """
    public = Q(group__is_public=True, group__is_active=True, is_public=True)
    if user.is_anonymous:
        return public
    own = Group.objects.filter(users=user).values("pk")
    return public | Q(group__in=own)


def role_in(user: User | AnonymousUser, group: Group) -> str | None:
    """Return the role of *user* in *group*, or None for an outsider."""
    if user.pk is None:
        return None
    return (
        Membership.objects.filter(group=group, user_id=user.pk)
        .values_list("role", flat=True)
        .first()
    )


def user_can_access_group(
    user: User | AnonymousUser, group: Group, is_safe_method: bool
) -> bool:
    """Return True if *user* may read *group*, or add something to it.

    To change what exists, see ``user_can_change``.
    """
    if is_safe_method and group.is_public and group.is_active:
        return True
    role = role_in(user, group)
    return role is not None and (is_safe_method or role != Membership.Role.LISTENER)


def user_can_read(
    user: User | AnonymousUser, group: Group, item_is_public: bool
) -> bool:
    """The rule of ``visible_items`` for one recording or note."""
    if item_is_public and group.is_public and group.is_active:
        return True
    return role_in(user, group) is not None


def user_can_change(
    user: User | AnonymousUser, group: Group, author_id: object
) -> bool:
    """The rule of ``role_can_change`` for one item."""
    return role_can_change(role_in(user, group), user, author_id)


def role_can_change(
    role: str | None, user: User | AnonymousUser, author_id: object
) -> bool:
    """Contributors change what they made. Keepers change everything.

    For a list: ask ``role_in`` once, then this for each item.
    """
    if role == Membership.Role.CONTRIBUTOR:
        return author_id == user.pk
    return role == Membership.Role.KEEPER


def other_keepers(group: Group, user: User) -> QuerySet[Membership]:
    """Who could still manage *group* without *user*."""
    keepers = group.memberships.filter(role=Membership.Role.KEEPER)
    return keepers.exclude(user=user)


def user_can_manage(user: User | AnonymousUser, group: Group) -> bool:
    """Keepers manage a collection; an administrator, only if it has no keeper."""
    if role_in(user, group) == Membership.Role.KEEPER:
        return True
    keepers = group.memberships.filter(role=Membership.Role.KEEPER)
    return bool(user.is_superuser) and not keepers.exists()


def managed_groups(user: User) -> QuerySet[Group]:
    """The rule of ``user_can_manage`` for a list."""
    keeper = Membership.Role.KEEPER
    own = Membership.objects.filter(user=user, role=keeper).values("group")
    rule = Q(pk__in=own)
    if user.is_superuser:
        kept = Membership.objects.filter(role=keeper).values("group")
        rule |= ~Q(pk__in=kept)
    return Group.objects.filter(rule)


class ReadOnly(BasePermission):
    def has_permission(self, request: Request, view: APIView) -> bool:
        return request.method in SAFE_METHODS


class IsGroupOwnerMemberOrReadOnly(BasePermission):
    """Read with the rule for reading; manage as a keeper; anyone may leave."""

    message = "Only a keeper of the collection can do this"

    def has_permission(self, request: Request, view: APIView) -> bool:
        # Always allow GET, HEAD or OPTIONS requests.
        # User must be a part of the group.

        kw = getattr(view, "kwargs", {})
        group_id = kw.get("id") or kw.get("pk")
        user = request.user
        if group_id and user:
            try:
                group = Group.objects.get(id=group_id)
            except (Group.DoesNotExist, ValueError):
                # Let safe methods through — the view's get_object() will 404
                if request.method in SAFE_METHODS:
                    return True
                self.message = "Group not found"
                return False
            if request.method in SAFE_METHODS:
                return user_can_access_group(user, group, is_safe_method=True)
            leaving = (
                getattr(view, "action", None) == "remove_user"
                and str(fields_of(request).get("user")) == str(user.pk)
                and role_in(user, group) is not None
            )
            return leaving or user_can_manage(user, group)
        else:
            self.message = "User or Group detail missing"
            return False
