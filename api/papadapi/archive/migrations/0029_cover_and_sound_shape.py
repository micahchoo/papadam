from django.db import migrations, models

import papadapi.archive.models


class Migration(migrations.Migration):

    dependencies = [
        ("archive", "0028_consent"),
    ]

    operations = [
        migrations.AddField(
            model_name="mediastore",
            name="cover",
            field=models.FileField(
                blank=True,
                default="",
                max_length=100,
                upload_to=papadapi.archive.models.cover_path,
                verbose_name="Cover photo",
            ),
        ),
        migrations.AddField(
            model_name="mediastore",
            name="sound_shape",
            field=models.JSONField(blank=True, default=list, editable=False),
        ),
    ]
