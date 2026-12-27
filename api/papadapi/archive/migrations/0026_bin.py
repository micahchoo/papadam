from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("archive", "0025_keep_work_of_deleted_people")]

    operations = [
        migrations.AddField(
            model_name="mediastore",
            name="delete_at",
            field=models.DateTimeField(
                blank=True, editable=False, null=True, verbose_name="Erase after"
            ),
        ),
    ]
