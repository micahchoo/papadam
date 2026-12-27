"""Tests for the events/jobs status endpoint."""

from unittest.mock import AsyncMock, patch

import pytest


@pytest.mark.django_db
def test_job_status_requires_auth(api_client):
    resp = api_client.get("/api/v1/events/jobs/some-job-id/")
    assert resp.status_code == 401


@pytest.mark.django_db
def test_job_status_not_found_when_arq_unavailable(auth_client):
    """When ARQ isn't wired (ARQ_AVAILABLE=False), return 503."""
    with patch("papadapi.events.views.ARQ_AVAILABLE", False):
        resp = auth_client.get("/api/v1/events/jobs/fake-job-id/")
    assert resp.status_code == 503


@pytest.mark.django_db
def test_an_unreachable_queue_is_not_a_lost_job(auth_client):
    """The screen stops asking at "not found", but asks again after a 503."""
    with patch(
        "papadapi.events.views._fetch_job_status",
        side_effect=RuntimeError("no redis"),
    ):
        resp = auth_client.get("/api/v1/events/jobs/unknown-job/")
    assert resp.status_code == 503
    assert "status" not in resp.data


@pytest.mark.django_db
def test_each_question_has_its_own_connection(auth_client):
    """Every request has its own event loop; a shared connection breaks there."""
    made = []

    def connect(_url):
        made.append(AsyncMock())
        return made[-1]

    job = AsyncMock()
    job.status.return_value.value = "queued"
    with (
        patch("papadapi.events.views.aioredis.from_url", connect),
        patch("papadapi.events.views.Job", return_value=job),
    ):
        for _ in range(2):
            resp = auth_client.get("/api/v1/events/jobs/some-job/")
            assert resp.status_code == 200
    assert len(made) == 2
    assert all(redis.__aexit__.await_count == 1 for redis in made)


@pytest.mark.django_db
def test_job_status_returns_status_for_known_job(auth_client):
    """When ARQ returns a status, it is forwarded in the response."""
    with patch(
        "papadapi.events.views._fetch_job_status",
        return_value="complete",
    ):
        resp = auth_client.get("/api/v1/events/jobs/known-job-id/")
    assert resp.status_code == 200
    assert resp.data["status"] == "complete"
    assert resp.data["job_id"] == "known-job-id"
