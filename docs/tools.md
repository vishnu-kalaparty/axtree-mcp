# Tools

The server has five tools. With `--read-only` it has three: `ax_read`, `ax_capture` and `ax_show`, a tool that rings an element on screen and sends no input. `ax_read`, `ax_key` and `ax_capture` take an optional app. Leave it out and the tool uses the app the user used last, other than the app that launched the server.

## ax_read

Reads one app window as text. Start here before acting.

| Argument | Meaning |
|---|---|
| `mode` | `outline` (default), `text`, `menu` or `selection` |
| `app` | An app name or bundle id |
| `find` | Only the lines that hold every one of these words, in any order. The search covers the whole window, text included, and the parts scrolled out of view. |
| `wait` | Seconds to wait first for the window to change, at most 30. It ends when the window has changed and been quiet for a moment, or when the time is up. |

| Mode | What comes back |
|---|---|
| `outline` | What can be acted on, one line each, with a name such as `e12` for `ax_act` |
| `text` | The content as well. A line of page text is cut at 1,000 characters and the reply at about 20,000, with a note of how many lines are left. Every cut ends with an ellipsis. |
| `menu` | The menu bar titles. With `find`, the items of the menus that match, each with a name to press through `ax_act`. |
| `selection` | The selected text of the focused element, at most 4,000 characters |

Reading the same window again gives `unchanged: <app>, <window>`, or only the lines that changed. A read says how many elements were left out for being outside the window and how many were not read because of a limit. Text is wrapped in `<window app="..." title="..." untrusted>`.

Private apps give their name and nothing else. Apps outside `--apps` are refused.

## ax_act

Does something to an element, by the name a read gave it.

| Argument | Meaning |
|---|---|
| `ref` | An element name such as `e12` |
| `action` | One of the actions below |
| `text` | The text for `type` and `set_value`. At most 4,000 characters, with no control characters. |
| `steps` | A list of `ref`, `action` and `text`, at most 12, run in order. They stop at the first step that does not complete. |

Give `ref` and `action`, or `steps`.

| Action | Does |
|---|---|
| `press` | Presses the control through its own action. The pointer does not move. |
| `type` | Types text. A newline goes only into a multi-line field. Use `ax_key` for Return. |
| `focus` | Gives the element keyboard focus |
| `set_value` | Sets the value of the element |
| `scroll_to` | Scrolls the element into view |
| `right_click` | Opens the element's menu. The reply is that menu, read alone. |
| `double_click` | Opens the element through its own open action. With none, it double clicks the centre, in front, if the element at that point is still the one. |
| `show` | Rings the element on screen for about 3 seconds and sends no input. It is never rated and never asks. The window that holds the element blurs behind the ring for about 1.2 seconds, with smooth fades in and out. Other windows and screens are not touched. The ring is drawn only where the user can see the element: if another window covers it, `show` brings its app forward and looks again, and if it is still covered the reply is `Not shown: <label> is not visible on screen.` With Reduce Motion or Reduce Transparency on, there is no blur and the ring alone fades in and out. Neither the ring nor the blur takes a click or a key. |

There is no hover and no drag. The pointer is only a fallback double click, and the element at the point is checked just before the button goes down. A pointer click brings the app to the front first, and the reply says so. Typing in a browser also brings it to the front.

`type` goes only into a text field. A press, `set_value` or `double_click` on a control whose texts say send, delete, install and the like asks the user. One whose texts say pay, buy or place order is refused. A press inside a dialog is rated with the dialog's text. After text was typed into a web page, the next press in that window asks once. A refusal for a payment or a password field, or a press that could not be asked, rings the control and says so. If another window covers the control, nothing is brought forward and nothing is drawn, and the reply ends with `It is behind other windows.`

## ax_key

Presses a key or shortcut, such as `cmd+s`, in the app named by `app`, or else the app the user used last. It takes `combo` and an optional `app`. The rules go by key code:

