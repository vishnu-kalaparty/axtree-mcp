"""`ax.hit_is` with the system calls replaced: no browser and no window are needed."""

import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="needs the macOS backend")

if sys.platform == "darwin":
    from axtree_mcp.backends.macos import ax

TARGET, GROUP, OTHER_APP = "target", "group", "other-app"
PIDS = {TARGET: 1, GROUP: 1, OTHER_APP: 2}


@pytest.fixture
def hits(monkeypatch):
    """Answers the hit-test with each name in turn (the last one repeats); counts the asks."""
    asked, slept = [], []

    def run(*answers: str) -> None:
        queue = list(answers)

        def at_position(_system, _x, _y, _none):
            asked.append(1)
            return ax.OK, queue.pop(0) if len(queue) > 1 else queue[0]

        monkeypatch.setattr(ax.AS, "AXUIElementCopyElementAtPosition", at_position)

    monkeypatch.setattr(ax.AS, "AXUIElementCreateSystemWide", lambda: "system")
    monkeypatch.setattr(ax, "pid_of", lambda el: PIDS[el])
    monkeypatch.setattr(ax, "CFEqual", lambda a, b: a == b)
    monkeypatch.setattr(ax, "attr", lambda el, name: None)  # a group has no parent in the model
    monkeypatch.setattr(ax.time, "sleep", slept.append)
    run.asked, run.slept = asked, slept  # type: ignore[attr-defined]
    return run


def test_a_coarse_first_answer_from_the_same_app_is_asked_again(hits):
    hits(GROUP, TARGET)
    assert ax.hit_is((5.0, 5.0), TARGET) is True
    assert len(hits.asked) == 2 and hits.slept == [ax.HIT_GAP]


def test_an_element_of_another_app_is_a_plain_no_with_no_retry(hits):
    hits(OTHER_APP)
    assert ax.hit_is((5.0, 5.0), TARGET) is False
    assert len(hits.asked) == 1 and hits.slept == []


def test_never_the_target_is_false_after_exactly_the_tries(hits):
    hits(GROUP)
    assert ax.hit_is((5.0, 5.0), TARGET) is False
    assert len(hits.asked) == ax.HIT_TRIES and len(hits.slept) == ax.HIT_TRIES - 1
