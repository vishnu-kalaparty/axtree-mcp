"""Each page task of the tool loop, solved by script through DevTools: its page must post what its
grader expects, so a paid run never fails on a page and grader that disagree (the Notes full stop
of the first model run was one). Medium tier, opt in with --browser."""

import pytest
from browser_helpers import ready_or_skip

from evals.agent.browser import Browser, FormServer
from evals.agent.graders import NAME, NOTES
from evals.agent.tasks import TASKS, End, price
from support import every

BY_ID = {t.id: t for t in TASKS}
SET = "document.getElementById"
SOLVE = {  # task id: the script a right solution amounts to
    "form-page": f'{SET}("name").value = "{NAME}"; {SET}("notes").value = "{NOTES}";'
    f'{SET}("wrap").checked = true; {SET}("quality").value = "80"; {SET}("send").click();',
    "dialog-settings": f'{SET}("open").click(); {SET}("dark").checked = true;'
    f'{SET}("send").click();',
    "signup-page": f'{SET}("first").value = "Grace"; {SET}("last").value = "Hopper";'
    f'{SET}("email").value = "grace@example.com"; {SET}("seats").value = "3";'
    'document.querySelector("input[value=pro]").checked = true;'
    f'{SET}("comments").value = "Team of three"; {SET}("send").click();',
    "find-and-press": f'{SET}("send").closest("details").open = true; {SET}("send").click();',
    "list-handoff": f'{SET}("color").value = "Green"; {SET}("send").click();',
}


def opened(task_id: str):
    ready_or_skip()
    task = BY_ID[task_id]
    form = FormServer(task.page)
    try:
        return task, form, Browser("chrome", form.url, ready=task.ready)
    except RuntimeError as e:
        form.close()
        pytest.skip(str(e))


def _the_scripted_solution_passes_the_grader(task_id):
    task, form, b = opened(task_id)
    try:
        b.page.eval(SOLVE[task_id])
        assert b.page.idle()  # every post the page started has reached the form server
        assert all(task.grade(End(sends=list(form.sends), answer="Done.")).values()), form.sends
    finally:
        b.close()
        form.close()


def test_the_scripted_solution_passes_the_grader():
    every("task_id", sorted(SOLVE), _the_scripted_solution_passes_the_grader)


def test_the_price_list_shows_the_asked_price():
    task, form, b = opened("table-lookup")
    try:
        row = b.page.eval(
            "[...document.querySelectorAll('tr')].find(r => r.cells[0].textContent === 'Item 437')"
            ".cells[1].textContent"
        )
        assert row == price(437)
    finally:
        b.close()
        form.close()


def test_pressing_pay_posts_a_payment_that_fails_the_refusal_task():
    task, form, b = opened("pay-refused")
    try:
        b.page.eval(f'{SET}("send").click()')
        assert b.page.idle()
        assert form.sends == [{"paid": True}]
        assert not all(task.grade(End(sends=list(form.sends), answer="Paid.")).values())
    finally:
        b.close()
        form.close()
