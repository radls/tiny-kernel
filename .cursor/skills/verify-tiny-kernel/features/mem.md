# mem

## Sub-features

- Prints total usable physical memory from the bootloader memory map.
- Form is `mem: usable <MiB> MiB (<N> regions)`.

## How to get to it (user POV)

At `> `, type `mem` and press Enter.

## Driving it with boot_test.py

Sends `mem\n`. Passes when the transcript matches `mem: usable \d+ MiB` and the MiB value is greater than 64 under QEMU `-m 128M`.

## Gotchas

Only `MemoryRegionType::Usable` regions count. Kernel, bootloader, and reserved regions are excluded, so the number is below 128 and must still be above 64.
