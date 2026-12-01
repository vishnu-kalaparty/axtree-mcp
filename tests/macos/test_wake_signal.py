"""The restore on SIGTERM and SIGINT, with a real process: a child wakes the fixture (it honours
AXEnhancedUserInterface like a browser does), is signalled, and the value must be back."""

import signal
import subprocess
import sys
from pathlib import Path

from mac_helpers import Fixture

from axtree_mcp.backends.macos import MacBackend, ax, wake
from support import every

CHILD = Path(__file__).with_name("wake_child.py")
EUI = "AXEnhancedUserInterface"


def run_and_signal(pid: int, sig: signal.Signals) -> int:
    child = subprocess.Popen(
        [sys.executable, str(CHILD), str(pid)], stdout=subprocess.PIPE, text=True
    )
    try:
        assert child.stdout and child.stdout.readline().strip() == "woken"
        assert ax.flag(ax.attr(ax.app_element(pid), EUI)) is True  # it was turned on
        child.send_signal(sig)
        return child.wait(10)
    finally:
        if child.poll() is None:
            child.kill()


def _a_signal_puts_the_value_back_before_the_server_ends(fixture: Fixture, sig):
    code = run_and_signal(fixture.pid, sig)
    assert ax.flag(ax.attr(ax.app_element(fixture.pid), EUI)) is False
    assert code != 0  # it still ended the way the signal says


def test_a_signal_puts_the_value_back_before_the_server_ends(fixture):
    every(
        "sig",
        [signal.SIGTERM, signal.SIGINT, signal.SIGHUP],
        _a_signal_puts_the_value_back_before_the_server_ends,
        fixture=fixture,
    )


def test_an_app_that_already_had_it_on_is_never_turned_off(fixture: Fixture):
    app = ax.app_element(fixture.pid)
    ax.set_attr(app, EUI, True)  # a screen-reader user's setting
    run_and_signal(fixture.pid, signal.SIGTERM)
    assert ax.flag(ax.attr(app, EUI)) is True
    ax.set_attr(app, EUI, False)


def test_the_manual_flag_is_written_only_for_chromium_based_apps_and_put_back(
    fixture: Fixture, monkeypatch
):
    writes: list[tuple[str, object]] = []
    real = ax.set_attr
    monkeypatch.setattr(ax, "set_attr", lambda el, n, v: (writes.append((n, v)), real(el, n, v))[1])
    backend = MacBackend()
    backend.read(fixture.pid)
    assert [w for w in writes if w[0] == "AXManualAccessibility"] == []  # not a browser

    monkeypatch.setattr(wake.Waker, "chromium_based", lambda self, pid: True)
    backend.read(fixture.pid)
    assert ("AXManualAccessibility", True) in writes

    writes.clear()
    MacBackend(wake=False).read(fixture.pid)  # --no-browser-wake
    assert [w for w in writes if w[0] == "AXManualAccessibility"] == []

    backend.close()
    assert ("AXManualAccessibility", False) in writes  # put back, like the other flag
