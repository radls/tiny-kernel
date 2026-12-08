#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
export PATH="$HOME/.cargo/bin:$PATH"
cargo bootimage
img="target/x86_64-tiny_kernel/debug/bootimage-radls-tiny-kernel.bin"
if [ -n "${DISPLAY:-}" ]; then
    exec qemu-system-x86_64 -drive "format=raw,file=$img" -serial stdio -m 128M
else
    exec qemu-system-x86_64 -drive "format=raw,file=$img" -nographic -m 128M
fi
