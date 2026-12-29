"""A person with more of everything must not cost more trips to the database."""

import pytest

from papadapi.annotate.models import NoteChange
from papadapi.archive.models import TakeBack
from papadapi.common.models import Activity, JoinRequest, Membership, TagPicture
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    TagFactory,
    UserFactory,
)
from papadapi.tests.test_lean_recordings import client_for, trips

pytestmark = pytest.mark.django_db


def one_more_of_everything(me, group):
    other, tag = UserFactory(), TagFactory()
    Membership.objects.create(group=GroupFactory(), user=me, role="keeper")
    media = MediaStoreFactory(group=group, created_by=me)
    media.tags.add(tag)
    TagPicture.objects.create(group=group, tag=tag, picture="🥁")
    on = {"group": group, "media_reference_id": str(media.uuid)}
    mine = AnnotationFactory(created_by=me, **on)
    AnnotationFactory(created_by=other, reply_to=mine, is_question=True, **on)
    NoteChange.objects.create(note=mine, proposed_by=other, text="better")
    JoinRequest.objects.create(group=group, user=other)
    TakeBack.objects.create(group=group, recording=media, recording_name=media.name)
    Activity.objects.create(group=group, who=other, did="added", kind="note", name="x")


@pytest.mark.parametrize(
    "address",
    [
        "/auth/users/me/",
        "/api/v1/news/",
        "/api/v1/note-changes/",
        "/api/v1/join-requests/",
        "/api/v1/take-back/",
        "/api/v1/group/{}/",
        "/api/v1/group/{}/activity/",
        "/api/v1/group/{}/table/",
    ],
)
def test_more_of_everything_takes_no_more_trips(address):
    me, group = UserFactory(), GroupFactory()
    Membership.objects.create(group=group, user=me, role="keeper")
    client = client_for(me)
    one_more_of_everything(me, group)
    few, short = trips(client, address.format(group.pk))
    for _ in range(4):
        one_more_of_everything(me, group)
    many, long = trips(client, address.format(group.pk))
    assert len(long.content) > len(short.content)  # it did show more
    assert many == few
