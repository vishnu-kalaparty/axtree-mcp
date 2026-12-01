# Task table: fill and send a form

Measured 2026-11-30 at commit 547922c, on darwin, Python 3.12.11. No model ran the task. Median of 5 runs of each way.

The task: read the fixture window, type Name, type Notes, press Wrap, set Quality, press Send (the server asks; the eval answers yes). The window is the whole fixture (native controls, a 500-row table and a WebKit page), 2080x1336 pixels.

Reply tokens are counted by the token counting endpoint for claude-opus-5-5. A screenshot is 3,602 tokens, an image of the window's pixel size (image tokens depend only on size), counted the same way for claude-opus-5-5; the screenshot row is 6 looks (the start and after each step). Both leave out the model's own output, which both ways share.

| Way | Calls | Reply characters | Tokens | Median ax_act | Whole task |
|---|---|---|---|---|---|
| Screenshot after every step | 6 | n/a | 21,612 | n/a | n/a |
| axtree, one step per call | 6 | 1,110 | 630 | 349 ms | 2597 ms |
| axtree, five steps in one call | 2 | 978 | 475 | 474 ms | 603 ms |

One step per call: 2.9% of the screenshot tokens (34x fewer). Five steps in one call: 2.2% of the screenshot tokens (45x fewer).

Each run starts the server as an MCP client does, a subprocess over stdio, and its start is not timed. The times are from each request to its reply, with no model turn between calls.
