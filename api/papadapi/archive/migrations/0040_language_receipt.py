from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("archive", "0039_places"),
    ]

    operations = [
        migrations.AddField(
            model_name="mediastore",
            name="language",
            field=models.CharField(
                blank=True,
                db_index=True,
                default="",
                max_length=80,
                verbose_name="Language",
            ),
        ),
        migrations.AddField(
            model_name="mediastore",
            name="receipt_key",
            field=models.CharField(
                blank=True, db_index=True, default="", editable=False, max_length=40
            ),
        ),
    ]
