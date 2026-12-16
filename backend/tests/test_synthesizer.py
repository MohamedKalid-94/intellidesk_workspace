from graph import synthesizer as synth_module
from graph.synthesizer import NOT_ATTEMPTED, SYNTH_SYSTEM, build_synthesis_prompt, synthesizer_node


def state(**extra):
    base = {
        "goal": "Summarise my notes and create tasks",
        "plan": ["Find the notes", "Summarise them", "Create tasks"],
        "step_results": ["Found notes.pdf [notes.pdf]", "Summary: topics A and B [notes.pdf]"],
        "messages": [{"role": "user", "content": "Summarise my notes and create tasks"}],
    }
    return base | extra


def says(monkeypatch, *pieces):
    seen = {}

    async def fake(prompt, **kwargs):
        seen.update(prompt=prompt, **kwargs)
        for piece in pieces:
            yield piece

    monkeypatch.setattr(synth_module, "astream", fake)
    return seen


def test_the_prompt_lays_out_every_step_with_its_result_and_marks_the_ones_never_reached():
    prompt = build_synthesis_prompt(state())
    assert "The user asked: Summarise my notes and create tasks" in prompt
    assert "Step 1 (Find the notes): Found notes.pdf [notes.pdf]" in prompt
    assert f"Step 3 (Create tasks): {NOT_ATTEMPTED}" in prompt


def test_a_step_that_was_given_up_on_is_shown_with_its_note():
    note = "(Not completed after 3 attempts. Step: Summarise them. Reviewer's last comment: too vague)"
    assert note in build_synthesis_prompt(state(step_results=["Found notes.pdf", note]))


async def test_the_answer_is_written_by_a_model_told_to_be_honest(monkeypatch):
    seen = says(monkeypatch, "  Here is your ", "summary [notes.pdf].  ")
    result = await synthesizer_node(state())
    assert result["answer"] == "Here is your summary [notes.pdf]."
    assert result["messages"][-1] == {"role": "assistant", "content": "Here is your summary [notes.pdf]."}
    assert seen["system_instruction"] == SYNTH_SYSTEM
    assert "Do not invent" in SYNTH_SYSTEM and "not completed" in SYNTH_SYSTEM and "citations" in SYNTH_SYSTEM


async def test_an_empty_reply_never_becomes_an_empty_answer(monkeypatch):
    says(monkeypatch, "   ")
    result = await synthesizer_node(state())
    assert result["answer"] == "Found notes.pdf [notes.pdf]\n\nSummary: topics A and B [notes.pdf]"