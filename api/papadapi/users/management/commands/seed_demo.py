"""
seed_demo — idempotent demo content seed.

Populates the app with real, public-domain audio (LibriVox poetry readings)
spread across several *collections* (Groups), plus annotations of every type,
a curated Exhibit, and one already-joined collection — so the collection,
media-playback, annotation, and exhibit features all have something to show.

Prerequisites:
  • `seed_dev` has run (admin/demo users exist).
  • Data services up (postgres/redis/minio) — see deploy/dev.yml.
  • The HLS conversion worker is running, else media stays "Audio identified"
    and never becomes streamable:
        DJANGO_SETTINGS_MODULE=papadapi.config.local DJANGO_CONFIGURATION=Local \\
        REDIS_URL=redis://localhost:6379/0 python -m arq papadapi.worker.WorkerSettings
  • Normalised source audio in --media-dir (default /tmp/papadam-seed/norm) and
    annotation assets (image/video/audio-note) in --asset-dir
    (default /tmp/papadam-seed/assets).

Re-runnable: media/annotations/exhibit are keyed on stable fields and skipped
if already present.

Content is public domain (LibriVox, https://librivox.org) — safe to redistribute.
"""

from __future__ import annotations

import os

import structlog
from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management.base import BaseCommand, CommandParser

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common.models import Group, Tags, UIConfig
from papadapi.exhibit.models import Exhibit, ExhibitBlock
from papadapi.queue import enqueue_after

logger = structlog.get_logger(__name__)

User = get_user_model()

DEFAULT_MEDIA_DIR = "/tmp/papadam-seed/norm"  # noqa: S108
DEFAULT_ASSET_DIR = "/tmp/papadam-seed/assets"  # noqa: S108

# Collections whose members include admin + demo — demonstrates the
# "already a member" state (member-only actions like creating exhibits;
# reachable via the archive `my_collections` filter). NOTE: the GroupViewSet
# list endpoint EXCLUDES joined collections, so a joined collection drops off
# the UI's Collections page — that page shows collections you can still join.
_JOINED_COLLECTIONS: tuple[str, ...] = ("Demo Community",)

# Collection name -> UIConfig branding (demonstrates per-collection re-skinning).
_COLLECTIONS: dict[str, dict[str, str]] = {
    "Demo Community": {
        "brand_name": "Demo Community",
        "primary_color": "#1e3a5f",
        "accent_color": "#d97706",
        "language": "en",
    },
    "English Verse": {
        "brand_name": "English Verse",
        "primary_color": "#4c1d95",
        "accent_color": "#f59e0b",
        "language": "en",
    },
    "World Voices": {
        "brand_name": "World Voices",
        "primary_color": "#065f46",
        "accent_color": "#ea580c",
        "language": "en",
    },
}

# Each row: filename, title, author, collection, tags, description.
_MEDIA: list[tuple[str, str, str, str, list[str], str]] = [
    (
        "dead_boche_graves_sm_64kb.mp3",
        "A Dead Boche",
        "Robert Graves",
        "Demo Community",
        ["poetry", "archive"],
        "Robert Graves' unflinching WWI poem. Public-domain LibriVox reading.",
    ),
    (
        "i_died_for_beauty_dickinson_ac_64kb.mp3",
        "I Died for Beauty",
        "Emily Dickinson",
        "Demo Community",
        ["poetry"],
        "Emily Dickinson. Public-domain LibriVox reading.",
    ),
    (
        "because_I_could_not_stop_for_death_dickinson_64kb.mp3",
        "Because I Could Not Stop for Death",
        "Emily Dickinson",
        "English Verse",
        ["poetry"],
        "Emily Dickinson's meditation on mortality. Public-domain LibriVox reading.",
    ),
    (
        "heat_doolittle_ac_64kb.mp3",
        "Heat",
        "H. D. (Hilda Doolittle)",
        "English Verse",
        ["poetry"],
        "Imagist poem by H. D. Public-domain LibriVox reading.",
    ),
    (
        "thou_art_not_lovelier_than_lilacs_no_millay_ac_64kb.mp3",
        "Thou Art Not Lovelier Than Lilacs",
        "Edna St. Vincent Millay",
        "English Verse",
        ["poetry"],
        "Sonnet by Edna St. Vincent Millay. Public-domain LibriVox reading.",
    ),
    (
        "jenny_hunt_py_64kb.mp3",
        "Jenny Kissed Me",
        "Leigh Hunt",
        "English Verse",
        ["poetry"],
        "Leigh Hunt's rondeau. Public-domain LibriVox reading.",
    ),
    (
        "ode314_rumi_64kb.mp3",
        "Ode 314",
        "Rumi",
        "World Voices",
        ["poetry", "oral-history"],
        "Rumi, in English translation. Public-domain LibriVox reading.",
    ),
    (
        "msw020_10_haodechorar_guimaraens_lrl_64kb.mp3",
        "Há de Chorar (Portuguese)",
        "Alphonsus de Guimaraens",
        "World Voices",
        ["poetry"],
        "Portuguese-language poem. Public-domain LibriVox reading.",
    ),
    (
        "msw020_09_catedral_guimaraens_lrl_64kb.mp3",
        "Catedral (Portuguese)",
        "Alphonsus de Guimaraens",
        "World Voices",
        ["poetry"],
        "Portuguese-language poem. Public-domain LibriVox reading.",
    ),
    (
        "msw020_04_invecchiezza_buonarroti_ss_64kb.mp3",
        "In Vecchiezza (Italian)",
        "Michelangelo Buonarroti",
        "World Voices",
        ["poetry"],
        "Italian-language poem. Public-domain LibriVox reading.",
    ),
    (
        "msw020_19_elprisionero_anonimo_epk_64kb.mp3",
        "El Prisionero (Spanish)",
        "Anónimo",
        "World Voices",
        ["poetry"],
        "Spanish-language romance. Public-domain LibriVox reading.",
    ),
    (
        "msw020_06_undenherrperk_lentz_ss_64kb.mp3",
        "An den Herrn Perk (German)",
        "Hermann Lentz",
        "World Voices",
        ["poetry"],
        "German-language poem. Public-domain LibriVox reading.",
    ),
]


