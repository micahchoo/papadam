"""One row for each tag name. The way back removes the rule, not the clean-up.

Data and rule are in one transaction on purpose: if someone makes a doubled tag
at this moment, everything is undone and the next start tries again. In two
migrations, the second would fail at each start until a person repairs it.

Stop the worker first. The server is not up yet when this runs, but an import in
the worker could put a doubled tag on a recording after its links were moved.
"""

from collections import Counter
from itertools import batched

from django.db import migrations, models
from django.db.models import Count

MANY = 1000


def join_doubled_tags(apps, schema_editor):
    Tags = apps.get_model("common", "Tags")
    recordings = apps.get_model("archive", "MediaStore").tags.through.objects
    notes = apps.get_model("annotate", "Annotation").tags.through.objects
    pictures = apps.get_model("common", "TagPicture").objects

    kept, moved, renamed = {}, {}, {}
    stored = Tags.objects.order_by("pk").values_list("pk", "name")
    for pk, old_name in stored.iterator():
        name = old_name.strip().lower()
        oldest = kept.setdefault(name, pk)
        if oldest != pk:
            moved[pk] = oldest
        elif old_name != name:
            renamed[pk] = name

    for doubled in batched(moved, MANY):
        for places, tag in ((recordings, "tags"), (notes, "tags"), (pictures, "tag")):
            old = places.filter(**{f"{tag}__in": doubled})
            for rows in batched(old.order_by("pk").iterator(), MANY):
                for row in rows:
                    row.pk = None
                    setattr(row, f"{tag}_id", moved[getattr(row, f"{tag}_id")])
                # What the kept tag has already stays: also its picture
                places.bulk_create(rows, ignore_conflicts=True)
            old.delete()
        Tags.objects.filter(pk__in=doubled).delete()

    joined = set(moved.values())
    for changed in batched(joined | renamed.keys(), MANY):
        uses = Counter()
        for links in (recordings, notes):
            found = links.filter(tags__in=changed).values_list("tags")
            uses.update(dict(found.annotate(Count("pk"))))
        tags = list(Tags.objects.filter(pk__in=changed))
        for tag in tags:
            tag.name = renamed.get(tag.pk, tag.name)
            if tag.pk in joined:
                # A tag that nothing has keeps 1, as in count_tags
                tag.count = max(uses[tag.pk], 1)
        Tags.objects.bulk_update(tags, ["name", "count"])

    # Postgres refuses to change a table while checks of its links still wait
    schema_editor.connection.check_constraints()


class Migration(migrations.Migration):

    dependencies = [
        ("common", "0029_numbers"),
        ("archive", "0045_cover_small"),
        ("annotate", "0023_index_uuid"),
    ]

    operations = [
        migrations.RunPython(join_doubled_tags, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="tags",
            constraint=models.UniqueConstraint(fields=["name"], name="one_tag_name"),
        ),
    ]
