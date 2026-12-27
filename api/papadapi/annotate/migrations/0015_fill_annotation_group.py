"""Give every annotation the collection of the media it belongs to.

The create endpoint did not store it, and a copied annotation kept the
collection of its source.
"""

import re

from django.db import migrations

UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)


def fill_group(apps, schema_editor):
    Annotation = apps.get_model("annotate", "Annotation")
    MediaStore = apps.get_model("archive", "MediaStore")
    group_of = {
        str(uuid): group_id
        for uuid, group_id in MediaStore.objects.values_list("uuid", "group_id")
    }
    for annotation in Annotation.objects.only("media_reference_id", "group_id"):
        match = UUID.search(annotation.media_reference_id)
        group_id = group_of.get(match.group().lower()) if match else None
        if group_id is not None and annotation.group_id != group_id:
            Annotation.objects.filter(pk=annotation.pk).update(group_id=group_id)


class Migration(migrations.Migration):
    dependencies = [
        ("annotate", "0014_alter_media_reference_id_to_charfield"),
        ("archive", "0023_mediastore_transcript_vtt_url"),
    ]

    # The old values were wrong or empty, so there is nothing to restore.
    operations = [migrations.RunPython(fill_group, migrations.RunPython.noop)]
