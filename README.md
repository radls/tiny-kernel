# radls-tiny-kernel

Tiny bootable x86_64 hobby kernel in Rust (`no_std`). BIOS boot via bootloader 0.9 keeps VGA text mode. COM1 mirrors every console byte. Prompt is `> `.

Verify: `./scripts/verify.sh`

Run: `./scripts/run.sh` (QEMU window if `DISPLAY` is set, otherwise `-nographic`). Commands: `help`, `echo`, `mem`, `uptime`.
Full project record: [docs/PROJECT.md](docs/PROJECT.md)
