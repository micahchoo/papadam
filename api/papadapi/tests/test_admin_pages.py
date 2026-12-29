"""The forms on the pages for administrators."""

import pytest
from django.contrib import admin

from papadapi.common.models import Group, Question

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("model", admin.site._registry, ids=lambda m: m.__name__)
def test_the_page_for_a_new_one_opens_or_is_refused(admin_client, model):
    about = model._meta
    page = admin_client.get(f"/nimda/{about.app_label}/{about.model_name}/add/")
    assert page.status_code in (200, 403)


def test_an_administrator_makes_a_collection(admin_client):
    sent = {
        "name": "Songs",
        "description": "By the river\nand the hill",
        "is_active": "on",
        "group_extra_questions": "{}",
        "extra_group_questions": Question.objects.create(question="Who sings?").pk,
        "mark": "{}",
        "delete_wait_for": 0,
    }
    assert admin_client.post("/nimda/common/group/add/", sent).status_code == 302
    made = Group.objects.get(name="Songs")
    assert made.description.splitlines() == ["By the river", "and the hill"]
