"""People who speak a language correct the sentences of the screens."""

import pytest
from rest_framework.test import APIClient

from papadapi.conftest import UserFactory

pytestmark = pytest.mark.django_db
KANNADA = "/api/v1/own-words/kn/"


@pytest.fixture
def speaker():
    client = APIClient()
    client.force_authenticate(UserFactory())
    return client


def put(client, address=KANNADA, **more):
    sent = {"key": "hear", "english": "Hear {name}", "text": "{name} ಕೇಳಿ", **more}
    return client.put(address, sent, "json")


def test_the_last_correction_of_a_sentence_counts(speaker):
    assert put(speaker).status_code == 200
    put(speaker, text="ಕೇಳು {name}")
    rows = speaker.get(KANNADA).data
    assert [(r["key"], r["text"]) for r in rows] == [("hear", "ಕೇಳು {name}")]
    assert speaker.get("/api/v1/own-words/ta/").data == []


def test_a_new_language_can_begin(speaker):
    assert put(speaker, "/api/v1/own-words/tulu/", text="{name}").status_code == 200
    assert speaker.get("/api/v1/own-words/").data == [
        {"language": "tulu", "count": 1}
    ]


@pytest.mark.parametrize(
    "bad",
    [
        {"text": "ಕೇಳಿ"},
        {"text": "{nam} ಕೇಳಿ"},
        {"text": "{name} {name}{x}"},
        {"text": " "},
        {"key": "../x"},
        {"text": "{name}" + "x" * 3000},
    ],
)
def test_a_sentence_that_would_break_the_screen_is_refused(speaker, bad):
    assert put(speaker, **bad).status_code == 400
    assert speaker.get(KANNADA).data == []


def test_a_visitor_reads_and_writes_nothing():
    assert put(APIClient()).status_code == 401
    assert APIClient().get(KANNADA).status_code == 401
