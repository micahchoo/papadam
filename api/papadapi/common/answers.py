"""Answers of recordings to the questions of their collection.

A recording keeps the text of each question beside the answer, so an answer
stays readable after its question is gone.
"""

from __future__ import annotations

import json
import math
from typing import TYPE_CHECKING, Any

from rest_framework.exceptions import ValidationError

if TYPE_CHECKING:
    from papadapi.common.models import Group, Question

Answers = list[dict[str, Any]]


def answer_to(question: Question, response: str) -> dict[str, Any]:
    return {
        "question_id": question.id,
        "question": question.question,
        "question_type": question.question_type,
        "question_mandatory": question.question_mandatory,
        "response": response,
    }


def read_answers(group: Group, raw: object, old: Answers | None = None) -> Answers:
    """Check the answers a person sent; add the *old* ones they did not send.

    A required question counts only when the form sent it. A recording that
    waited in the offline queue can be older than the question, and refusing it
    would lose the recording.
    """
    sent = _parse(raw)
    questions = {q.id: q for q in group.extra_group_questions.all()}
    checked: Answers = []
    for question_id, response in sent.items():
        question = questions.get(question_id)
        if question is None:
            raise _refuse("This collection does not ask that question.")
        if question.question_mandatory and not response:
            raise _refuse(f"Answer this question: {question.question}")
        if question.question_type == "number" and response and not _is_number(response):
            raise _refuse(f"Give a number: {question.question}")
        checked.append(answer_to(question, response))
    kept = [a for a in old or [] if int(a["question_id"]) not in sent]
    return kept + checked


def _parse(raw: object) -> dict[int, str]:
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
        if not data:
            return {}
        return {
            int(answer["question_id"]): str(answer["response"]).strip()
            for answer in data["answers"]
        }
    except (KeyError, TypeError, ValueError):
        raise _refuse("The answers are not in the expected form.") from None


def _is_number(text: str) -> bool:
    try:
        return math.isfinite(float(text))
    except ValueError:
        return False


def _refuse(message: str) -> ValidationError:
    return ValidationError({"extra_group_response": [message]})
