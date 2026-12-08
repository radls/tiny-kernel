# help

## Sub-features

- One line that contains `help echo mem uptime`.

## How to get to it (user POV)

Boot until the prompt `> ` appears. Type `help` and press Enter.

## Driving it with boot_test.py

Sends `help\n` on the serial socket. Passes when the transcript contains `help echo mem uptime`, then waits for the next `> `.

## Gotchas

The check is a substring on one line of serial output. VGA must show the same line because input is echoed and output is mirrored to `0xb8000`.
