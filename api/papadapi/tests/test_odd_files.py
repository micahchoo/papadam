"""What people pick by mistake, or from an old computer, arrives too."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from papadapi.archive.models import MediaStore
from papadapi.conftest import GroupFactory, UserFactory

pytestmark = pytest.mark.django_db

WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@pytest.mark.parametrize(
    ("name", "kind"),
    [("minutes.docx", WORD), (f"{'long ' * 80}.mp3", "audio/mpeg")],
    ids=["a type of 71 letters", "a name of 400 letters"],
)
def test_a_file_with_a_long_type_or_name_becomes_a_recording(name, kind):
    group, me = GroupFactory(), UserFactory()
    group.users.add(me)
    client = APIClient(raise_request_exception=False)
    client.force_authenticate(me)
    file = SimpleUploadedFile(name, b"content", content_type=kind)
    sent = {"name": "Minutes", "group": group.pk, "upload": file}
    answer = client.post("/api/v1/archive/", sent, format="multipart")
    assert answer.status_code == 200, answer.content[:300]
    media = MediaStore.objects.get(uuid=answer.data["uuid"])
    # Postgres refuses a text that is longer than its field; SQLite does not
    assert len(media.file_extension) <= 50
    with media.upload.open() as stored:
        assert stored.read() == b"content"
