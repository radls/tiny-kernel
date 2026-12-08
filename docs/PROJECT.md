# radls-tiny-kernel: project record

Public repo: https://github.com/radls/tiny-kernel (main at 9e30dd1). License: MIT, `Copyright (c) 2026 Richard de los Santos` (see `LICENSE`).

Sources for this document: the code in this repo, real command output from `./scripts/verify.sh`, and QA reports (round 1 on 57ec550, round 2 on 9e30dd1).

## Goal and scope

A tiny bootable x86_64 hobby kernel written in Rust (`#![no_std]`, `#![no_main]`). It:
- boots in QEMU under BIOS;
- prints to the VGA text screen and mirrors the same bytes to serial COM1;
- runs a minimal shell with the commands `help`, `echo`, `mem` and `uptime`.

Out of scope: networking and GUI. The project stops at a working boot plus the shell.

## Architecture

### Boot path
- The bootloader is the `bootloader` crate 0.9.35 together with `bootimage` 0.10.5. `bootimage` builds a BIOS-bootable disk image that keeps VGA text mode. bootloader 0.11 would set up a pixel framebuffer instead, so it is not used.
- The kernel is built for the custom target `x86_64-tiny_kernel.json`:
  - llvm target `x86_64-unknown-none`, panic strategy abort, red zone disabled;
  - `-mmx,-sse,+soft-float`, code model `kernel`, linked with rust-lld.
- `.cargo/config.toml` turns on `build-std = ["core", "compiler_builtins", "alloc"]` and `json-target-spec`, and sets `runner = "bootimage runner"`.
- The entry point is `bootloader::entry_point!(kernel_main)` in `src/main.rs`. `kernel_main` receives `&'static BootInfo` and runs these steps in order:
  1. `serial::init()`
  2. `vga::init()`
  3. `memory::init(boot_info)`
  4. `interrupts::init()`
  5. print `radls tiny kernel v0.1.0` (the version comes from `Cargo.toml`)
  6. `shell::run()`

### Console: VGA text and serial mirror
- `src/console.rs` defines the `print!` and `println!` macros. They write to a `Dual` writer that sends every string to both the VGA writer and the COM1 serial port.
- VGA (`src/vga.rs`):
  - text buffer at `0xb8000`, 80x25, color attribute `0x0f` (white on black);
  - handles `\n`, `\r` and backspace 0x08, wraps long lines, scrolls at the bottom row, and moves the hardware cursor.
- Serial (`src/serial.rs`): COM1 at port `0x3F8`, via the `uart_16550` crate. `try_recv()` polls for received bytes with interrupts disabled.
- The panic handler (`src/main.rs`) calls `console::panic_print`. That prints `KERNEL PANIC: <info>` to both VGA and serial, force-unlocking the console locks if needed. It then disables interrupts and loops on `hlt`.

### GDT, TSS and IDT (`src/gdt.rs`, `src/interrupts.rs`)
- The GDT holds a kernel code segment and a TSS segment.
- The TSS provides one interrupt stack: IST slot 0, a 5 x 4096 = 20 KiB stack (`STACK_SIZE = 4096 * 5`).
- The IDT installs these handlers:
  - breakpoint (`EXCEPTION: BREAKPOINT`);
  - double fault, which runs on the IST stack and calls `panic!("EXCEPTION: DOUBLE FAULT\n{stack_frame:#?}")`;
  - IRQ0 timer (vector 32);
  - IRQ1 keyboard (vector 33).
- The chained PICs use offsets 32 and 40. The masks are `0xF8` and `0xFF`: IRQ0, IRQ1 and the cascade are unmasked, and COM1's IRQ4 is masked, so serial input is polled.
- There are no page-fault or general-protection handlers, so those exceptions escalate (see Known limits).

### PIT timer
- PIT channel 0 runs in mode 3 with divisor 11932 (`PIT_DIVISOR`). That gives 1,193,182 / 11932 ≈ 99.998 Hz.
- The IRQ0 handler increments an `AtomicU64` tick counter.
- `uptime` treats 100 ticks as 1 second.

### PS/2 keyboard
- The IRQ1 handler reads port `0x60` and pushes the scancode into a 256-byte ring buffer (`QUEUE_LEN = 256`). When the buffer is full it drops the new byte.
- `src/shell.rs` decodes scancode set 1 with the US-104 layout using the `pc-keyboard` crate, and ignores control keys (`HandleControl::Ignore`).
- Only ASCII characters and Backspace are accepted.

