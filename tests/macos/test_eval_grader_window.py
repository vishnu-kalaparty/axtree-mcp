"""The window grader against the real test window: untouched it fails every check, and after the
scripted fill through the server over stdio it passes every check. Medium tier."""

import asyncio

from mac_helpers import Fixture

from evals.agent.graders import grade_window
from evals.task.measure import task


def test_the_untouched_form_fails_every_check(fixture: Fixture):
    assert not any(grade_window(fixture.backend.read(fixture.pid).root).values())


def test_the_scripted_fill_passes_every_check(fixture: Fixture):
    asyncio.run(task(fixture.pid, batched=True))
    assert all(grade_window(fixture.backend.read(fixture.pid).root).values())
