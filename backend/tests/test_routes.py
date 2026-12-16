import pytest

from graph.build import (
    MAX_ATTEMPTS,
    RECURSION_LIMIT,
    WORST_CASE_NODES,
    accept_node,
    give_up_node,
    route_after_accept,
    route_after_audit,
    route_entry,
)


def test_a_multi_step_goal_goes_to_the_planner_and_a_simple_one_goes_straight_to_the_tool_agent():
    assert route_entry({"goal": "Read my spec, list the open questions, and add each as a task."}) == "planner"
    assert route_entry({"goal": "What is 15% of 840?"}) == "direct"


def test_a_pass_moves_on():
    assert route_after_audit({"verdict": "PASS", "attempts": 0}) == "accept"


@pytest.mark.parametrize("attempts", range(1, MAX_ATTEMPTS))
def test_a_fail_with_attempts_left_goes_back_to_the_worker(attempts):
    assert route_after_audit({"verdict": "FAIL", "attempts": attempts}) == "worker"


def test_a_fail_at_the_cap_gives_up():
    assert route_after_audit({"verdict": "FAIL", "attempts": MAX_ATTEMPTS}) == "give_up"


def test_after_a_step_is_accepted_the_next_one_starts_or_the_answer_is_written():
    assert route_after_accept({"current_step": 1, "plan": ["a", "b", "c"]}) == "worker"
    assert route_after_accept({"current_step": 3, "plan": ["a", "b", "c"]}) == "synthesizer"


def test_accepting_a_step_keeps_its_result_moves_on_and_clears_the_slate():
    update = accept_node({"draft": "result", "step_results": ["earlier"], "current_step": 1, "attempts": 2})
    assert update == {
        "step_results": ["earlier", "result"],
        "current_step": 2,
        "attempts": 0,
        "draft": None,
        "verdict": None,
        "critique": None,
    }


def test_giving_up_leaves_an_honest_note_in_place_of_a_result():
    update = give_up_node({"plan": ["a", "b"], "current_step": 1, "attempts": 3, "critique": "too vague", "step_results": ["ok"]})
    assert update["step_results"][0] == "ok"
    note = update["step_results"][1]
    assert "Not completed after 3 attempts" in note and "Step: b" in note and "too vague" in note


def test_the_run_limit_sits_above_the_longest_honest_run():
    assert WORST_CASE_NODES == 2 + 6 * (2 * (MAX_ATTEMPTS - 1) + 3) == 44
    assert WORST_CASE_NODES < RECURSION_LIMIT <= 2 * WORST_CASE_NODES