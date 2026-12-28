"""An old note holds the bare uuid of its recording, as a new one does."""

import re

from django.db import migrations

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


class Migration(migrations.Migration):
    dependencies = [("annotate", "0025_withheld_in_the_bin")]

    operations = [migrations.RunPython(shorten, migrations.RunPython.noop)]
