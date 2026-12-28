"""What an administrator withheld while it lay in the bin: only they bring it back."""

from django.db import migrations

from papadapi.common.bin import WITH_ITS_RECORDING


def keep(apps, schema_editor):
    Annotation = apps.get_model("annotate", "Annotation")
    MediaStore = apps.get_model("archive", "MediaStore")
    in_bin = {
        "is_instance_admin_withheld": True,
        "is_delete": True,
        "delete_at__isnull": False,
    }
    # Withheld notes first: they must not come back with their recording
    Annotation.objects.filter(**in_bin).update(delete_at=None)
    withheld = MediaStore.objects.filter(**in_bin)
    for uuid, delete_at in withheld.values_list("uuid", "delete_at"):
        Annotation.objects.filter(
            media_reference_id__contains=str(uuid), delete_at=delete_at
        ).update(delete_at=WITH_ITS_RECORDING)
    withheld.update(delete_at=None)


class Migration(migrations.Migration):
    dependencies = [
        ("annotate", "0024_notes_of_withheld"),
        ("archive", "0045_cover_small"),
    ]

    operations = [migrations.RunPython(keep, migrations.RunPython.noop)]
