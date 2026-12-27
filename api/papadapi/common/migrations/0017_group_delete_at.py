from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("common", "0016_membership_roles")]

    operations = [
        migrations.AddField(
            model_name="group",
            name="delete_at",
            field=models.DateTimeField(
                blank=True, null=True, verbose_name="Erase after"
            ),
        ),
    ]
