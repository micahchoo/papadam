from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("annotate", "0017_notes_follow_recording")]

    operations = [
        migrations.AddField(
            model_name="annotation",
            name="delete_at",
            field=models.DateTimeField(
                blank=True, editable=False, null=True, verbose_name="Erase after"
            ),
        ),
    ]
