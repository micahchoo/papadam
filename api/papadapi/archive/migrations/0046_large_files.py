from django.db import migrations, models


class Migration(migrations.Migration):
    """A file may have 5 GB, but the old field ended at 2.1 GB."""

    dependencies = [("archive", "0045_cover_small")]

    operations = [
        migrations.AlterField(
            model_name="mediastore",
            name="orig_size",
            field=models.PositiveBigIntegerField(default=0, verbose_name="File Size"),
        ),
    ]
