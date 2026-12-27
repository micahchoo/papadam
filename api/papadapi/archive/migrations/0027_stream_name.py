from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("archive", "0026_bin")]

    operations = [
        migrations.AddField(
            model_name="mediastore",
            name="stream_name",
            field=models.CharField(
                blank=True,
                default="",
                editable=False,
                max_length=200,
                verbose_name="Main playlist of the converted streams",
            ),
        ),
    ]
