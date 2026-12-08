#!/usr/bin/env python3
"""Boot the kernel in QEMU and drive the serial shell."""

import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERIFY_OUT = ROOT / "verify-out"
PER_STEP_S = 10
TOTAL_S = 60
PROMPT = "> "


class Fail(Exception):
    pass


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: boot_test.py <elf> <image>", file=sys.stderr)
        return 2
    elf = Path(sys.argv[1])
    image = Path(sys.argv[2])
    if not elf.is_file():
        print(f"VERIFY FAIL: kernel ELF missing: {elf}")
        return 1
    if not image.is_file():
        print(f"VERIFY FAIL: boot image missing: {image}")
        return 1

    VERIFY_OUT.mkdir(parents=True, exist_ok=True)
    for stale in (
        "serial.sock",
        "monitor.sock",
        "serial.log",
        "summary.txt",
        "screen.ppm",
        "screen.png",
        "qemu.pid",
        "qemu.log",
        "monitor.log",
    ):
        path = VERIFY_OUT / stale
        if path.exists():
            path.unlink()

    serial_sock = VERIFY_OUT / "serial.sock"
    monitor_sock = VERIFY_OUT / "monitor.sock"
    ppm = VERIFY_OUT / "screen.ppm"
    png = VERIFY_OUT / "screen.png"
    qemu_log = VERIFY_OUT / "qemu.log"
    pid_file = VERIFY_OUT / "qemu.pid"

    checks = {
        "help": "FAIL",
        "echo": "FAIL",
        "mem": "FAIL",
        "uptime": "FAIL",
        "vga": "FAIL",
        "no_panic": "FAIL",
    }
    transcript = bytearray()
    reason = "did not finish"
    qemu = None
    serial = None
    monitor = None
    deadline = time.monotonic() + TOTAL_S

    try:
        log_f = qemu_log.open("wb")
        qemu = subprocess.Popen(
            [
                "qemu-system-x86_64",
                "-drive",
                f"format=raw,file={image}",
                "-display",
                "none",
                "-serial",
                f"unix:{serial_sock},server",
                "-monitor",
                f"unix:{monitor_sock},server,nowait",
                "-no-reboot",
                "-m",
                "128M",
            ],
            stdout=log_f,
            stderr=subprocess.STDOUT,
            cwd=ROOT,
        )
        pid_file.write_text(str(qemu.pid))
        serial = connect_unix(serial_sock, deadline)
        monitor = connect_unix(monitor_sock, deadline)
        read_monitor_banner(monitor, deadline)

        wait_for(serial, transcript, PROMPT, deadline, qemu)
        assert_no_panic(transcript)

        run_cmd(
            serial,
            transcript,
            "help",
            deadline,
            qemu,
            lambda text: "help echo mem uptime" in text,
        )
        checks["help"] = "PASS"

        run_cmd(
            serial,
            transcript,
            "echo hello radls",
            deadline,
            qemu,
            lambda text: re.search(r"(?m)^hello radls$", text) is not None,
        )
        checks["echo"] = "PASS"

        mem_text = run_cmd(
            serial,
            transcript,
            "mem",
            deadline,
            qemu,
            lambda text: re.search(r"mem: usable (\d+) MiB", text) is not None,
        )
        mib = int(re.search(r"mem: usable (\d+) MiB", mem_text).group(1))
        if mib <= 64:
            raise Fail(f"mem usable {mib} MiB is not > 64")
        checks["mem"] = "PASS"

        run_cmd(
            serial,
            transcript,
            "uptime",
            deadline,
            qemu,
            lambda text: re.search(r"uptime: (\d+\.\d+) s", text) is not None,
        )
        first = last_uptime(transcript)

        time.sleep(1.1)
        if time.monotonic() > deadline:
            raise Fail("total timeout before second uptime")
        run_cmd(
            serial,
            transcript,
            "uptime",
            deadline,
            qemu,
            lambda text: len(re.findall(r"uptime: (\d+\.\d+) s", text)) >= 2,
        )
        second = last_uptime(transcript)
        if not (second > first):
            raise Fail(f"uptime did not increase ({first} -> {second})")
        checks["uptime"] = "PASS"

        mon_cmd(monitor, f"screendump {ppm.resolve()}", deadline)
        if not ppm.is_file() or ppm.stat().st_size < 64:
            raise Fail("screendump did not write screen.ppm")
        convert = subprocess.run(
            ["convert", str(ppm), str(png)],
            check=False,
            capture_output=True,
            text=True,
        )
        if convert.returncode != 0 or not png.is_file():
            raise Fail(f"convert ppm->png failed: {convert.stderr.strip()}")
        assert_ppm_not_blank(ppm)

        vga_text = read_vga_text(monitor, deadline)
        for needle in (
            "radls tiny kernel v0.1.0",
            "help echo mem uptime",
            "hello radls",
            "mem: usable",
            "uptime:",
            "> help",
            "> echo hello radls",
            "> mem",
            "> uptime",
        ):
            if needle not in vga_text:
                raise Fail(f"VGA text missing {needle!r}")
        checks["vga"] = "PASS"
        checks["no_panic"] = "PASS"
        assert_no_panic(transcript)

        try:
            mon_cmd(monitor, "quit", deadline)
        except Fail:
            pass
        reason = ""
    except Fail as exc:
        reason = str(exc)
    except Exception as exc:
        reason = f"{type(exc).__name__}: {exc}"
    finally:
        if serial is not None:
            serial.close()
        if monitor is not None:
            try:
                monitor.sendall(b"quit\n")
            except OSError:
                pass
            monitor.close()
        if qemu is not None:
            if qemu.poll() is None:
                qemu.terminate()
                try:
                    qemu.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    qemu.kill()
                    qemu.wait(timeout=2)
            else:
                qemu.wait(timeout=2)
        if pid_file.exists():
            pid_file.unlink()
        (VERIFY_OUT / "serial.log").write_bytes(bytes(transcript))
        sha = git_sha()
        lines = [
            f"help: {checks['help']}",
            f"echo: {checks['echo']}",
            f"mem: {checks['mem']}",
            f"uptime: {checks['uptime']}",
            f"vga: {checks['vga']}",
            f"no_panic: {checks['no_panic']}",
            f"kernel_elf_bytes: {elf.stat().st_size}",
            f"image_bytes: {image.stat().st_size}",
            f"image_path: {image}",
            f"git_sha: {sha}",
        ]
        if reason:
            lines.append(f"result: FAIL {reason}")
        else:
            lines.append("result: PASS")
        (VERIFY_OUT / "summary.txt").write_text("\n".join(lines) + "\n")

    if reason:
        print(f"VERIFY FAIL: {reason}")
        return 1
    print("VERIFY PASS")
    return 0


