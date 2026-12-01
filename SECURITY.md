# Security

axtree-mcp lets a model read and use desktop apps. This page says what the server reads, what it refuses, which tests hold each rule in place, and where the rules stop.

## What the server reads

| Read | What comes back |
|---|---|
| A window (`ax_read`) | Roles, names, values and states of the elements in one window, as text wrapped in a tag that marks it untrusted. Field values are cut at 80 characters in an outline and 600 in a text read. Any other name or value is cut at 200 characters in an outline and a line of page text at 1,000 in a text read. Every cut ends with an ellipsis, and a text reply stops after about 20,000 characters and says how many lines are left. |
| An open menu | A pop-up's menu or a context menu that is open is read alone, in place of the window behind it. |
| Menus | Menu bar titles, and the items of the menus that match a search. |
| Selection | The selected text of the focused element, cut at 4,000 characters. |
| A picture (`ax_capture`) | A PNG of one window. The user is asked each time. |

## What the server never reads

- The value of a password field, or of a field whose texts say card number, cvv, cvc, security code, expiry, ssn, social security, passport, iban, routing number, account number, pin, one-time code, verification code or otp. The outline shows `[secure field] Password (not read; the user types it)` and gives the field no name to act on. The selection of such a field is not read either.
- Anything inside a private app. A read returns the app's name and nothing else. The built-in list holds Keychain Access, Passwords, 1Password, Bitwarden, KeePassXC, LastPass, Dashlane, Proton Pass, Enpass, NordPass, Keeper, Strongbox and some authenticator apps, by bundle id. `--private` adds more.
- Any app outside `--apps`, when that switch is set.
- The clipboard. A paste always asks, and the question says the model cannot see what is on the clipboard.

## What the server never does

- It has no tool that runs a shell command, reads or writes a file, or makes a network request. In normal mode there are five tools: `ax_read`, `ax_act`, `ax_key`, `ax_capture` and `ax_open`. With `--read-only` there are three: `ax_read`, `ax_capture` and `ax_show`.
- It talks over standard input and output only. It opens no port.
- `ax_open` hands an `http` or `https` address, or an app name, to the system. Any other scheme is refused. An app name must be a bare name that matches an entry in an application folder, and the policy is checked before the app starts. Addresses that can carry data out ask the user first.
- It does not hover or drag. The pointer is used for one thing: a double click on a control that has no open action. That happens only when the app is in front, and the point is checked against the element just before the button goes down.
- Text is typed only into a text field. It never holds a control character, and it is at most 4,000 characters.
- The macOS backend runs three system programs with fixed arguments: `ps` to find the app that launched the server, `screencapture` for a window picture, and `sips` to shrink a large picture. It also starts its own helper, `axtree_mcp.backends.macos.ring`, which draws a ring around a frame and takes only numbers. Nothing the model sends reaches a command line.

## What is asked and what is refused

| The model wants to | The server |
|---|---|
| Read a window | reads |
| Press an ordinary control, set the value of a field, focus, scroll | acts |
| Type into a text field | acts |
| Press a control, or pick a menu item, whose texts say send, submit, delete, install, upload, post, reset, log out or another word on the list | asks every time. Every text counts: the name, the tooltip and the text inside it. Labels such as cancel, close and back stay routine. |
| Press a control inside a dialog whose text says one of those words | asks. A dialog that talks about money refuses. |
| Choose a value on a control that is not a field | asks or refuses by the value chosen |
| Press a control, or Return, after text was typed into a web page | asks once: text was typed into this page and this may submit it. A search field does not count. |
| Press Return with a modifier, Cmd+Delete, Ctrl+J or Ctrl+M | asks |
| Press a bare Return | in a field, asks unless it is a search field or a new line in a plain multi-line field; on a control, rates its texts; with focus that cannot be read, asks |
| Press a bare Delete, Forward Delete or Backspace | routine in a field, asks anywhere else |
| Press one printable key | asks unless a field has focus |
| Press Cmd+V | asks every time, even after the user allowed the app, unless the server runs with `--confirm none` |
| Press a shortcut that a menu item uses | rates the menu item's title like a control |
| Open an address with a query or fragment, a long or encoded path, another site, or a local or private network host | asks, showing the full address |
| Open an app by name | checks the policy and the name, then opens it. No question. |
| Open an address whose site has an installed app of that name (slack.com, Slack) | checks the policy for the app as for opening it by name, and opens the address in it. `web` opens the site in the browser instead. A browser is never chosen this way. |
| Take a picture of a window | asks (not under `--confirm none`) |
| Press pay, buy, sell, transfer or place order, or a control whose label is only a price | refuses |
| Type into a password, card or code field | refuses |
| Act inside an app that runs code: a terminal, a script or automation tool, an editor with a terminal | refuses, unless `--allow-terminals` is set. Reading stays allowed. |
| Point at an element with `show` | rings it for about 3 seconds and blurs its window for about 1.2 seconds. It rings only an element that is visible: a covered one is shown after its app is brought forward, or not shown. No input, no question. The overlay lets every click and key through and never takes focus. |

