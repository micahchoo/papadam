"""Copy a recording; close, erase and recover a collection."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi.annotate.models import Annotation
from papadapi.archive.models import MediaStore
from papadapi.common.models import Group
from papadapi.common.tasks import erase_closed_collections
from papadapi.conftest import (
    AnnotationFactory,
    GroupFactory,
    MediaStoreFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def keeper():
    return UserFactory()


@pytest.fixture
def songs(keeper):
    group = GroupFactory(name="Songs")
    group.users.add(keeper, through_defaults={"role": "keeper"})
    return group


class TestCopy:
    def copy(self, user, media, target, **extra):
        r = client_for(user).put(
            f"/api/v1/archive/copy/{media.uuid}/",
            {"from_group": media.group_id, "to_group": target.id, **extra},
        )
        assert r.status_code == 200
        return MediaStore.objects.get(uuid=r.data["uuid"])

    def test_original_and_copied_notes_can_both_be_opened(self, keeper, songs):
        media = MediaStoreFactory(group=songs)
        ref = str(media.uuid)
        note = AnnotationFactory(media_reference_id=ref, group=songs)
        AnnotationFactory(media_reference_id=ref, group=songs, reply_to=note)
        copy = self.copy(keeper, media, songs, copy_annotations="true")
        copied = Annotation.objects.filter(media_reference_id=str(copy.uuid))
        assert copied.count() == 2
        for one in (note, *copied):
            url = f"/api/v1/annotate/{one.uuid}/"
            assert client_for(keeper).get(url).status_code == 200
        parent, reply = copied.order_by("id")
        assert reply.reply_to == parent

    def test_a_contributor_owns_the_copy_they_made(self, songs):
        contributor = UserFactory()
        songs.users.add(contributor)
        media = MediaStoreFactory(group=songs, created_by=UserFactory())
        copy = self.copy(contributor, media, songs)
        assert copy.created_by == contributor
        media.refresh_from_db()
        assert media.created_by != contributor


class TestErase:
    def erase(self, user, group):
        return client_for(user).delete(f"/api/v1/group/{group.id}/")

    def test_nothing_is_lost_before_the_waiting_time(self, keeper, songs):
        MediaStoreFactory(group=songs)
        r = self.erase(keeper, songs)
        assert r.status_code == 200
        erase_closed_collections(now=timezone.now() + timedelta(days=6))
        assert Group.objects.filter(pk=songs.pk).exists()
        erase_closed_collections(now=timezone.now() + timedelta(days=8))
        assert not Group.objects.filter(pk=songs.pk).exists()
        assert not MediaStore.objects.exists()

    def test_the_collection_can_wait_longer(self, keeper, songs):
        client_for(keeper).patch(
            f"/api/v1/group/{songs.id}/", {"delete_wait_for": 30}, format="json"
        )
        self.erase(keeper, songs)
        erase_closed_collections(now=timezone.now() + timedelta(days=29))
        assert Group.objects.filter(pk=songs.pk).exists()

    def test_opening_it_again_cancels_the_erasure(self, keeper, songs):
        self.erase(keeper, songs)
        mine = client_for(keeper).get("/api/v1/group/?membership=joined")
        assert [g["name"] for g in mine.data["results"]] == ["Songs"]
        client_for(keeper).patch(
            f"/api/v1/group/{songs.id}/", {"is_active": True}, format="json"
        )
        erase_closed_collections(now=timezone.now() + timedelta(days=99))
        assert Group.objects.get(pk=songs.pk).is_active

    def test_a_collection_that_is_only_closed_is_never_erased(self, keeper, songs):
        client_for(keeper).patch(
            f"/api/v1/group/{songs.id}/", {"is_active": False}, format="json"
        )
        erase_closed_collections(now=timezone.now() + timedelta(days=9999))
        assert Group.objects.filter(pk=songs.pk).exists()

    def test_only_a_keeper_can_erase(self, songs):
        contributor = UserFactory()
        songs.users.add(contributor)
        for user in (contributor, UserFactory()):
            assert self.erase(user, songs).status_code == 403
        songs.refresh_from_db()
        assert songs.is_active

    @pytest.mark.parametrize("days", [-1, "soon", 366, None])
    def test_a_senseless_waiting_time_is_refused(self, keeper, songs, days):
        r = client_for(keeper).patch(
            f"/api/v1/group/{songs.id}/", {"delete_wait_for": days}, format="json"
        )
        assert r.status_code == 400
