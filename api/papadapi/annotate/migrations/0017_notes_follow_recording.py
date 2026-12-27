"""Hide the notes of recordings that were already marked private."""

from django.db import migrations


def follow(apps, schema_editor):
    Annotation = apps.get_model("annotate", "Annotation")
    MediaStore = apps.get_model("archive", "MediaStore")
    for uuid in MediaStore.objects.filter(is_public=False).values_list(
        "uuid", flat=True
    ):
        Annotation.objects.filter(media_reference_id__contains=str(uuid)).update(
            is_public=False
        )


class Migration(migrations.Migration):
    dependencies = [
        ("annotate", "0016_keep_work_of_deleted_people"),
        ("archive", "0025_keep_work_of_deleted_people"),
    ]

    operations = [migrations.RunPython(follow, migrations.RunPython.noop)]
