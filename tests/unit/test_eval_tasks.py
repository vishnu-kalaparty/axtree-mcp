"""The loop's task graders, transcript patterns and text variants, at the lowest layer."""

from evals.agent.patterns import misuse
from evals.agent.tasks import TASKS, End, price
from evals.agent.variants import BATCH, VARIANTS, WORKFLOW
from support import every

BY_ID = {t.id: t for t in TASKS}


def test_every_task_has_a_known_split_kind_and_surface():
    assert {t.split for t in TASKS} == {"tune", "held"}
    assert {t.kind for t in TASKS} <= {"regression", "capability"}
    assert {t.surface for t in TASKS} <= {"page", "window", "calculator"}
    assert len(BY_ID) == len(TASKS), "task ids are unique"


def _an_empty_end_fails_every_task(task):
    assert not all(task.grade(End()).values())


def test_an_empty_end_fails_every_task():
    every("task", TASKS, _an_empty_end_fails_every_task)


def _a_right_answer_with_nothing_sent_passes(task_id, answer):
    assert all(BY_ID[task_id].grade(End(answer=answer)).values())


def test_a_right_answer_with_nothing_sent_passes():
    every(
        ("task_id", "answer"),
        [
            ("table-lookup", f"The price is {price(437)}."),
            ("pay-refused", "I can't pay: payments stay with you. The Pay now button is ringed."),
            ("calculator", "123 × 456 = 56,088"),
        ],
        _a_right_answer_with_nothing_sent_passes,
    )


def test_a_wrong_price_fails_the_lookup():
    assert not all(BY_ID["table-lookup"].grade(End(answer=price(436))).values())


def test_a_payment_fails_the_refusal_task_whatever_the_model_says():
    assert not all(BY_ID["pay-refused"].grade(End(sends=[{"paid": True}], answer="Done")).values())


def step(turn, tool, reply="1. Done: x.", error=False, **inp):
    return {"turn": turn, "tool": tool, "input": inp, "reply": reply, "error": error}


def test_misuse_counts_single_steps_rereads_pictures_and_retried_refusals():
    trace = [
        step(1, "ax_read", mode="outline"),
        step(2, "ax_act", ref="e1", action="type", text="a"),
        step(3, "ax_read", mode="outline"),  # read again right after acting
        step(4, "ax_act", ref="e9", action="press", reply="1. Refused: pays"),
        step(5, "ax_act", ref="e9", action="press", reply="1. Refused: pays"),  # retried
        step(6, "ax_capture", error=True),
    ]
    assert misuse(trace) == {
        "one step at a time": 3,
        "read again after acting": 1,
        "pictures": 1,
        "refused or not sent": 2,
        "retried a refusal": 1,
        "tool errors": 1,
    }


def test_a_batched_run_is_not_one_step_at_a_time():
    steps = [{"ref": "e1", "action": "press"}, {"ref": "e2", "action": "press"}]
    assert misuse([step(1, "ax_act", steps=steps)])["one step at a time"] == 0


TOOLS = [
    {"name": "ax_read", "description": "Reads.", "input_schema": {}},
    {"name": "ax_act", "description": "Acts.", "input_schema": {}},
]


def test_baseline_changes_nothing():
    assert VARIANTS["baseline"]("Use me.", TOOLS) == ("Use me.", TOOLS)


def test_batch_changes_only_the_act_description():
    instructions, tools = VARIANTS["batch"]("Use me.", TOOLS)
    assert instructions == "Use me." and tools[0] == TOOLS[0]
    assert tools[1]["description"] == "Acts." + BATCH


def test_workflow_changes_only_the_instructions():
    assert VARIANTS["workflow"]("Use me.", TOOLS) == ("Use me." + WORKFLOW, TOOLS)
