"""Hide the notes of recordings that an administrator already took away."""

from django.db import migrations

from papadapi.common.bin import WITH_ITS_RECORDING


def hide(apps, schema_editor):
    Annotation = apps.get_model("annotate", "Annotation")
    MediaStore = apps.get_model("archive", "MediaStore")
    # Nothing is erased: "Unblock selected media" brings these notes back
    for uuid in MediaStore.objects.filter(
        is_delete=True, delete_at=None
    ).values_list("uuid", flat=True):
        Annotation.objects.filter(
            media_reference_id__contains=str(uuid), is_delete=False
        ).update(is_delete=True, delete_at=WITH_ITS_RECORDING)


class Migration(migrations.Migration):
    dependencies = [
        ("annotate", "0023_index_uuid"),
        ("archive", "0045_cover_small"),
    ]

    operations = [migrations.RunPython(hide, migrations.RunPython.noop)]