def git_sha() -> str:
    try:
        out = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True)
        return out.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def connect_unix(path: Path, deadline: float) -> socket.socket:
    last = "socket not created"
    while time.monotonic() < deadline:
        if path.exists():
            try:
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.connect(str(path))
                sock.settimeout(0.2)
                return sock
            except (ConnectionRefusedError, FileNotFoundError, OSError) as exc:
                last = str(exc)
        time.sleep(0.05)
    raise Fail(f"timeout connecting to {path}: {last}")


def read_monitor_banner(monitor: socket.socket, deadline: float) -> None:
    buf = bytearray()
    while time.monotonic() < deadline:
        if b"(qemu)" in buf:
            return
        chunk = read_some(monitor)
        if chunk:
            buf += chunk
        else:
            time.sleep(0.02)
    raise Fail("timeout waiting for QEMU monitor prompt")


def read_some(sock: socket.socket) -> bytes:
    try:
        return sock.recv(65536)
    except socket.timeout:
        return b""
    except OSError:
        return b""


def qemu_alive(qemu: subprocess.Popen) -> None:
    if qemu.poll() is not None:
        raise Fail(f"QEMU exited early (code {qemu.returncode})")


def pump(serial: socket.socket, transcript: bytearray, qemu: subprocess.Popen) -> bool:
    qemu_alive(qemu)
    chunk = read_some(serial)
    if chunk:
        transcript.extend(chunk)
        text = transcript.decode("latin1")
        if "KERNEL PANIC" in text or "panicked" in text:
            raise Fail("kernel panic on serial")
        return True
    return False


def failure_kind(transcript: bytearray) -> str:
    text = transcript.decode("latin1")
    return "kernel panic" if "KERNEL PANIC" in text or "panicked" in text else "timeout"


def assert_no_panic(transcript: bytearray) -> None:
    text = transcript.decode("latin1")
    if "KERNEL PANIC" in text or "panicked" in text:
        raise Fail("kernel panic on serial")


def step_deadline(total_deadline: float) -> float:
    return min(time.monotonic() + PER_STEP_S, total_deadline)


def wait_until(serial, transcript, total_deadline, qemu, pred):
    end = step_deadline(total_deadline)
    while time.monotonic() < end:
        if time.monotonic() > total_deadline:
            break
        pump(serial, transcript, qemu)
        text = transcript.decode("latin1")
        if pred(text):
            return text
        time.sleep(0.02)
    raise Fail("timeout waiting for serial output")


def wait_for(serial, transcript, needle, total_deadline, qemu) -> str:
    try:
        return wait_until(serial, transcript, total_deadline, qemu, lambda text: needle in text)
    except Fail:
        tail = transcript.decode("latin1")[-400:]
        raise Fail(f"{failure_kind(transcript)} waiting for {needle!r}; tail={tail!r}") from None


