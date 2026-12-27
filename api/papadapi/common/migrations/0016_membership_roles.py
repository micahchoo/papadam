"""Give the membership table a role. Every present member becomes a keeper."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

ROLES = [
    ("listener", "Listener"),
    ("contributor", "Contributor"),
    ("keeper", "Keeper"),
]


class Migration(migrations.Migration):
    dependencies = [
        ("common", "0015_keep_work_of_deleted_people"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # The table exists already, so only Django's own picture changes
        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.CreateModel(
                    name="Membership",
                    fields=[
                        ("id", models.AutoField(primary_key=True, serialize=False)),
                        (
                            "group",
                            models.ForeignKey(
                                on_delete=django.db.models.deletion.CASCADE,
                                related_name="memberships",
                                to="common.group",
                            ),
                        ),
                        (
                            "user",
                            models.ForeignKey(
                                on_delete=django.db.models.deletion.CASCADE,
                                related_name="memberships",
                                to=settings.AUTH_USER_MODEL,
                            ),
                        ),
                    ],
                    options={
                        "db_table": "common_group_users",
                        "unique_together": {("group", "user")},
                    },
                ),
                migrations.AlterField(
                    model_name="group",
                    name="users",
                    field=models.ManyToManyField(
                        through="common.Membership",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Users",
                    ),
                ),
            ],
        ),
        # Members could do everything until now. Nobody loses a right.
        migrations.AddField(
            model_name="membership",
            name="role",
            field=models.CharField(max_length=12, choices=ROLES, default="keeper"),
        ),
        migrations.AlterField(
            model_name="membership",
            name="role",
            field=models.CharField(
                max_length=12, choices=ROLES, default="contributor"
            ),
        ),
    ]
