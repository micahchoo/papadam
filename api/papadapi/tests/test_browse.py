"""Find recordings by a person who speaks, or by the picture of a tag."""

import pytest
from rest_framework.test import APIClient

from papadapi.common.models import Tags
from papadapi.conftest import GroupFactory, MediaStoreFactory, UserFactory

pytestmark = pytest.mark.django_db

ARCHIVE = "/api/v1/archive/"


@pytest.fixture
def keeper():
    return UserFactory()


@pytest.fixture
def group(keeper):
    group = GroupFactory(is_public=True)
    group.users.add(keeper, through_defaults={"role": "keeper"})
    return group


def client_for(person=None):
    client = APIClient()
    if person:
        client.force_authenticate(person)
    return client


def names(response):
    return sorted(r["name"] for r in response.data["results"])


def speakers(group, person=None):
    return client_for(person).get(f"/api/v1/group/{group.pk}/speakers/")


def test_all_recordings_of_one_speaker(group):
    for name, speaker in [("a", "Asha"), ("b", "asha"), ("c", "Ashas aunt"), ("d", "")]:
        MediaStoreFactory(group=group, name=name, speaker=speaker)
    found = client_for().get(ARCHIVE, {"speaker": "Asha"})
    assert names(found) == ["a", "b"]
    listed = speakers(group).data
    assert [(s["name"].lower(), s["count"]) for s in listed] == [
        ("asha", 2),
        ("ashas aunt", 1),
    ]


def test_a_speaker_can_be_found_with_the_other_filters(group):
    other = GroupFactory(is_public=True)
    MediaStoreFactory(group=group, name="here", speaker="Asha")
    MediaStoreFactory(group=other, name="there", speaker="Asha")
    here = {"searchFrom": "selected_collections", "searchCollections": group.pk}
    assert names(client_for().get(ARCHIVE, {"speaker": "Asha", **here})) == ["here"]
    assert names(client_for().get(ARCHIVE, {"search": "asha", **here})) == ["here"]


def test_a_hidden_recording_does_not_give_away_its_speaker(group, keeper):
    MediaStoreFactory(group=group, speaker="Secret", is_public=False)
    MediaStoreFactory(group=group, speaker="Gone", is_delete=True)
    assert speakers(group).data == []
    assert names(client_for().get(ARCHIVE, {"speaker": "Secret"})) == []
    assert [s["name"] for s in speakers(group, keeper).data] == ["Secret"]
    group.is_public = False
    group.save()
    assert speakers(group).status_code in (401, 403, 404)


def test_the_speaker_can_be_written_and_changed(group, keeper):
    media = MediaStoreFactory(group=group, created_by=keeper, name="a")
    url = f"{ARCHIVE}{media.uuid}/"
    r = client_for(keeper).patch(url, {"speaker": "  Asha  "})
    assert r.data["speaker"] == "Asha"
    # An older form that does not know the field must not empty it
    assert client_for(keeper).patch(url, {"name": "b"}).data["speaker"] == "Asha"
    assert client_for(keeper).patch(url, {"speaker": "x" * 300}).status_code == 400


def picture(group, person, tag, value):
    return client_for(person).put(
        f"/api/v1/group/{group.pk}/tag-picture/",
        {"tag": tag.pk, "picture": value},
        format="json",
    )


@pytest.fixture
def music(group):
    tag = Tags.objects.create(name="music")
    MediaStoreFactory(group=group, name="drum", is_public=True).tags.add(tag)
    MediaStoreFactory(group=group, name="talk", is_public=True)
    return tag


def pictures(group):
    return client_for().get(f"/api/v1/group/{group.pk}/").data["tag_pictures"]


def test_a_picture_leads_to_the_recordings_with_the_tag(group, keeper, music):
    assert pictures(group) == []
    assert picture(group, keeper, music, "🥁").status_code == 200
    assert pictures(group) == [{"id": music.pk, "name": "music", "picture": "🥁"}]
    assert names(client_for().get(ARCHIVE, {"tag": "music"})) == ["drum"]
    assert names(client_for().get(ARCHIVE, {"tag": "mus"})) == []
    assert picture(group, keeper, music, "").status_code == 200
    assert pictures(group) == []


def test_each_collection_has_its_own_pictures(group, keeper, music):
    other = GroupFactory(is_public=True)
    MediaStoreFactory(group=other, is_public=True).tags.add(music)
    picture(group, keeper, music, "🥁")
    assert pictures(other) == []


def test_a_picture_that_leads_nowhere_is_not_shown(group, keeper, music):
    picture(group, keeper, music, "🥁")
    group.mediastore_set.update(is_public=False)
    assert pictures(group) == []


@pytest.mark.parametrize("value", ["drum", "<b>", "🥁" * 20, None, 5])
def test_only_a_picture_is_a_picture(group, keeper, music, value):
    assert picture(group, keeper, music, value).status_code == 400


def test_only_a_keeper_chooses_pictures(group, music):
    member = UserFactory()
    group.users.add(member)
    assert picture(group, member, music, "🥁").status_code == 403
    assert picture(group, None, music, "🥁").status_code in (401, 403)


def mark(group, person, **changes):
    said = {"colour": 3, "shape": "star", "picture": "🥁", **changes}
    url = f"/api/v1/group/{group.pk}/mark/"
    return client_for(person).put(url, said, format="json")


def test_a_keeper_gives_a_collection_its_mark(group, keeper):
    assert mark(group, keeper).status_code == 200
    seen = client_for().get(f"/api/v1/group/{group.pk}/").data["mark"]
    assert seen == {"colour": 3, "shape": "star", "picture": "🥁"}
    assert mark(group, keeper, picture="").status_code == 200


@pytest.mark.parametrize(
    "wrong", [{"colour": 99}, {"shape": "<svg>"}, {"picture": "drum"}, {"colour": ""}]
)
def test_a_senseless_mark_is_refused(group, keeper, wrong):
    assert mark(group, keeper, **wrong).status_code == 400


def test_who_does_not_keep_the_collection_cannot_mark_it(group):
    assert mark(group, UserFactory()).status_code == 403