### Double-fault IST stack (writable `.bss`)
- `DOUBLE_FAULT_STACK` is wrapped in `SyncUnsafeCell<T>(UnsafeCell<T>)`, a private wrapper with a SAFETY note.
- Why: a plain immutable static lands in read-only `.rodata`. bootloader 0.9 maps that read-only (CR0.WP is set), so the CPU's exception-frame push on the IST stack would fault again and the handler would never print.
- The symbol is now `b` (`.bss`): `000000000022c610 0000000000005000 b radls_tiny_kernel::gdt::DOUBLE_FAULT_STACK` (llvm-nm). QA's page-table walk in round 2 shows RW=1 on the IST stack pages, with TSS IST1 = 0x231610 = stack top.

### Memory regions
- There is no heap and no frame allocator yet.
- `src/memory.rs` sums the `Usable` regions of the bootloader memory map (total bytes and region count).
- `mem` reports those totals. With QEMU `-m 128M` the output is `mem: usable 125 MiB (2 regions)`.
- Kernel sections (objdump -h, debug build at 9e30dd1):

| Section | Size (hex) | Virtual address |
|---|---|---|
| `.rodata` | 0x86b8 | 0x200158 |
| `.text` | 0x20cd6 | 0x209810 |
| `.data` | 0x1112 | 0x22b4f0 |
| `.bss` | 0x5148 | 0x22c610 |

The rest of the ELF is debug info and `.comment`.

## Shell

The prompt is exactly `> `.

Input can come from serial COM1 (polled) or the PS/2 keyboard. The idle loop runs `hlt` when no input arrived. Line editing:
- Enter is `\n` or `\r`.
- Backspace is 0x08 or 0x7f.
- Printable bytes are 0x20–0x7e.
- The line buffer holds at most 128 bytes (`LINE_MAX`).

Commands, with real serial output from `./scripts/verify.sh`:

| Command | Output |
|---|---|
| `help` | `help echo mem uptime` |
| `echo hello radls` | `hello radls` (arguments unchanged; empty arguments print a blank line) |
| `mem` | `mem: usable 125 MiB (2 regions)` |
| `uptime` | `uptime: <secs>.<cc> s (<ticks> ticks)`, for example `uptime: 0.13 s (13 ticks)` |
| anything else (for example `foo`) | `unknown command: foo` |

An empty line or a line of spaces just prints a fresh prompt. Commands are case-sensitive: `HELP` gives `unknown command: HELP`.

Full verify transcript:
```
radls tiny kernel v0.1.0
> help
help echo mem uptime
> echo hello radls
hello radls
> mem
mem: usable 125 MiB (2 regions)
> uptime
uptime: 0.13 s (13 ticks)
> uptime
uptime: 1.26 s (126 ticks)
> 
```

## Build and run

Requirements:
- rustup. The toolchain is pinned in `rust-toolchain.toml` to `nightly-2026-12-07`, which is rustc 1.102.0-nightly (d25cb0721 2026-12-06). Its components are rust-src, llvm-tools-preview, rustfmt and clippy, and rustup installs them automatically.
- `bootimage` 0.10.5: `cargo install bootimage`
- `qemu-system-x86_64` (tested with 10.0.13)
- python3
- ImageMagick `convert`

Commands:
```
cargo bootimage          # builds target/x86_64-tiny_kernel/debug/bootimage-radls-tiny-kernel.bin
./scripts/run.sh         # QEMU window if DISPLAY is set, otherwise -nographic; serial on stdio
./scripts/verify.sh      # the single gate
```

## Sizes (debug build, at 9e30dd1)
Measured with `stat` and recorded in `verify-out/summary.txt`:
- Kernel ELF `target/x86_64-tiny_kernel/debug/radls-tiny-kernel`: **1,786,416 bytes**. It includes debug sections, and the size varies slightly with the source path length.
- Bootable image `target/x86_64-tiny_kernel/debug/bootimage-radls-tiny-kernel.bin`: **358,912 bytes**.

For comparison, at 57ec550 the kernel was 1,805,464 B and the image 378,880 B, built with the unpinned rolling nightly.

## Verify gate: `./scripts/verify.sh`

1. Prose limits: `AGENTS.md` must be 5 lines or fewer and `README.md` 20 lines or fewer.
2. `cargo fmt --check`, then `cargo clippy -- -D warnings`.
3. `cargo bootimage`. It then checks that the kernel ELF and the boot image exist.
4. `scripts/boot_test.py <elf> <image>` boots headless QEMU:
   - flags: `-display none`, `-serial unix:…`, `-monitor unix:…`, `-no-reboot`, `-m 128M`;
   - timeouts: 10 s per step, 60 s total;
   - it kills only the QEMU process it started.