# Each row: media title, start_s, end_s, author_username, text, is_reply_to_prev.
# Timestamps stay within the shortest clip (~38s). A reply row links to the
# row immediately above it (reply_to_prev=True) to demo threaded discussion.
_ANNOTATIONS: list[tuple[str, int, int, str, str, bool]] = [
    ("A Dead Boche", 3, 12, "demo",
     "Graves opens by addressing readers who romanticise war — "
     "the irony is deliberate.", False),
    ("A Dead Boche", 20, 30, "admin",
     "The turn to the corpse itself: visceral, anti-heroic, no glory here.", False),
    ("Because I Could Not Stop for Death", 2, 10, "demo",
     "Death personified as a courteous carriage driver — "
     "the poem's famous conceit.", False),
    ("Because I Could Not Stop for Death", 25, 38, "admin",
     "'We passed the Setting Sun' — time slips; the ride is really eternity.", False),
    ("Because I Could Not Stop for Death", 25, 38, "demo",
     "Note the reversal right after: the Sun passes *them*. "
     "Beautifully unsettling.", True),
    ("Heat", 1, 9, "admin",
     "H.D.'s Imagist compression — heat made almost tactile in a few lines.", False),
    ("Ode 314", 5, 20, "demo",
     "Rumi's ecstatic rhythm carries even in English translation.", False),
    ("Ode 314", 45, 60, "admin",
     "Midpoint shift toward the divine Beloved — the ode's emotional pivot.", False),
    ("Jenny Kissed Me", 0, 12, "demo",
     "Leigh Hunt's rondeau: a whole poem built on one remembered, "
     "joyful moment.", False),
]


# Non-text annotations — one of every remaining AnnotationType. Each dict:
#   media    — host media (title) the annotation is attached to
#   type     — image | audio | video | media_ref
#   target   — "t=start,end" timestamp window
#   author   — annotator username
#   text     — the note body
#   asset    — filename in --asset-dir (image/audio/video types)
#   link     — media title this media_ref points at (media_ref type)
_TYPED_ANNOTATIONS: list[dict[str, str]] = [
    {
        "media": "Because I Could Not Stop for Death", "type": "image",
        "target": "t=12,20", "author": "admin",
        "text": "Manuscript facsimile of the opening stanza.",
        "asset": "manuscript_dickinson.png",
    },
    {
        "media": "Heat", "type": "audio",
        "target": "t=10,18", "author": "demo",
        "text": "Spoken note: compare H.D.'s cadence with the reading here.",
        "asset": "audio_note.mp3",
    },
    {
        "media": "Ode 314", "type": "video",
        "target": "t=20,30", "author": "admin",
        "text": "Short video note on the ode's turn toward the Beloved.",
        "asset": "reading_clip.mp4",
    },
    {
        "media": "I Died for Beauty", "type": "media_ref",
        "target": "t=5,15", "author": "demo",
        "text": "See also this companion Dickinson poem on death.",
        "link": "Because I Could Not Stop for Death",
    },
]


