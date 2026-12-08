# uptime

## Sub-features

- Seconds since boot from PIT ticks.
- Form is `uptime: <sec>.<frac> s (<ticks> ticks)`.
- IRQ0 is programmed for 1_193_182 / 11932 ≈ 99.998 Hz. The shell treats 100 ticks as one second.

## How to get to it (user POV)

At `> `, type `uptime` and press Enter. Run it again after about a second; the value should be larger.

## Driving it with boot_test.py

Sends `uptime\n`, waits for `uptime: \d+\.\d+ s` and the next `> `, sleeps 1.1 s, sends `uptime\n` again, and requires the second parsed seconds value to be greater.

## Gotchas

A stuck `0.00` means IRQ0 is not arriving. The increase check is what proves the timer interrupt, not the wall-clock formatting.
