import uuid

from django.db import models
from django.utils.translation import gettext as _


class IERequest(models.Model):
    request_type_choices = (("import", "Import"), ("export", "Export"))
    requested_by = models.ForeignKey(
        "users.User", verbose_name=_("Requested user"), on_delete=models.CASCADE
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(auto_now=True)
    request_type = models.CharField(
        _("Request type"), max_length=50, choices=request_type_choices
    )
    is_authorized = models.BooleanField(_("Authorized"), default=False)
    is_complete = models.BooleanField(_("Completed"), default=False)
    ie_metadata = models.JSONField(_("Metadata"))
    request_id = models.UUIDField(_("Request ID"), default=uuid.uuid4, editable=False)
    detail = models.TextField(_("Request details"), blank=True, null=True)
    requested_file = models.FileField(
        _("IE File"), max_length=100, upload_to="export/", blank=True, null=True
    )


class Erased(models.Model):
    """What was erased for ever here: another archive must not bring it back."""

    collection = models.UUIDField()
    item = models.UUIDField()

    class Meta:
        unique_together = (("collection", "item"),)

    def __str__(self) -> str:
        return str(self.item)


class SyncDoor(models.Model):
    """Lets one other archive exchange new items with a collection. See sync.py."""

    group = models.OneToOneField(
        "common.Group", on_delete=models.CASCADE, related_name="sync_door"
    )
    # Only the hash: whoever reads the database cannot use the door
    secret_hash = models.CharField(max_length=64, unique=True)
    # The door is as good as the rights of this keeper
    created_by = models.ForeignKey("users.User", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(blank=True, null=True)

    def __str__(self) -> str:
        return f"Door of {self.group}"


class SyncPartner(models.Model):
    """The other archive that this one calls. See sync.py."""

    group = models.OneToOneField(
        "common.Group", on_delete=models.CASCADE, related_name="sync_partner"
    )
    address = models.CharField(max_length=300)
    secret = models.CharField(max_length=100)
    created_by = models.ForeignKey("users.User", on_delete=models.CASCADE)
    tried_at = models.DateTimeField(blank=True, null=True)
    worked_at = models.DateTimeField(blank=True, null=True)
    # A code for the page; empty when the last time was good
    problem = models.CharField(max_length=30, blank=True, default="")
    received = models.PositiveIntegerField(default=0)
    sent = models.PositiveIntegerField(default=0)
    # Recordings that one of the two did not take, for example a very large one
    skipped = models.PositiveIntegerField(default=0)

    def __str__(self) -> str:
        return f"{self.group} with {self.address}"
