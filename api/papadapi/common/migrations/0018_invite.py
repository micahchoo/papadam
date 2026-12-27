import django.db.models.deletion
from django.db import migrations, models

import papadapi.common.models


class Migration(migrations.Migration):
    dependencies = [("common", "0017_group_delete_at")]

    operations = [
        migrations.CreateModel(
            name="Invite",
            fields=[
                (
                    "group",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        primary_key=True,
                        related_name="invite",
                        serialize=False,
                        to="common.group",
                    ),
                ),
                (
                    "token",
                    models.CharField(
                        default=papadapi.common.models.new_token,
                        max_length=40,
                        unique=True,
                    ),
                ),
                (
                    "role",
                    models.CharField(
                        choices=[
                            ("listener", "Listener"),
                            ("contributor", "Contributor"),
                        ],
                        max_length=12,
                    ),
                ),
                ("expires_at", models.DateTimeField(verbose_name="Works until")),
            ],
        ),
    ]
