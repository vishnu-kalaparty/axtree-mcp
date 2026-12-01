# Evals

Measurements a reader can repeat. Nothing here is a claim until a number below backs it.

## Tier 1: tokens (`evals/tokens`)

The same window, given to a model in five ways, measured in size. No model is involved.

| Encoding | What is measured |
|---|---|
| Screenshot | tokens by the published rule `ceil(w/28) * ceil(h/28)`, after resizing to fit 1,568 px on the long side (and at most 1,568 patches); and the high-resolution tier, 2,576 px and at most 4,784 patches |
| Raw tree | the whole element tree as compact JSON |
| Outline | the `ax_read` outline reply, wrapped as it is sent |
| Text | the `ax_read` text reply, wrapped as it is sent |
| After one press | the `ax_act` reply: the step line and only the changed lines |

Saved windows are in `evals/tokens/windows/`, with the window's pixel size beside each tree.
They are made from the test fixture by `make_windows.py`; `measure.py` writes `RESULTS.md`.

    uv run python -m evals.tokens.make_windows     saves the windows (starts the fixture)
    uv run python -m evals.tokens.measure          writes RESULTS.md
    uv run python -m evals.tokens.measure --live   one row for the app in front

`--live` reads whatever app you used last. Run it on your own windows; the committed results
never include one.

## Tier 1b: one task (`evals/task`)

A fixed task on the fixture, through the real server started over stdio as a client starts it:
read, type two fields, press a switch, set a slider, press Send. Every reply is measured, one step
per call and all steps in one call, against a screenshot at the start and after each step. No
model runs the task. With `--count`, both sides are counted by the token counting endpoint (free;
needs `ANTHROPIC_API_KEY`): the replies, and a capture of the window, or without Screen Recording
an image of its pixel size, since image tokens depend only on size.

    uv run python -m evals.task.measure                                      estimates
    uv run --with anthropic python -m evals.task.measure --count             counted

### Reporting rules

- Say how each number was obtained: counted (characters, the screenshot rule) or estimated
  (tokens of text are characters / 4, and are labelled as an estimate).
- Every number carries its date and the commit it was measured at, with `-dirty` after the commit when the tree had changes.
- The size of the tool list (the instructions and every tool definition, which a client loads once per session) is stated in characters and estimated tokens.
- Name what a window is: the fixture is WebKit and AppKit, not Chromium or Electron.
- Do not put these numbers in the README. Link here.