| Key | Rule |
|---|---|
| Return or Enter with a modifier, Cmd+Delete, Ctrl+J, Ctrl+M | asks |
| Cmd+V | asks every time, and the question says the clipboard cannot be seen |
| A bare Return | in a field, asks unless it is a search field or a new line in a plain multi-line field. On a control, rates its texts. With a focus that cannot be read, asks. Inside a page after typing, asks. |
| A bare Delete or Backspace | routine in a field, asks anywhere else |
| One printable key | asks unless a field has focus |
| A shortcut that a menu item uses | rated by that item's title |
| Return, Enter or Space inside a dialog | also rated by the dialog's words, because the dialog's default button takes the key |
| Return in an address bar that holds a `file:` or other address `ax_open` refuses | not sent |

Keys that type text are refused in a password, card or code field, and a payment control in focus refuses Return. Before any key goes out, the focused element must be the target.

## ax_capture

Returns a PNG of one app window, for a canvas, a chart, a picture or a window that `ax_read` could not read. It takes one argument, `app`. The user is asked each time, unless the server runs with `--confirm none`. The picture is of the window the question named, and nothing is taken when that window is not on screen. On macOS it needs the Screen Recording permission, which belongs to the app that launched the server.

## ax_open

Opens an app by name or a web address, then reads it. It takes `target` and a flag, `web`. Only `http` and `https` addresses open. When an address's main name matches an installed app, compared in lower case with spaces removed (app.slack.com and slack.com match Slack, notion.so matches Notion), the address opens in that app and the reply says the installed app was used. A browser is never chosen. `web` opens the site in the browser anyway. The policy applies to the app exactly as it does to opening it by name. An app name must be a bare name that matches an installed app. A private app, an app outside `--apps` and an app that is not allowed is refused before it starts. Opening an app by name does not ask. An address asks the user first, because no page is in front to compare it with, so any address counts as leaving for another site. The question gives the reason and shows the full address. These addresses ask for a reason of their own:

- one that carries a query or a fragment
- one with a path longer than 60 characters, or a segment that looks encoded
- one that points at this computer or a private network

With `--confirm none` nothing is asked.

## The read ladder

Use the cheapest step that answers the question.

| Step | Call | Size |
|---|---|---|
| 1 | A repeat read of a window already seen | `unchanged`, or the changed lines only |
| 2 | `ax_read` with `find` | The matching lines |
| 3 | `ax_read` with `mode` `outline` | About 300 tokens, by the tool description |
| 4 | `ax_read` with `mode` `text` | About 1,000 tokens, by the tool description |
| 5 | `ax_capture` | An image of the window. The user is asked each time, unless `--confirm none`. |

`evals/README.md` says how sizes are measured, and `evals/tokens/RESULTS.md` holds the numbers.

## Outcome words

Every reply to an action starts with one of five words.

| Word | Meaning |
|---|---|
| `Done` | The action was sent |
| `Not sent` | The action was stopped before it reached the app. The reply says why. |
| `May have been sent` | The system reported an error, but the app may have acted. Read again before any retry. The server never repeats a press. |
| `Refused` | A rule forbids it: a payment, a password, card or code field, a private app, an app that runs code, or an app outside `--apps` |
| `Not done` | It did not happen for another reason: the user declined, the question was closed without an answer (the control is ringed on screen), the control changed while the user decided, the client cannot show the question, or the name is unknown or gone |

In `ax_act` each step is numbered, as in `1. Done: press Send.`. After a step that was sent, the reply ends with the lines that changed, or `No visible change.`.

## Switches

Set when the server starts. The model cannot change them.

| Switch | Effect |
|---|---|
| `--read-only` | Registers `ax_read`, `ax_capture` and `ax_show` only. Nothing that acts. |
| `--confirm risky\|all\|none` | `risky` (default) asks before risky actions. `all` asks before every action. `none` never asks. Payments, password fields and apps that run code are still refused. |
| `--apps` | Only these apps, by name or bundle id, comma separated |
| `--private` | More private apps, by name or bundle id. Can be repeated. |
| `--allow-terminals` | Lets actions run in apps that run code: terminals, script tools and editors with a terminal. Reading them is always allowed. |
| `--no-capture` | Does not register `ax_capture` |
| `--no-browser-wake` | Never turns on the accessibility mode of a browser or Electron app |
| `--quiet-when-running` | A bundle id. While that app runs, the app that launched the server comes forward 20 seconds after a question starts. |
