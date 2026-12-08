---
name: verify-tiny-kernel
description: >-
  Verify radls-tiny-kernel, the tiny bootable x86_64 hobby kernel, through its
  serial COM1 and QEMU surface: BIOS-boot the image, drive the `> ` shell, and
  check the VGA text screen. Use when changing the kernel, shell, interrupts,
  boot path, scripts/verify.sh, or scripts/boot_test.py.
---

# Verify radls-tiny-kernel

The gate is `./scripts/verify.sh`. It must print `VERIFY PASS`. The shell prompt is exactly `> `.

## Launch

From the repo root:

```
export PATH="$HOME/.cargo/bin:$PATH"
./scripts/verify.sh
```

Interactive boot (window if `DISPLAY` is set, otherwise `-nographic`):

```
./scripts/run.sh
```

Headless QEMU, same shape as the gate (`scripts/boot_test.py` starts this):

```
qemu-system-x86_64 -drive format=raw,file=target/x86_64-tiny_kernel/debug/bootimage-radls-tiny-kernel.bin -display none -serial unix:verify-out/serial.sock,server -monitor unix:verify-out/monitor.sock,server,nowait -no-reboot -m 128M
```

## Doctor

```
qemu-system-x86_64 --version
test -f target/x86_64-tiny_kernel/debug/bootimage-radls-tiny-kernel.bin && sha256sum target/x86_64-tiny_kernel/debug/bootimage-radls-tiny-kernel.bin
```

The image path is the one `scripts/verify.sh` passes to `scripts/boot_test.py`. If it is missing, `cargo bootimage` has not produced a disk yet.

## Drive

`scripts/boot_test.py` connects to the serial socket, waits for `> `, then sends one line at a time and waits for the next `> `:

- `help` must contain `help echo mem uptime`
- `echo hello radls` must produce a line `hello radls`
- `mem` must match `mem: usable <MiB> MiB` with MiB > 64
- `uptime` twice, about 1 s apart, must match `uptime: <seconds> s` and the second value must be larger

Input is echoed to VGA. Backspace is `\x08` or `\x7f`. Enter is `\n` or `\r`.

## Evidence

- `verify-out/serial.log` — full COM1 transcript
- `verify-out/summary.txt` — PASS/FAIL per check, kernel ELF bytes, image bytes, image path, git sha
- `verify-out/screen.ppm` — QEMU monitor `screendump`, converted to `verify-out/screen.png`
- `verify-out/vga.txt` — text decoded from physical `0xb8000`

## Cleanup

`scripts/verify.sh` traps EXIT and kills only the QEMU pid in `verify-out/qemu.pid`. `boot_test.py` also terminates that same pid in `finally`. Do not `pkill qemu`.

## Helpers

- `scripts/verify.sh` — fmt, clippy `-D warnings`, `cargo bootimage`, then `boot_test.py`. Also fails if `AGENTS.md` exceeds 5 lines or `README.md` exceeds 20.
- `scripts/boot_test.py` — stdlib serial driver and VGA check.
- `scripts/run.sh` — rebuild and open an interactive QEMU.
