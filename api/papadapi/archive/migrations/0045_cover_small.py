from django.db import migrations, models

import papadapi.archive.models


class Migration(migrations.Migration):

    dependencies = [
        ("archive", "0044_index_uuid"),
    ]

    operations = [
        migrations.AddField(
            model_name="mediastore",
            name="cover_small",
            field=models.FileField(
                blank=True,
                default="",
                editable=False,
                max_length=100,
                upload_to=papadapi.archive.models.cover_path,
            ),
        ),
    ]
