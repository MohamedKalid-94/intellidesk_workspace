import logging

from graph.events import log_transition


def lines(caplog):
    return [record.getMessage() for record in caplog.records]


def test_a_line_names_the_node_the_step_the_verdict_and_the_attempts(caplog):
    caplog.set_level(logging.INFO, logger="intellidesk.graph")
    log_transition("auditor", {"plan": ["a", "b", "c"], "current_step": 1, "verdict": "FAIL", "attempts": 2})
    assert lines(caplog) == ["node=auditor step=2/3 verdict=FAIL attempts=2"]


def test_before_there_is_a_plan_the_step_and_verdict_are_dashes(caplog):
    caplog.set_level(logging.INFO, logger="intellidesk.graph")
    log_transition("planner", {"goal": "do the job"})
    assert lines(caplog) == ["node=planner step=- verdict=- attempts=0"]


def test_a_line_never_contains_the_goal_the_results_or_anything_about_the_user(caplog):
    caplog.set_level(logging.INFO, logger="intellidesk.graph")
    log_transition(
        "worker",
        {"goal": "SECRET GOAL", "plan": ["a"], "current_step": 0, "draft": "SECRET DRAFT", "step_results": ["SECRET"], "critique": "SECRET"},
    )
    assert "SECRET" not in " ".join(lines(caplog))