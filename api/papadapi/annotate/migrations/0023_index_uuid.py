from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("annotate", "0022_voices"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="annotation",
            index=models.Index(fields=["uuid"], name="note_uuid"),
        ),
        migrations.AddIndex(
            model_name="annotation",
            index=models.Index(fields=["media_reference_id"], name="note_on_recording"),
        ),
        migrations.AddIndex(
            model_name="annotation",
            index=models.Index(fields=["media_ref_uuid"], name="note_points_at"),
        ),
    ]
