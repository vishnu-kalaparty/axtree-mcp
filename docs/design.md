# Design

## Three layers

    MCP layer      src/axtree_mcp/  server, tools/, asks, policy, replies, state, cli
        |
    Pure core      src/axtree_mcp/core/  elements, outline, names, label and key and link rules
        |
    Backend        src/axtree_mcp/backends/  one interface, one folder per system

| Layer | Job | Knows about |
|---|---|---|
| MCP layer | Registers the five tools, applies the switches, asks the user, builds each reply, keeps the state of one run | The core and the backend interface |
| Pure core | Turns a tree into lines, keeps element names, compares reads, rates labels, keys and addresses, cleans text | Only itself and the standard library |
| Backend | Reads the tree and performs actions on one operating system | The system's own interfaces |

## Why the core has no system imports

Every rule that decides whether something is safe lives in the core. The core takes plain data in (`Element`, a label, a key combination, an address) and gives plain data out. That has three effects:

- The rules run on any system, so the same tests run on Linux in CI.
- A rule can be read and tested without an app, a window or a permission.
- A new backend cannot change what is safe. It maps its system onto the same elements and the same rules apply.

The core's imports are the standard library and `axtree_mcp.core` itself.

## The backend interface

`src/axtree_mcp/backends/base.py` holds one `Protocol`, `Backend`. The server only calls it. The methods:

| Group | Methods |
|---|---|
| The system | `permission`, `apps`, `front_app`, `host_app`, `find_app`, `is_browser` |
| Reading | `read`, `menu`, `selection`, `title`, `focused`, `alive`, `settle`, `frontmost`, `visible`, `shortcut_title` |
| Acting | `perform`, `press_keys`, `pointer`, `activate`, `open`, `highlight` |
| Pictures | `capture` |
| Browsers | `chromium_based`, `wake` |

`read` returns a `Snapshot` of the whole window and never prunes it. The core decides what to show. An element carries a `key`, the backend's own identity for it, which the core uses to give the element a stable name. `alive` gives the element as it is now, so a rule can check a label again at the moment of acting. A backend that cannot do something raises `NotAvailable`, and the reply says so.

Two backends exist: `macos`, which uses the Accessibility API, and `fake`, an in-memory screen that the server tests use. On a system with no backend, `serve` exits with a message and `doctor` says there is none.

## Adding a Windows or Linux backend

1. Create `src/axtree_mcp/backends/<system>/` and implement `Backend` from `base.py`. Map the system's roles onto `Role` in `core/roles.py`, its states onto the state names in `core/model.py`, and its element identity onto `key`.
2. Return `secure` in the states of a password field, so the core never reads it. Set `selectable` where the system offers it.
3. Choose the right values for `Status` in each `Outcome`: `SENT`, `NOT_SENT`, or `MAYBE_SENT` when the system reports an error but the app may have acted.
4. Add a branch for the new `sys.platform` to `load_backend` in `src/axtree_mcp/cli.py`. It is the only place that imports a backend.
5. Add the system's packages to `pyproject.toml` with a platform marker, as the macOS packages have, so other systems still install.
6. Fill in the app tables for the system in `src/axtree_mcp/policy.py` (private apps and apps that run code are listed by macOS bundle id today).
7. Add tests in a folder like `tests/macos`, which skip themselves without the system's permission, and a job for that system in `.github/workflows/ci.yml`.

The word lists, the key rules, the link rules and the wrapper need no change.

## Notes on choices

- A tool the switches rule out is not registered, so the model never sees it.
- A question is built from the live texts of the control, never from text the model wrote.
- Text that comes from an app is made one plain line before it goes into a reply or a question.
- A ring is drawn only after a hit test says the element is the one at its centre, so it never points at another app's window.
- The pointer is a fallback double click only. The server has no hover and no drag.
- The ring around an element, and a blur of the window that holds it, are drawn by a small helper process with click-through windows, so the server never takes focus or intercepts input. The blur uses a public AppKit visual-effect view and is off under Reduce Motion or Reduce Transparency.
- The state of one run (names, last reads, grants) lives in `state.py` and is gone when the server stops.
- The tools return text, so any client that can show a tool result can use them.
