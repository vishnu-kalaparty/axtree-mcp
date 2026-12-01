"""A stand-in for the server: wakes the app whose pid it is given, then waits to be stopped."""

import sys
import threading
import time

from axtree_mcp.backends.macos import wake

wake.FIRST_WAIT, wake.SECOND_WAIT = 0.05, 0.1  # the page never appears: keep the waits short
waker = wake.Waker()  # made on the main thread; the server wakes from a worker
threading.Thread(target=waker.wake, args=(int(sys.argv[1]), lambda: False)).start()
time.sleep(1)
print("woken", flush=True)
time.sleep(60)
