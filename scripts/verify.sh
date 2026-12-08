#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
export PATH="$HOME/.cargo/bin:$PATH"

fail() {
    echo "VERIFY FAIL: $1"
    exit 1
}

agents_lines=$(wc -l < AGENTS.md)
if [ "$agents_lines" -gt 5 ]; then
    fail "AGENTS.md has $agents_lines lines (max 5). Shorten AGENTS.md."
fi
readme_lines=$(wc -l < README.md)
if [ "$readme_lines" -gt 20 ]; then
    fail "README.md has $readme_lines lines (max 20). Shorten README.md."
fi

if ! cargo fmt --check; then
    fail "cargo fmt --check"
fi
if ! cargo clippy -- -D warnings; then
    fail "cargo clippy -- -D warnings"
fi
if ! cargo bootimage; then
    fail "cargo bootimage"
fi

elf="target/x86_64-tiny_kernel/debug/radls-tiny-kernel"
image="target/x86_64-tiny_kernel/debug/bootimage-radls-tiny-kernel.bin"
if [ ! -f "$elf" ]; then
    fail "kernel ELF missing at $elf"
fi
if [ ! -f "$image" ]; then
    fail "boot image missing at $image"
fi

mkdir -p verify-out
pid_file="verify-out/qemu.pid"
cleanup() {
    if [ -f "$pid_file" ]; then
        pid=$(cat "$pid_file" 2>/dev/null || true)
        if [ -n "${pid:-}" ] && kill -0 "$pid" 2>/dev/null; then
            kill "$pid" 2>/dev/null || true
            sleep 0.3
            kill -9 "$pid" 2>/dev/null || true
        fi
    fi
}
trap cleanup EXIT INT TERM

python3 -u scripts/boot_test.py "$elf" "$image"
