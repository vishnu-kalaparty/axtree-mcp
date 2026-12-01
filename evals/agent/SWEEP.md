# Sweep: every action on every control in chrome

Run 2026-12-01 at commit 9cd612d. 24 cases, 1 wrong (false success, stray input, false failure or unclear).

| Control | Action | Reply | Verdict | Detail |
|---|---|---|---|---|
| Name | type | 1. Done: type into Name. Brought Google Chrome to the front. | ok |  |
| Notes | type | 1. Done: type into Notes. | ok |  |
| Email | type | 1. Done: type into Email. | ok |  |
| Count | type | 1. Done: type into Count. | ok |  |
| Find | type | 1. Done: type into Find. | ok |  |
| Comment | type | 1. Done: type into Comment. | ok |  |
| Secret | type | (no element name) | ok | not offered |
| Locked | type | 1. Not sent: the field did not take focus, so no keys were sent. | ok |  |
| Quality | type | 1. Not sent: type goes only into a text field; this is not one. | ok |  |
| Name | set_value | 1. Done: set value Name. | ok |  |
| Notes | set_value | 1. Done: set value Notes. | ok |  |
| Count | set_value | 1. Done: set value Count. | ok |  |
| Month Due | type | 1. May have been sent: type into Month Due. Read again before any retr | unclear | page has {'due': ''} |
| Month Due | set_value | 1. May have been sent: set value Month Due. Read again before any retr | ok |  |
| Quality | set_value | 1. Done: set value Quality. | ok |  |
| Color | set_value | 1. Not sent: a list in a page cannot be set from here: ask the user to | ok |  |
| Wrap | set_value | 1. Not sent: this control takes press, not a value. | ok |  |
| Wrap | press | 1. Done: press Wrap. | ok |  |
| Large | press | 1. Done: press Large. | ok |  |
| Send | press | 1. Done: press Send. | ok |  |
| More | press | 1. Done: press More. | ok |  |
| Details | press | 1. Done: press Details. | ok |  |
| Notes | focus | 1. Done: focus Notes. | ok |  |
| Far | scroll_to | 1. Done: scroll to Far. | ok |  |
