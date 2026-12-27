"""Store the transcript's file name. A link expires, so it cannot be stored."""

from django.db import migrations, models


def url_to_name(apps, schema_editor):
    MediaStore = apps.get_model("archive", "MediaStore")
    for media in MediaStore.objects.exclude(transcript_name="").only("transcript_name"):
        _, found, rest = media.transcript_name.partition("transcripts/")
        name = f"transcripts/{rest}" if found else ""
        MediaStore.objects.filter(pk=media.pk).update(transcript_name=name)


class Migration(migrations.Migration):
    dependencies = [("archive", "0023_mediastore_transcript_vtt_url")]

    operations = [
        migrations.RenameField("mediastore", "transcript_vtt_url", "transcript_name"),
        migrations.AlterField(
            "mediastore",
            "transcript_name",
            models.CharField(
                blank=True,
                default="",
                max_length=500,
                verbose_name="Transcript file name in storage",
            ),
        ),
        migrations.RunPython(url_to_name, migrations.RunPython.noop),
    ]
