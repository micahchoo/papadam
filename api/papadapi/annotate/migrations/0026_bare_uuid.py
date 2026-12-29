"""An old note holds the bare uuid of its recording, as a new one does.

Before, a note with an uppercase uuid stayed in sight when its recording was closed,
binned or withheld. Now that it can be found, it follows.
"""

import re
from collections import defaultdict

from django.db import migrations

from papadapi.common.bin import WITH_ITS_RECORDING

# A copy: a migration must not change when the code of today does
UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"


def shorten(apps, schema_editor):
    Annotation = apps.get_model("annotate", "Annotation")
    connection = schema_editor.connection
    if connection.vendor == "postgresql":
        # One statement: five times faster than to send every row back
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE annotate_annotation SET media_reference_id ="
                " lower(substring(media_reference_id from %s))"
                " WHERE media_reference_id ~* %s AND media_reference_id !~ %s",
                [f"(?i){UUID}", UUID, f"^{UUID}$"],
            )
        return
    changed = []
    for note in Annotation.objects.only("media_reference_id").iterator():
        found = re.search(UUID, note.media_reference_id, re.IGNORECASE)
        if found and found.group().lower() != note.media_reference_id:
            note.media_reference_id = found.group().lower()
            changed.append(note)
    Annotation.objects.bulk_update(changed, ["media_reference_id"], batch_size=500)


def follow(apps, schema_editor):
    """For all notes: one rule, and a note that already follows does not change.

    It only hides. A deleted note stays deleted, with its own time or none. But on a
    closed recording it becomes private too: somebody can take back only the note.
    """
    Annotation = apps.get_model("annotate", "Annotation")
    MediaStore = apps.get_model("archive", "MediaStore")

    def hide(uuids, still, **marks):
        texts = [str(uuid) for uuid in uuids]
        for start in range(0, len(texts), 500):
            Annotation.objects.filter(
                media_reference_id__in=texts[start : start + 500], **still
            ).update(**marks)

    closed = MediaStore.objects.filter(is_public=False)
    hide(closed.values_list("uuid", flat=True), {"is_public": True}, is_public=False)
    gone = defaultdict(list)
    for uuid, delete_at in MediaStore.objects.filter(is_delete=True).values_list(
        "uuid", "delete_at"
    ):
        gone[delete_at or WITH_ITS_RECORDING].append(uuid)
    for delete_at, uuids in gone.items():
        hide(uuids, {"is_delete": False}, is_delete=True, delete_at=delete_at)


class Migration(migrations.Migration):
    dependencies = [
        ("annotate", "0025_withheld_in_the_bin"),
        ("archive", "0045_cover_small"),
    ]

    operations = [
        migrations.RunPython(shorten, migrations.RunPython.noop),
        migrations.RunPython(follow, migrations.RunPython.noop),
    ]