def run_cmd(serial, transcript, line, total_deadline, qemu, pred) -> str:
    before = transcript.decode("latin1").count(PROMPT)
    send_line(serial, line)

    def ready(text: str) -> bool:
        return text.count(PROMPT) > before and pred(text)

    try:
        return wait_until(serial, transcript, total_deadline, qemu, ready)
    except Fail:
        tail = transcript.decode("latin1")[-500:]
        raise Fail(f"{failure_kind(transcript)} after command {line!r}; tail={tail!r}") from None


def wait_for_line(serial, transcript, line, total_deadline, qemu) -> None:
    pattern = re.compile(rf"(?m)^{re.escape(line)}$")
    try:
        wait_until(
            serial,
            transcript,
            total_deadline,
            qemu,
            lambda text: pattern.search(text) is not None,
        )
    except Fail:
        tail = transcript.decode("latin1")[-400:]
        raise Fail(f"{failure_kind(transcript)} waiting for line {line!r}; tail={tail!r}") from None


def wait_for_regex(serial, transcript, pattern, total_deadline, qemu) -> str:
    compiled = re.compile(pattern)
    try:
        return wait_until(
            serial,
            transcript,
            total_deadline,
            qemu,
            lambda text: compiled.search(text) is not None,
        )
    except Fail:
        tail = transcript.decode("latin1")[-400:]
        raise Fail(f"{failure_kind(transcript)} waiting for /{pattern}/; tail={tail!r}") from None


def last_uptime(transcript: bytearray) -> float:
    matches = re.findall(r"uptime: (\d+\.\d+) s", transcript.decode("latin1"))
    if not matches:
        raise Fail("no uptime value in transcript")
    return float(matches[-1])


def send_line(serial: socket.socket, line: str) -> None:
    serial.sendall(line.encode("ascii") + b"\n")


def mon_cmd(monitor: socket.socket, command: str, deadline: float) -> str:
    monitor.sendall(command.encode("ascii") + b"\n")
    buf = bytearray()
    end = step_deadline(deadline)
    while time.monotonic() < end:
        chunk = read_some(monitor)
        if chunk:
            buf += chunk
            if buf.count(b"(qemu)") >= 1:
                text = buf.decode("latin1", errors="replace")
                (VERIFY_OUT / "monitor.log").write_text(text)
                if "Error" in text or "Could not" in text:
                    raise Fail(f"monitor command failed: {command}: {text.strip()}")
                return text
        else:
            time.sleep(0.02)
    text = buf.decode("latin1", errors="replace")
    raise Fail(f"timeout on monitor command {command!r}; got {text!r}")


def read_vga_text(monitor: socket.socket, deadline: float) -> str:
    # 80*25*2 bytes of character/attribute pairs.
    text = mon_cmd(monitor, "xp /4000bx 0xb8000", deadline)
    (VERIFY_OUT / "vga.xp").write_text(text)
    bytes_ = []
    for line in text.splitlines():
        if re.match(r"^[0-9a-fA-F]+:", line.strip()):
            bytes_.extend(int(part, 16) for part in re.findall(r"0x([0-9a-fA-F]{2})", line))
    if len(bytes_) < 4000:
        raise Fail(f"VGA dump short: {len(bytes_)} bytes")
    chars = []
    for index in range(0, 4000, 2):
        value = bytes_[index]
        chars.append(chr(value) if 32 <= value < 127 else " ")
    rows = ["".join(chars[row * 80 : (row + 1) * 80]).rstrip() for row in range(25)]
    rendered = "\n".join(rows)
    (VERIFY_OUT / "vga.txt").write_text(rendered + "\n")
    return rendered


def assert_ppm_not_blank(ppm: Path) -> None:
    data = ppm.read_bytes()
    if not data.startswith(b"P6"):
        raise Fail(f"screen.ppm is not a P6 image ({data[:16]!r})")
    header_end = 0
    newlines = 0
    i = 0
    while i < len(data) and newlines < 3:
        if data[i] == ord(b"\n"):
            newlines += 1
            header_end = i + 1
        elif data[i] == ord(b"#"):
            while i < len(data) and data[i] != ord(b"\n"):
                i += 1
            continue
        i += 1
    pixels = data[header_end:]
    if len(pixels) < 64:
        raise Fail("screen.ppm has no pixels")
    sample = pixels[: min(len(pixels), 3000)]
    if sample.count(sample[0]) == len(sample) and len(set(pixels[::97])) <= 1:
        raise Fail("screen.ppm looks blank")


if __name__ == "__main__":
    sys.exit(main())
