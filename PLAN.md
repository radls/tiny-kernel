# Plan: primitive OS on radls-tiny-kernel

Today: bootloader 0.9.35 + bootimage, BIOS, long mode, VGA text at 0xb8000 mirrored to COM1, IDT (breakpoint, double fault IST, PIT ~99.998 Hz, PS/2), shell `> `.

## 1. Heap, frames, paging
Goal: a kernel heap and a physical frame allocator over Usable memory-map regions, plus map/unmap of 4 KiB pages.
Acceptance: `verify.sh` keeps `mem`, and `alloc 4096` prints `alloc: ok 4096` after a write/read of the block.
Effort: 6 h. Tokens: ~400k.

## 2. Display driver cleanup
Goal: one console trait. VGA text backend stays default; serial mirror stays. A framebuffer backend comes later, still text.
Acceptance: existing shell checks stay green, and VGA 0xb8000 still contains the serial session (`help`, `echo`, `mem`, `uptime`).
Effort: 3 h. Tokens: ~200k.

## 3. Keyboard hardening
Goal: scancode set 1 with modifiers, key-up ignored, overflow drops counted, no stuck shift.
Acceptance: `boot_test.py` sends `echo helX\x08lo` and requires a line `hello`.
Effort: 3 h. Tokens: ~180k.

## 4. Filesystem
Goal: RAM-disk create/read/write/list, then a small on-disk FS via ATA PIO or virtio-blk.
Acceptance: `write note hello`, `read note` prints `hello`. On-disk stage: the file survives a second boot.
Effort: 10 h. Tokens: ~700k.

## 5. Scheduling and user mode
Goal: cooperative yield, then preemptive switch on PIT ticks, then ring 3 with a write syscall.
Acceptance: `tasks` shows two task ids that each logged a tick. `user` prints `hello from user` from ring 3 and returns.
Effort: 12 h. Tokens: ~900k.

## 6. Basic GUI later
Goal: pixel framebuffer, bitmap font, mouse cursor, one window. VGA text boot stays the default gate.
Acceptance: separate optional screenshot check for a window title. `./scripts/verify.sh` stays the text-mode gate.
Effort: 16 h. Tokens: ~1.2M.
