import uuid

from django.db import migrations, models


def give_each_its_own(apps, schema_editor):
    """The default is asked once for all rows, and two alike would be one."""
    Group = apps.get_model("common", "Group")
    for group in Group.objects.only("pk").iterator():
        Group.objects.filter(pk=group.pk).update(origin=uuid.uuid4())


class Migration(migrations.Migration):

    dependencies = [
        ('common', '0024_group_mark'),
    ]

    operations = [
        migrations.AddField(
            model_name='group',
            name='origin',
            field=models.UUIDField(db_index=True, default=uuid.uuid4, editable=False),
        ),
        migrations.RunPython(give_each_its_own, migrations.RunPython.noop),
    ]
