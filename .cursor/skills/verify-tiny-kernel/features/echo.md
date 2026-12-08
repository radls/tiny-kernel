# echo

## Sub-features

- `echo <text>` prints `<text>` on its own line.

## How to get to it (user POV)

At `> `, type `echo hello radls` and press Enter. The next line is `hello radls`.

## Driving it with boot_test.py

Sends `echo hello radls\n`. Passes when a full serial line equals `hello radls` (`(?m)^hello radls$`).

## Gotchas

The echoed command line is `echo hello radls`, which must not be treated as the result. Only the following output line counts. Backspace edits the line before Enter.
