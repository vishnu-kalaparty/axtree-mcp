# Token table, tier 1

Measured 2026-11-27 at commit edb2811, on darwin, Python 3.12.11. No model was involved.

Each cell is `characters / estimated tokens`. The estimate is characters / 4 and is an
estimate, not a count from a tokenizer. The screenshot column is the published rule
`ceil(w/28) * ceil(h/28)` on the pixel size, after resizing to fit 1,568 px on the long
side and at most 1,568 patches; it is a rule, not a measurement. Every text cell is the
wrapped reply the model would receive.

| Window | Pixels | Screenshot (rule, tokens) | Raw tree | Outline | Text | After one press |
|---|---|---|---|---|---|---|
| form | 2080x1336 | 1,568 | 1,060 / ~265 | 270 / ~68 | 297 / ~75 | 98 / ~25 |
| sheet | 600x240 | 198 | 230 / ~58 | 77 / ~20 | 91 / ~23 | 683 / ~171 |
| table | 964x826 | 1,050 | 2,117 / ~530 | 322 / ~81 | 338 / ~85 | 104 / ~26 |
| web-article | 1000x1240 | 1,540 | 1,075 / ~269 | 146 / ~37 | 231 / ~58 | 106 / ~27 |
| web-table | 1000x1240 | 1,540 | 5,192 / ~1,298 | 53 / ~14 | 363 / ~91 | n/a |

Windows are slices of the test fixture, read through the real backend. The web
windows are WebKit, not Chromium or Electron. Pixel sizes are the part of the slice
on the window, at the display's scale.

`After one press` is the whole reply of ax_act to one press: the step line, then the
changed outline lines; when the outline did not change but the text did (a counter, a
note), the changed text lines instead, at most 12; and the words "No visible change"
only when neither changed. The sheet's press closes it, so its reply is the whole window
behind it. The web-table window has no press.

## Read time, live

- whole fixture window (native controls, 500-row table, web page): 28 ms median, 26-31 ms
