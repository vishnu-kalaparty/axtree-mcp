"""A stand-in for the server: wakes the app whose pid it is given, then waits to be stopped."""

import sys
import time

from axtree_mcp.backends.macos import wake

wake.FIRST_WAIT, wake.SECOND_WAIT = 0.05, 0.1  # the page never appears: keep the waits short
waker = wake.Waker()
waker.wake(int(sys.argv[1]), lambda: False)
print("woken", flush=True)
time.sleep(60)
