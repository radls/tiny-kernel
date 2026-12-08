use pc_keyboard::{layouts, DecodedKey, HandleControl, Keyboard, ScancodeSet1};

use crate::interrupts;
use crate::memory;
use crate::serial;

const LINE_MAX: usize = 128;

struct Line {
    buf: [u8; LINE_MAX],
    len: usize,
}

impl Line {
    const fn new() -> Self {
        Self {
            buf: [0; LINE_MAX],
            len: 0,
        }
    }

    fn push(&mut self, byte: u8) -> bool {
        if self.len == LINE_MAX {
            false
        } else {
            self.buf[self.len] = byte;
            self.len += 1;
            true
        }
    }

    fn pop(&mut self) -> bool {
        if self.len == 0 {
            false
        } else {
            self.len -= 1;
            true
        }
    }

    fn as_str(&self) -> &str {
        core::str::from_utf8(&self.buf[..self.len]).unwrap_or("")
    }
}

pub fn run() -> ! {
    let mut keyboard = Keyboard::new(
        ScancodeSet1::new(),
        layouts::Us104Key,
        HandleControl::Ignore,
    );
    loop {
        print!("> ");
        let line = read_line(&mut keyboard);
        exec(line.as_str());
    }
}

fn read_line(keyboard: &mut Keyboard<layouts::Us104Key, ScancodeSet1>) -> Line {
    let mut line = Line::new();
    loop {
        let mut progressed = false;
        while let Some(byte) = serial::try_recv() {
            progressed = true;
            if handle_byte(byte, &mut line) {
                return line;
            }
        }
        while let Some(scancode) = interrupts::pop_scancode() {
            progressed = true;
            if let Some(byte) = decode(keyboard, scancode) {
                if handle_byte(byte, &mut line) {
                    return line;
                }
            }
        }
        if !progressed {
            x86_64::instructions::hlt();
        }
    }
}

fn decode(keyboard: &mut Keyboard<layouts::Us104Key, ScancodeSet1>, scancode: u8) -> Option<u8> {
    let event = keyboard.add_byte(scancode).ok()??;
    match keyboard.process_keyevent(event)? {
        DecodedKey::Unicode(ch) if ch.is_ascii() => Some(ch as u8),
        DecodedKey::RawKey(pc_keyboard::KeyCode::Backspace) => Some(0x08),
        _ => None,
    }
}

fn handle_byte(byte: u8, line: &mut Line) -> bool {
    match byte {
        b'\n' | b'\r' => {
            print!("\n");
            true
        }
        0x08 | 0x7f => {
            if line.pop() {
                print!("\u{8} \u{8}");
            }
            false
        }
        0x20..=0x7e => {
            if line.push(byte) {
                print!("{}", byte as char);
            }
            false
        }
        _ => false,
    }
}

fn exec(raw: &str) {
    let line = raw.trim();
    if line.is_empty() {
        return;
    }
    let (cmd, args) = match line.find(' ') {
        Some(index) => (&line[..index], line[index + 1..].trim_start()),
        None => (line, ""),
    };
    match cmd {
        "help" => println!("help echo mem uptime"),
        "echo" => println!("{args}"),
        "mem" => println!(
            "mem: usable {} MiB ({} regions)",
            memory::usable_mib(),
            memory::usable_regions()
        ),
        "uptime" => {
            let ticks = interrupts::ticks();
            let secs = ticks / 100;
            let frac = ticks % 100;
            println!("uptime: {secs}.{frac:02} s ({ticks} ticks)");
        }
        _ => println!("unknown command: {line}"),
    }
}
