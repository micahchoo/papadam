"""A second step at login, for people who can delete or open things."""

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from django.test import Client
from django.utils import timezone
from rest_framework.test import APIClient

from papadapi.users import second_step
from papadapi.users.models import SecondStep, User

pytestmark = pytest.mark.django_db
PASSWORD = "a-long-test-word-7"
MINE = "/api/v1/me/second-step/"


class Clock:
    def __init__(self, monkeypatch):
        self.now = timezone.now()
        monkeypatch.setattr(timezone, "now", lambda: self.now)

    def __call__(self, **time):
        self.now += timedelta(**time)

    def code(self, secret):
        return second_step.code_at(secret, self.now)


@pytest.fixture
def clock(monkeypatch):
    return Clock(monkeypatch)


@pytest.fixture
def person():
    return User.objects.create_user("asha", password=PASSWORD)


@pytest.fixture
def client(person):
    client = APIClient()
    client.force_authenticate(person)
    return client


@pytest.fixture
def secured(client, clock):
    secret = client.post(MINE, {"password": PASSWORD}).data["secret"]
    spare = client.put(MINE, {"code": clock.code(secret)}).data["spare"]
    clock(seconds=60)
    return secret, spare


def log_in(**more):
    sent = {"username": "asha", "password": PASSWORD, **more}
    return APIClient().post("/auth/jwt/create/", sent)


def test_the_code_is_the_one_that_every_authenticator_app_shows():
    # RFC 6238, appendix B, cut to the usual six digits
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    for at, code in ((59, "287082"), (1111111109, "081804"), (20000000000, "353130")):
        moment = datetime.fromtimestamp(at, tz=UTC)
        assert second_step.code_at(secret, moment) == code


def test_it_is_on_only_after_the_first_right_code(client, clock):
    made = client.post(MINE, {"password": PASSWORD}).data
    address = urlparse(made["address"])
    assert parse_qs(address.query)["secret"] == [made["secret"]]
    assert log_in().status_code == 200, "a person who stops half-way is not locked out"
    wrong = client.put(MINE, {"code": "000000"})
    assert wrong.status_code == 400
    assert client.get(MINE).data == {"on": False}
    assert client.put(MINE, {"code": clock.code(made["secret"])}).status_code == 200
    assert client.get(MINE).data == {"on": True}


def test_the_password_alone_opens_nothing(secured, clock):
    answer = log_in()
    assert answer.status_code == 401
    assert answer.data["needs"] == "code"
    assert "access" not in answer.data
    assert log_in(code=clock.code(secured[0])).data["access"]


def test_a_wrong_password_does_not_tell_that_there_is_a_second_step(secured):
    answer = log_in(password="wrong")
    assert answer.status_code == 401
    assert "needs" not in answer.data


def test_a_code_works_once(secured, clock):
    code = clock.code(secured[0])
    assert log_in(code=code).status_code == 200
    assert log_in(code=code).status_code == 401


def test_a_spare_code_works_once_when_the_phone_is_lost(secured):
    spare = secured[1]
    assert len(set(spare)) == len(spare) >= 8
    assert log_in(code=f" {spare[0].upper()} ").status_code == 200
    assert log_in(code=spare[0]).status_code == 401
    assert log_in(code=spare[1]).status_code == 200
    assert spare[2] not in str(SecondStep.objects.values().get())


def test_guessing_stops_and_later_the_right_code_works_again(secured, clock):
    for n in range(second_step.GUESSES):
        assert log_in(code=f"{n:06}").status_code == 401
    assert log_in(code=clock.code(secured[0])).status_code == 401
    clock(minutes=16)
    assert log_in(code=clock.code(secured[0])).status_code == 200


def test_turning_off_needs_the_password_and_a_code(client, secured, clock):
    assert client.delete(MINE, {"password": PASSWORD}).status_code == 400
    code = clock.code(secured[0])
    assert client.delete(MINE, {"password": "x", "code": code}).status_code == 400
    assert log_in().status_code == 401
    clock(seconds=60)
    sent = {"password": PASSWORD, "code": clock.code(secured[0])}
    assert client.delete(MINE, sent).status_code == 204
    assert log_in().status_code == 200


def test_a_thief_at_an_open_phone_cannot_put_their_own_in_its_place(client, secured):
    assert client.post(MINE, {"password": PASSWORD}).status_code == 409
    assert client.put(MINE, {"code": "123456"}).status_code == 409


def test_a_printed_card_is_no_way_around_it(client, clock):
    card = client.post("/api/v1/me/card/", {"password": PASSWORD}).data["secret"]
    secret = client.post(MINE, {"password": PASSWORD}).data["secret"]
    client.put(MINE, {"code": clock.code(secret)})
    refused = APIClient().post("/api/v1/card-login/", {"secret": card})
    assert refused.status_code == 404
    assert client.post("/api/v1/me/card/", {"password": PASSWORD}).status_code == 403


def test_the_administration_asks_for_the_code_too(person, secured, clock):
    User.objects.filter(pk=person.pk).update(is_staff=True, is_superuser=True)
    browser = Client()
    sent = {"username": "asha", "password": PASSWORD, "next": "/nimda/"}
    refused = browser.post("/nimda/login/", sent)
    assert refused.status_code == 200
    assert b'name="code"' in refused.content
    entered = browser.post("/nimda/login/", {**sent, "code": clock.code(secured[0])})
    assert entered.status_code == 302
