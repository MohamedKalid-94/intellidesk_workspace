import pytest
from pydantic import ValidationError

from tool_models import CreateTaskInput, GetProjectTasksInput

PROJECT = "11111111-1111-1111-1111-111111111111"


def test_a_good_task_is_accepted_and_its_title_is_trimmed():
    assert CreateTaskInput(project_id=PROJECT, title="  Revise chapter 3  ").title == "Revise chapter 3"


@pytest.mark.parametrize("title", ["", "   ", "x" * 201])
def test_bad_titles_are_rejected(title):
    with pytest.raises(ValidationError):
        CreateTaskInput(project_id=PROJECT, title=title)


def test_a_project_id_must_be_a_uuid():
    with pytest.raises(ValidationError):
        GetProjectTasksInput(project_id="not-a-uuid")


def test_unknown_fields_are_refused():
    with pytest.raises(ValidationError):
        CreateTaskInput(project_id=PROJECT, title="x", user_id="someone-else")