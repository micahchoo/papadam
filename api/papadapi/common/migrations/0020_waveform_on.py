from django.db import migrations


def turn_on(apps, schema_editor):
    """The switch did nothing before, so "off" was nobody's choice."""
    UIConfig = apps.get_model("common", "UIConfig")
    for config in UIConfig.objects.all():
        config.player_controls = {**config.player_controls, "show_waveform": True}
        config.save(update_fields=["player_controls"])


class Migration(migrations.Migration):
    dependencies = [("common", "0019_partialupload")]

    operations = [migrations.RunPython(turn_on, migrations.RunPython.noop)]
