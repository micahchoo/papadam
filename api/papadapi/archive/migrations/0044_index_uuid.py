from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("archive", "0043_chats"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="mediastore",
            index=models.Index(fields=["uuid"], name="recording_uuid"),
        ),
    ]