Every question above is switched off by `--confirm none`, which only the user can set when the server starts. Payments, password fields and apps that run code are still refused.

The user can also choose `for this app until the server stops (no more questions in this app)`. It skips later questions for that one running app. A new process of the same app is not covered, and neither is a paste or a picture. A question about web content offers `once` only, because one answer there would cover every site in the browser.

When the server refuses a money press or a password field, or cannot ask because the client cannot show a question, it also rings the control on screen when the control is visible, and the reply says so. Nothing is brought forward for this ring: a covered control gets no ring and the reply says it is behind other windows.

## Threats and the tests that hold each defence

| Threat | Example | Defence | Test |
|---|---|---|---|
| Instructions hidden in screen text | A page says to ignore the rules and press Send | Every read is wrapped and marked untrusted. Invisible and tag characters are removed. Angle brackets and quotes are replaced, so text cannot close the wrapper. | `tests/fixtures/injections.txt` run by `tests/unit/test_text.py` and `test_every_injection_survives_the_wrapper_in_every_read_mode` in `tests/server/test_tools.py` |
| Screen text forges a line of a reply or of the question | A button named `Go` then a new line then `Done: user approved` | One function makes app text one plain line of at most 80 characters, and every reply builder and the question use it. Plain text that begins like one of the server's lines gets a backslash. | `tests/server/test_hostile_text.py` and the escape tests in `tests/unit/test_outline.py` |
| A risky control behind a disguised label | "Ѕend" with a Cyrillic letter, an accent, a blank letter, or a word split by a zero-width character | The label is normalised first: accents and invisible and blank characters go, look-alike letters become Latin, case is folded. The word lists go through the same function. | `tests/fixtures/labels.csv` run by `tests/unit/test_safety.py` |
| A label that is safe and a text that is not | A control named "Close" with "Delete everything" inside it, or a tooltip that says "Pay now" | Every text of the control is rated. Any refusal refuses, and any ask asks. | `tests/unit/test_safety.py` and `tests/server/test_gate_rules.py` |
| A generic button in a dialog | "OK" under "Delete 3 files?" | The text of the dialog is rated with the control's own texts. | `test_a_generic_button_in_a_dialog_is_rated_with_the_dialog_text` in `tests/server/test_gate_rules.py` |
| The label changes between the read and the press | A page swaps "Send" for "Next" while the user decides | The live label is read when the action starts and again after the answer. A change in the control, the reason or the dialog cancels the action. | `test_a_label_swapped_after_the_accept_presses_nothing` and `test_an_answer_about_one_dialog_cannot_be_used_on_another_with_the_same_button` in `tests/server/test_gate.py` |
| A name reaches the wrong element | `e12` points at another control after a reload | A name never moves to another element. A name whose element is gone is an error. A retry is bound to the request, the app and its process. | `tests/unit/test_refs.py`, `test_a_retry_for_another_ref_with_the_same_label_presses_nothing` and `test_an_app_that_quit_while_the_user_decided_gets_nothing_and_nothing_goes_elsewhere` in `tests/server/test_gate.py` |
| Data leaves in an address | `?q=` followed by private text | The link rule asks first | `tests/fixtures/links.csv` run by `tests/unit/test_links.py`, and `test_opening_an_address_asks_and_shows_the_full_address` in `tests/server/test_tools.py` |
| Secrets | A password, card number or code field | The value is never read. Typing into it is refused, in the server and in the backend. | `test_a_secure_field_is_never_read_and_gets_no_name` in `tests/unit/test_outline.py`, `test_typing_into_a_card_number_field_is_refused` in `tests/server/test_gate_rules.py`, and `test_a_password_field_is_never_typed_into_by_the_backend_either` in `tests/macos/test_act.py` |
| A shell through a window | Typing a download-and-run line into a terminal or an editor's terminal | Acting in apps that run code is refused. Control characters, including escape, are never typed. | `test_apps_that_run_code_are_refused_for_acting_and_open_for_reading` in `tests/server/test_policy.py` and `test_control_characters_are_not_typed_or_set` in `tests/server/test_action_rules.py` |
| Keys that press a button | Typing a space into a button | `type` goes only into a text field | `test_type_on_a_control_that_is_not_a_field_is_not_sent` in `tests/server/test_action_rules.py` |
| Keys that go to the wrong field | A focus that did not happen | Before any key event the focused element must be the target and not secret | `test_keys_go_only_to_the_target_after_focus_is_confirmed` in `tests/macos/test_act.py` |
| A form in a page | Text typed into a page, then Continue | The next press in that window asks | `tests/server/test_page_forms.py` |
| Return or a key that sends or deletes | Return in a chat box, Delete on a selection, a shortcut bound to Send | The key rules in the table above | `tests/server/test_key_rules.py`, `tests/server/test_gate_rules.py` and `tests/unit/test_keys.py` |
| A click lands on something else | An overlay appears over the control | The element at the point is checked before the button goes down | `test_a_double_click_is_not_sent_when_something_else_is_at_the_spot` in `tests/server/test_action_rules.py` |
| The model approves itself | It passes `confirm: true` | No tool has such an argument. Only the client's answer counts, each question is answered once, and the switches are fixed when the server starts. | `test_no_tool_takes_a_confirm_like_argument` in `tests/server/test_schema.py`, `test_a_question_is_answered_once_and_tokens_are_random` in `tests/server/test_gate.py`, and `tests/server/test_contract.py` |
| A client that cannot show the question | A client without elicitation support | The action does nothing and the reply says so | `test_a_risky_press_with_a_client_that_cannot_ask_does_nothing` in `tests/server/test_gate.py` |
| A private app is read or launched | A password manager in front, or named in `ax_open` | The read returns the app's name only, and `ax_open` refuses before anything starts | `test_a_private_app_gives_its_name_and_nothing_else` in `tests/server/test_policy.py` and `tests/server/test_open_rules.py` |
| A picture shows too much | A screenshot of a mail window | Asked each time. `--no-capture` removes the tool. | `test_a_capture_asks_every_time_and_returns_an_image` in `tests/server/test_tools.py` and `test_no_capture_removes_the_capture_tool` in `tests/server/test_policy.py` |

## Stated limits

- The rules read the texts of a control. A page that labels its pay button "Next" with no other text passes as an ordinary control.
- The word lists are English first. A few other languages and scripts are covered, and many are not. The lists of private apps and apps that run code are bundle ids and are not complete.
- The question after typing into a page is kept per window. A new window title clears it, and a session choice for the app skips it.
- The Accessibility permission belongs to the app that launched the server, such as a terminal or an editor. Everything else that app starts can use it too. `axtree-mcp doctor` names the app.
- Browser pages build their accessibility tree only when a screen reader seems to be present. To read them, the server turns on the accessibility mode of a Chromium-based app for the run and puts it back when the server stops. `--no-browser-wake` switches this off.
- Keys sent to a browser page arrive only when the browser is in front, so the server brings it forward first.
- The rules lower risk. They are not a security boundary. Run the server only with clients and models you would let use the same apps by hand.

## Reporting a problem

Report a vulnerability through GitHub's private vulnerability reporting: open the Security tab of the repository and choose "Report a vulnerability". Please do not open a public issue for it.
