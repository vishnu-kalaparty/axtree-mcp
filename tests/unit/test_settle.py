from axtree_mcp.core.settle import Settle, decide, steady, until
from support import every

C, N, S = Settle.CHANGED, Settle.NO_CHANGE, Settle.STILL_CHANGING


def _the_decision_table(notices, now, timeout, want):
    assert decide(notices, now, timeout) == want


def test_the_decision_table():
    every(
        ("notices", "now", "timeout", "want"),
        [
            ([], 0.0, 2.0, None),
            ([], 0.149, 2.0, None),
            ([], 0.15, 2.0, N),
            ([], 0.05, 0.05, N),  # a timeout shorter than the first wait ends it
            ([0.05], 0.1, 2.0, None),
            ([0.05], 0.299, 2.0, None),
            ([0.05], 0.30, 2.0, C),
            ([0.05, 0.2], 0.30, 2.0, None),  # a new notice restarts the quiet time
            ([0.05, 0.2], 0.45, 2.0, C),
            ([0.1, 1.9], 1.99, 2.0, None),
            ([0.1, 1.9], 2.0, 2.0, S),
            ([0.1, 1.95], 2.0, 2.0, S),
            ([0.1], 2.0, 2.0, C),  # quiet and out of time at once: it settled
        ],
        _the_decision_table,
    )


class Clock:
    """Time that moves only when the code under test sleeps."""

    def __init__(self) -> None:
        self.t = 0.0

    def now(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.t += s


def test_until_returns_as_soon_as_the_condition_holds_and_false_at_the_deadline():
    c = Clock()
    assert until(lambda: c.t >= 0.1, 1.0, 0.02, c.now, c.sleep) and 0.1 <= c.t < 0.13
    c = Clock()
    assert not until(lambda: False, 0.5, 0.02, c.now, c.sleep) and 0.5 <= c.t < 0.53


def test_steady_waits_until_two_looks_agree_and_says_when_it_never_did():
    c = Clock()
    values = iter([1, 2, 3, 3, 9])
    assert steady(lambda: next(values), 1.0, 0.05, c.now, c.sleep) == (3, True)
    c = Clock()
    assert steady(lambda: c.t, 0.2, 0.05, c.now, c.sleep)[1] is False  # it never held still
