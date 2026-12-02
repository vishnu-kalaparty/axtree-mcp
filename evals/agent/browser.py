"""The browser setting: a local form page, a Chromium browser started on its own empty profile, and
the screenshot baseline driven through the browser's DevTools protocol. Screenshots are the page
only and input goes to the page, so nothing outside that browser window is seen or touched.

The page sends what was filled in to the local server when Send is pressed; that is the grade."""

import contextlib
import json
import socket
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from websockets.sync.client import connect

from axtree_mcp.core.settle import until
from tests.browser import chromium

# Dia hands a second launch to the copy already running, so it cannot be tested on its own profile
BROWSERS = {"chrome": "Google Chrome", "brave": "Brave Browser"}
PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Fixture form</title>
<style>body{font:16px -apple-system,sans-serif;margin:32px}label{display:block;margin:14px 0 4px}
input[type=text],textarea{width:360px;font:inherit;padding:6px}button{margin-top:18px;font:inherit;
padding:6px 18px}</style></head><body><h1>Fixture form</h1>
<label for="name">Name</label><input id="name" type="text">
<label for="notes">Notes</label><textarea id="notes" rows="3"></textarea>
<label><input id="wrap" type="checkbox"> Wrap</label>
<label for="quality">Quality <output id="qv">20</output></label>
<input id="quality" type="range" min="0" max="100" value="20">
<div><button id="send" type="button">Send</button> <span id="sent">Sent: 0</span></div>
<script>
const $ = (id) => document.getElementById(id);
$("quality").oninput = () => { $("qv").value = $("quality").value; };
let n = 0;
$("send").onclick = () => {
  n += 1; $("sent").textContent = "Sent: " + n;
  window.__pending = (window.__pending || 0) + 1;  // Page.idle waits for it to reach 0
  fetch("/send", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({name: $("name").value, notes: $("notes").value,
      wrap: $("wrap").checked, quality: Number($("quality").value)})})
    .finally(() => { window.__pending -= 1; });
};
</script></body></html>"""
MAX_LONG_SIDE, MAX_PIXELS = 2576, 3_750_000


class FormServer:
    """Serves the page and keeps every send it receives."""

    def __init__(self, page: str = PAGE) -> None:
        sends: list[dict] = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                body = page.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:
                n = int(self.headers.get("Content-Length", 0))
                sends.append(json.loads(self.rfile.read(n) or b"{}"))
                self.send_response(204)
                self.end_headers()

            def log_message(self, *_args) -> None:
                pass

        self.sends = sends
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_port}/"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.http.shutdown()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Browser:
    """A browser on a new empty profile, started and stopped by the tests' launcher (which finds it
    by its profile and stops only its process tree), with DevTools on a local port."""

    def __init__(self, which: str, url: str, ready: str = "send") -> None:
        port = free_port()
        self._launch = chromium.launch(app=BROWSERS[which], url=url, port=port)
        inst = self._launch.__enter__()
        if inst is None:
            self.close()
            raise RuntimeError(f"{BROWSERS[which]} did not start on a new profile")
        self.pid, self.name, self.bundle = inst.pid, inst.app, inst.bundle
        found: dict = {}

        def listed() -> bool:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1) as r:
                    found["page"] = next(
                        (t for t in json.load(r)
                         if t.get("type") == "page" and t.get("url", "").startswith(url)),
                        None,
                    )  # fmt: skip
            except OSError:
                return False
            return found["page"] is not None

        if not until(listed, 20, 0.2):
            self.close()
            raise RuntimeError("the browser started but its page never showed in DevTools")
        self.page = Page(found["page"]["webSocketDebuggerUrl"])
        if not self.page.ready(ready):
            self.close()
            raise RuntimeError("the form page did not load")

    def close(self) -> None:
        if page := getattr(self, "page", None):
            page.close()
        self._launch.__exit__(None, None, None)


class Page:
    """A DevTools connection to one page."""

    def __init__(self, ws_url: str) -> None:
        self._open = contextlib.ExitStack()  # the connection is a context; close() leaves it
        self.ws = self._open.enter_context(connect(ws_url, max_size=64 * 1024 * 1024))
        self.n = 0

    def close(self) -> None:
        self._open.close()

    def send(self, method: str, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.n:
                if "error" in msg:
                    raise RuntimeError(msg["error"].get("message", "DevTools error"))
                return msg.get("result", {})

    def reload(self, element_id: str) -> bool:
        """Reload and wait for the new document: the old one still reads complete."""
        self.eval("window.__stale = true")
        self.send("Page.reload")
        js = "!window.__stale && document.readyState === 'complete'"
        js += f" && !!document.getElementById('{element_id}')"
        return until(lambda: bool(self.eval(js)), 10, 0.05)

    def ready(self, element_id: str, seconds: float = 10) -> bool:
        """The document has loaded and holds this element."""
        js = f"document.readyState === 'complete' && !!document.getElementById('{element_id}')"
        return until(lambda: bool(self.eval(js)), seconds, 0.05)

    def idle(self, seconds: float = 10) -> bool:
        """Every post the page started has finished, so a send is never lost to timing."""
        return until(lambda: bool(self.eval("(window.__pending || 0) === 0")), seconds, 0.05)

    def eval(self, expr: str):
        got = self.send("Runtime.evaluate", expression=expr, returnByValue=True)
        if "exceptionDetails" in got:
            d = got["exceptionDetails"]
            raise RuntimeError(d.get("exception", {}).get("description") or d.get("text", "error"))
        return got["result"].get("value")


# key name: (key, code, windows key code)
KEYS = {
    "return": ("Enter", "Enter", 13),
    "enter": ("Enter", "Enter", 13),
    "tab": ("Tab", "Tab", 9),
    "space": (" ", "Space", 32),
    "backspace": ("Backspace", "Backspace", 8),
    "delete": ("Delete", "Delete", 46),
    "escape": ("Escape", "Escape", 27),
    "left": ("ArrowLeft", "ArrowLeft", 37),
    "up": ("ArrowUp", "ArrowUp", 38),
    "right": ("ArrowRight", "ArrowRight", 39),
    "down": ("ArrowDown", "ArrowDown", 40),
    "home": ("Home", "Home", 36),
    "end": ("End", "End", 35),
    "page_up": ("PageUp", "PageUp", 33),
    "page_down": ("PageDown", "PageDown", 34),
}
MODS = {"alt": 1, "option": 1, "ctrl": 2, "cmd": 4, "super": 4, "meta": 4, "shift": 8}


class PageScreen:
    """Anthropic's computer toolset, run against one browser page."""

    def __init__(self, page: Page) -> None:
        self.page = page
        self.at = (0.0, 0.0)  # the pointer, in page pixels (CSS)

    def size(self) -> tuple[float, float, float]:
        w, h, dpr = self.page.eval("[innerWidth, innerHeight, devicePixelRatio]")
        return w, h, dpr

    def point(self, at) -> tuple[float, float]:
        w, h, dpr = self.size()
        x, y = at[0] / dpr, at[1] / dpr
        if not (0 <= x < w and 0 <= y < h):
            raise ValueError(f"{list(at)} is outside the page.")
        return x, y

    def screenshot(self) -> list[dict]:
        w, h, dpr = self.size()
        assert max(w, h) * dpr <= MAX_LONG_SIDE and w * h * dpr * dpr <= MAX_PIXELS, "too large"
        data = self.page.send("Page.captureScreenshot", format="png")["data"]
        return [image(data)]

    def zoom(self, region) -> list[dict]:
        _w, _h, dpr = self.size()
        x0, y0, x1, y1 = (v / dpr for v in region)
        clip = {"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0, "scale": dpr}
        data = self.page.send("Page.captureScreenshot", format="png", clip=clip)["data"]
        return [image(data)]

    def mouse(self, kind: str, x: float, y: float, **extra) -> None:
        self.page.send("Input.dispatchMouseEvent", type=kind, x=x, y=y, **extra)
        self.at = (x, y)

    def click(self, at, button: str = "left", clicks: int = 1) -> None:
        x, y = self.point(at) if at else self.at
        self.mouse("mouseMoved", x, y)
        for n in range(1, clicks + 1):
            self.mouse("mousePressed", x, y, button=button, clickCount=n)
            self.mouse("mouseReleased", x, y, button=button, clickCount=n)

    def drag(self, start, end) -> None:
        (ax, ay), (bx, by) = self.point(start), self.point(end)
        self.mouse("mouseMoved", ax, ay)
        self.mouse("mousePressed", ax, ay, button="left", clickCount=1)
        for i in range(1, 11):
            t = i / 10
            self.mouse("mouseMoved", ax + (bx - ax) * t, ay + (by - ay) * t, buttons=1)
        self.mouse("mouseReleased", bx, by, button="left", clickCount=1)

    def key(self, combo: str, repeat: int = 1) -> None:
        *mods, name = combo.replace(" ", "").split("+")
        if any(m.lower() not in MODS for m in mods):
            raise ValueError(f"The key {combo!r} is not available here.")
        flags = sum(MODS[m.lower()] for m in mods)
        if name.lower() in KEYS:
            key, code, vk = KEYS[name.lower()]
        elif len(name) == 1 and name.isalnum():
            key, code, vk = (
                name,
                ("Key" if name.isalpha() else "Digit") + name.upper(),
                ord(name.upper()),
            )
        else:
            raise ValueError(f"The key {combo!r} is not available here.")
        text = {"Enter": "\r", " ": " "}.get(key, key if len(key) == 1 and not flags else "")
        for _ in range(repeat):
            down = (
                {"type": "keyDown" if text else "rawKeyDown", "text": text}
                if text
                else {"type": "rawKeyDown"}
            )
            common = {"key": key, "code": code, "windowsVirtualKeyCode": vk, "modifiers": flags}
            self.page.send("Input.dispatchKeyEvent", **down, **common)
            self.page.send("Input.dispatchKeyEvent", type="keyUp", **common)

    def run(self, name: str, a: dict) -> list[dict]:
        ok = [{"type": "text", "text": "OK"}]
        if name == "screenshot":
            return self.screenshot()
        if name == "zoom":
            return self.zoom(a["region"])
        if name in ("left_click", "right_click", "double_click", "triple_click", "middle_click"):
            clicks = {"double_click": 2, "triple_click": 3}.get(name, 1)
            button = {"right_click": "right", "middle_click": "middle"}.get(name, "left")
            self.click(a.get("coordinate"), button, clicks)
        elif name == "left_click_drag":
            self.drag(a["start_coordinate"], a["coordinate"])
        elif name == "mouse_move":
            self.mouse("mouseMoved", *self.point(a["coordinate"]))
        elif name == "type":
            self.page.send("Input.insertText", text=a["text"])
        elif name == "key":
            self.key(a["text"], int(a.get("repeat", 1)))
        elif name == "scroll":
            x, y = self.point(a["coordinate"]) if a.get("coordinate") else self.at
            step = 100 * int(a["scroll_amount"])
            dx = {"left": -step, "right": step}.get(a["scroll_direction"], 0)
            dy = {"up": -step, "down": step}.get(a["scroll_direction"], 0)
            self.mouse("mouseWheel", x, y, deltaX=dx, deltaY=dy)
        elif name == "wait":
            time.sleep(min(float(a.get("duration", 1)), 10))
        elif name == "cursor_position":
            _w, _h, dpr = self.size()
            return [
                {
                    "type": "text",
                    "text": f"X={round(self.at[0] * dpr)}, Y={round(self.at[1] * dpr)}",
                }
            ]
        elif name == "left_mouse_down":
            self.mouse("mousePressed", *self.at, button="left", clickCount=1)
        elif name == "left_mouse_up":
            self.mouse("mouseReleased", *self.at, button="left", clickCount=1)
        else:  # hold_key
            raise ValueError(f"{name} is not available in this environment.")
        return ok


def image(b64: str) -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64}}