5. The driver waits for the `> ` prompt, then drives the shell over serial:
   - `help`: the output contains `help echo mem uptime`.
   - `echo hello radls`: a line that is exactly `hello radls`.
   - `mem`: matches `mem: usable (\d+) MiB`, and the value is greater than 64.
   - `uptime` twice, about 1.1 s apart: matches `uptime: (\d+\.\d+) s`, and the second value is greater than the first. This proves the timer IRQ works.
6. Panic and timeout: any serial text containing `KERNEL PANIC` or `panicked` fails the run. The failure label is `kernel panic` if such text is present, otherwise `timeout`. QEMU exiting early also fails the run.
7. VGA check:
   - the monitor takes a `screendump` to `verify-out/screen.ppm`, which is converted to `screen.png` and must not be blank;
   - the monitor dumps VGA memory (`xp /4000bx 0xb8000`) to `vga.txt`, which must contain the banner, the typed commands and their outputs.
8. Output: it writes `verify-out/serial.log` and `verify-out/summary.txt` (per-check PASS/FAIL, sizes, image path, git sha), then prints `VERIFY PASS`, or `VERIFY FAIL: <reason>` with exit 1.

This is the only test suite. `.cursor/skills/verify-tiny-kernel/` describes how to use it.

## QA history

- **57ec550** (initial): boots, VGA + serial, shell with `help`, `echo`, `mem` and `uptime`, and the verify gate.
- **QA round 1 on 57ec550: PASS.** Its notes:
  1. The double-fault handler could not run: the IST stack was a read-only `.rodata` static (RW=0 in the page-table walk). In a stack-overflow test QEMU logged `#PF` -> `#NP` -> `#DF` -> `#PF`, with no panic output, and the shell died (triple fault).
  2. The nightly toolchain was not pinned to a date.
  3. On a panic, verify reported "timeout after command …".
  4. There was no LICENSE file.
  5. Test-only: `boot_test.py` rewrites `verify-out/monitor.log` on every monitor command, so it keeps only the last one. `git_sha` in `summary.txt` is `unknown` when the gate runs from a tarball (no `.git`).
- **Fixes in 9e30dd1** (4 files, +44/−7):
  - the IST stack moved to writable `.bss` via `UnsafeCell`;
  - an MIT LICENSE was added;
  - the toolchain was pinned to `nightly-2026-12-07`;
  - verify labels a panic as "kernel panic".
- **QA round 2 on 9e30dd1: PASS.**
  - All 4 fixes hold. The IST stack is in `.bss` with RW=1, and QA's own overflow test printed `EXCEPTION: DOUBLE FAULT`.
  - No leftover test command: `df` gives `unknown command: df`.
  - The edge cases from round 1 still pass.
  - Non-blocking note: `SyncUnsafeCell<T>` is `Sync` for every `T`. It is private and used only for the IST stack, so it is fine as is.
  - Evidence note: Build's evidence `summary.txt` for 9e30dd1 still said `git_sha: 57ec550…`, because that run was made before the commit. `verify-out/` is gitignored and not in the repo.

## Known limits
- No heap, frame allocator or page-table management. `mem` only reports totals.
- There are no page-fault or general-protection handlers. Such exceptions escalate to a double fault, which the handler prints before halting.
- The COM1 receive IRQ is masked, so serial input is polled in the shell loop. The 256-byte scancode queue drops new bytes when full.
- The keyboard uses scancode set 1 and the US layout, and only ASCII plus Backspace. Control keys are ignored.
- `uptime` assumes 100 ticks per second (the real rate is ≈ 99.998 Hz).
- Only the debug profile is built and measured. The nightly is pinned by date, but bootloader 0.9 is an old release.
- Test-only: `monitor.log` keeps only the last monitor command, and `git_sha` is `unknown` in tarball builds.

## Primitive OS plan
The full plan, with the goal and acceptance test for each layer, is in [`PLAN.md`](../PLAN.md). Build order and estimates:

| # | Layer | Effort (rough guess) | Grok tokens (rough guess) | Actual |
|---|---|---|---|
| 1 | Heap, frame allocator, paging | 6 h | ~400k | TBD |
| 2 | Display driver cleanup | 3 h | ~200k | TBD |
| 3 | Keyboard hardening | 3 h | ~180k | TBD |
| 4 | Filesystem (RAM disk, then on-disk) | 10 h | ~700k | TBD |
| 5 | Scheduling and user mode | 12 h | ~900k | TBD |
| 6 | Basic GUI (later) | 16 h | ~1.2M | TBD |

**These estimates are rough guesses. Replace each with the actual effort and tokens after that step is done.** Nothing past the kernel gets built without Richard's OK.