# A curated Exhibit: ordered blocks referencing seeded media + annotations.
_EXHIBIT_TITLE = "Voices of Mortality"
_EXHIBIT_DESC = (
    "A short curated path through poems that face death — "
    "across languages, forms, and centuries."
)
_EXHIBIT_COLLECTION = "Demo Community"
# Each block: (block_type, ref, caption). For a "media" block ref is a media
# title; for an "annotation" block ref is a (media_title, target) key.
_EXHIBIT_BLOCKS: list[tuple[str, str | tuple[str, str], str]] = [
    ("media", "Because I Could Not Stop for Death",
     "Dickinson rides out with Death as a courteous companion."),
    ("annotation", ("Because I Could Not Stop for Death", "t=2,10"),
     "A reader's note on the poem's central conceit."),
    ("media", "A Dead Boche",
     "Graves answers Romantic war poetry with an unflinching corpse."),
    ("media", "El Prisionero (Spanish)",
     "A Spanish romance of imprisonment, longing, and loss."),
]


class Command(BaseCommand):
    help = "Seed demo collections + public-domain audio media (idempotent)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--media-dir",
            default=DEFAULT_MEDIA_DIR,
            help=f"Directory of normalised .mp3 files (default {DEFAULT_MEDIA_DIR}).",
        )
        parser.add_argument(
            "--asset-dir",
            default=DEFAULT_ASSET_DIR,
            help=f"Directory of annotation assets (default {DEFAULT_ASSET_DIR}).",
        )

    def handle(self, *args: object, **options: object) -> None:
        media_dir = str(options["media_dir"])
        asset_dir = str(options["asset_dir"])

        admin = User.objects.filter(username="admin").first()
        demo = User.objects.filter(username="demo").first()
        if admin is None:
            self.stderr.write("admin user missing — run `seed_dev` first.")
            return

        # ── Collections (Groups) + branding + membership ──────────────────────
        # Only _JOINED_COLLECTIONS get admin/demo as members (the "already a
        # member" demo). The rest stay un-joined so they show up on the UI's
        # Collections page — GroupViewSet's list EXCLUDES joined collections.
        # Public-collection media is viewable to non-members either way.
        members = [u for u in (admin, demo) if u is not None]
        groups: dict[str, Group] = {}
        for name, branding in _COLLECTIONS.items():
            group, created = Group.objects.get_or_create(
                name=name, defaults={"is_public": True, "is_active": True}
            )
            UIConfig.objects.update_or_create(group=group, defaults=branding)
            if name in _JOINED_COLLECTIONS:
                group.users.add(*members, through_defaults={"role": "keeper"})
            groups[name] = group
            joined = " (joined)" if name in _JOINED_COLLECTIONS else ""
            self.stdout.write(
                f"  {'created' if created else 'exists '} collection '{name}'{joined}"
            )

        # ── Media ─────────────────────────────────────────────────────────────
        created_count = 0
        skipped = 0
        queued = 0
        for filename, title, author, collection, tags, desc in _MEDIA:
            group = groups[collection]
            if MediaStore.objects.filter(name=title, group=group).exists():
                skipped += 1
                self.stdout.write(f"  skip media '{title}' (already in {collection})")
                continue

            path = os.path.join(media_dir, filename)
            if not os.path.isfile(path):
                self.stderr.write(f"  MISSING file, skipping: {path}")
                continue

            m = MediaStore.objects.create(
                name=title,
                description=f"{desc}\n\nRead by a LibriVox volunteer. Poet: {author}.",
                group=group,
                created_by=admin,
                is_public=True,
            )
            # Mirror MediaStoreUploadFileView.create: attach the file to the
            # instance first, then save — upload_to() hashes upload contents to
            # build the storage path, so the file must be attached before save().
            with open(path, "rb") as fh:
                m.upload = File(fh, name=filename)
                m.orig_name = filename
                m.orig_size = os.path.getsize(path)
                m.file_extension = "audio/mpeg"
                m.media_processing_status = (
                    MediaStore.ProcessingStatus.AUDIO_IDENTIFIED
                )
                m.save()

            for tag_name in tags:
                tag, _ = Tags.objects.get_or_create(name=tag_name)
                m.tags.add(tag)

            created_count += 1
            logger.info("seed_demo_media", title=title, collection=collection, id=m.id)
            self.stdout.write(f"  created media '{title}' in '{collection}'")

        # ── Enqueue HLS conversion for every un-processed audio item ──────────
        pending = list(
            MediaStore.objects.filter(
                media_processing_status=MediaStore.ProcessingStatus.AUDIO_IDENTIFIED
            ).values_list("id", flat=True)
        )
        for media_id in pending:
            enqueue_after("convert_to_hls_audio", media_id, "/tmp/upload/")  # noqa: S108
            queued += 1
        if queued:
            self.stdout.write(f"  queued {queued} HLS conversion jobs")

        # ── Annotations ───────────────────────────────────────────────────────
        users = {
            u.username: u
            for u in User.objects.filter(username__in=["admin", "demo"])
        }
        anno_created = 0
        prev: Annotation | None = None
        for title, start, end, author, text, reply_to_prev in _ANNOTATIONS:
            media = MediaStore.objects.filter(name=title).first()
            if media is None:
                self.stderr.write(f"  annotation skipped — no media '{title}'")
                prev = None
                continue
            target = f"t={start},{end}"
            existing = Annotation.objects.filter(
                media_reference_id=str(media.uuid),
                media_target=target,
                annotation_text=text,
            ).first()
            if existing is not None:
                prev = existing
                continue
            anno = Annotation.objects.create(
                media_reference_id=str(media.uuid),
                media_ref_uuid=media.uuid,
                media_target=target,
                annotation_text=text,
                annotation_type=Annotation.AnnotationType.TEXT,
                group=media.group,
                created_by=users.get(author),
                is_public=True,
                reply_to=prev if reply_to_prev else None,
            )
            anno_created += 1
            prev = anno
        self.stdout.write(f"  created {anno_created} text annotations")

        # ── Non-text annotations (image / audio / video / media_ref) ──────────
        _FIELD = {
            "image": "annotation_image",
            "audio": "annotation_audio",
            "video": "annotation_video",
        }
        typed_created = 0
        for spec in _TYPED_ANNOTATIONS:
            host = MediaStore.objects.filter(name=spec["media"]).first()
            if host is None:
                self.stderr.write(f"  typed anno skipped — no media '{spec['media']}'")
                continue
            atype = spec["type"]
            if Annotation.objects.filter(
                media_reference_id=str(host.uuid),
                media_target=spec["target"],
                annotation_type=atype,
            ).exists():
                continue
            anno = Annotation(
                media_reference_id=str(host.uuid),
                media_ref_uuid=host.uuid,
                media_target=spec["target"],
                annotation_text=spec["text"],
                annotation_type=atype,
                group=host.group,
                created_by=users.get(spec["author"]),
                is_public=True,
            )
            if atype == "media_ref":
                link = MediaStore.objects.filter(name=spec["link"]).first()
                if link is None:
                    self.stderr.write(f"  media_ref skipped — no '{spec['link']}'")
                    continue
                anno.media_ref_uuid = link.uuid
                anno.save()
            else:
                asset_path = os.path.join(asset_dir, spec["asset"])
                if not os.path.isfile(asset_path):
                    self.stderr.write(f"  MISSING asset, skipping: {asset_path}")
                    continue
                # annotation_image.upload_to hashes the file, so attach before save.
                with open(asset_path, "rb") as fh:
                    setattr(anno, _FIELD[atype], File(fh, name=spec["asset"]))
                    anno.save()
            typed_created += 1
            self.stdout.write(f"  created {atype} annotation on '{spec['media']}'")

        # ── Curated Exhibit ───────────────────────────────────────────────────
        blocks_created = 0
        exhibit_group = groups.get(_EXHIBIT_COLLECTION)
        if exhibit_group is not None:
            exhibit, ex_created = Exhibit.objects.get_or_create(
                title=_EXHIBIT_TITLE,
                group=exhibit_group,
                defaults={
                    "description": _EXHIBIT_DESC,
                    "is_public": True,
                    "created_by": admin,
                },
            )
            if ex_created:
                for order, (btype, ref, caption) in enumerate(_EXHIBIT_BLOCKS):
                    block = ExhibitBlock(
                        exhibit=exhibit,
                        block_type=btype,
                        caption=caption,
                        order=order,
                    )
                    if btype == "media" and isinstance(ref, str):
                        media = MediaStore.objects.filter(name=ref).first()
                        if media is None:
                            self.stderr.write(f"  exhibit block skipped — no '{ref}'")
                            continue
                        block.media_uuid = media.uuid
                    elif isinstance(ref, tuple):
                        mtitle, target = ref
                        media = MediaStore.objects.filter(name=mtitle).first()
                        ref_anno = (
                            Annotation.objects.filter(
                                media_reference_id=str(media.uuid),
                                media_target=target,
                            ).first()
                            if media is not None
                            else None
                        )
                        if ref_anno is None:
                            self.stderr.write(f"  exhibit block skipped: {ref}")
                            continue
                        block.annotation_uuid = ref_anno.uuid
                    block.save()
                    blocks_created += 1
                self.stdout.write(
                    f"  created exhibit '{_EXHIBIT_TITLE}' with "
                    f"{blocks_created} blocks"
                )
            else:
                self.stdout.write(f"  exhibit '{_EXHIBIT_TITLE}' already exists")

        joined = ", ".join(_JOINED_COLLECTIONS)
        self.stdout.write(
            self.style.SUCCESS(
                f"seed_demo complete: {created_count} media created, "
                f"{skipped} skipped, {queued} HLS jobs queued, "
                f"{anno_created} text + {typed_created} typed annotations, "
                f"{blocks_created} exhibit blocks, across {len(groups)} "
                f"collections (joined: {joined})."
            )
        )
