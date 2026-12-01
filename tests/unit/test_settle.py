from axtree_mcp.core.settle import Settle, decide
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
