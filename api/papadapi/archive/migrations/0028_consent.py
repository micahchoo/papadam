from django.db import migrations, models

import papadapi.archive.models


class Migration(migrations.Migration):
    dependencies = [("archive", "0027_stream_name")]

    operations = [
        migrations.AddField(
            model_name="mediastore",
            name="consent",
            field=models.FileField(
                blank=True,
                default="",
                max_length=100,
                upload_to=papadapi.archive.models.consent_path,
                verbose_name="The speaker says yes",
            ),
        ),
        migrations.AddField(
            model_name="mediastore",
            name="consent_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
