use core::fmt;
use spin::Mutex;
use x86_64::instructions::port::Port;

pub const WIDTH: usize = 80;
pub const HEIGHT: usize = 25;
const VGA_ADDR: usize = 0xb8000;
const COLOR: u8 = 0x0f;

pub static WRITER: Mutex<Writer> = Mutex::new(Writer::new());

pub struct Writer {
    row: usize,
    col: usize,
}

impl Writer {
    pub const fn new() -> Self {
        Self { row: 0, col: 0 }
    }

    pub fn clear(&mut self) {
        for row in 0..HEIGHT {
            self.clear_row(row);
        }
        self.row = 0;
        self.col = 0;
        self.move_cursor();
    }

    pub fn write_byte(&mut self, byte: u8) {
        match byte {
            b'\n' => self.newline(),
            b'\r' => {
                self.col = 0;
                self.move_cursor();
            }
            0x08 => self.backspace(),
            byte => {
                if self.col >= WIDTH {
                    self.newline();
                }
                let offset = (self.row * WIDTH + self.col) * 2;
                unsafe {
                    let ptr = (VGA_ADDR as *mut u8).add(offset);
                    ptr.write_volatile(byte);
                    ptr.add(1).write_volatile(COLOR);
                }
                self.col += 1;
                self.move_cursor();
            }
        }
    }

    fn newline(&mut self) {
        self.col = 0;
        if self.row + 1 == HEIGHT {
            self.scroll();
        } else {
            self.row += 1;
        }
        self.move_cursor();
    }

    fn backspace(&mut self) {
        if self.col > 0 {
            self.col -= 1;
        } else if self.row > 0 {
            self.row -= 1;
            self.col = WIDTH - 1;
        }
        self.move_cursor();
    }

    fn scroll(&mut self) {
        for row in 1..HEIGHT {
            for col in 0..WIDTH {
                let from = (row * WIDTH + col) * 2;
                let to = ((row - 1) * WIDTH + col) * 2;
                unsafe {
                    let base = VGA_ADDR as *mut u8;
                    let ch = base.add(from).read_volatile();
                    let attr = base.add(from + 1).read_volatile();
                    base.add(to).write_volatile(ch);
                    base.add(to + 1).write_volatile(attr);
                }
            }
        }
        self.clear_row(HEIGHT - 1);
        self.row = HEIGHT - 1;
        self.col = 0;
    }

    fn clear_row(&mut self, row: usize) {
        for col in 0..WIDTH {
            let offset = (row * WIDTH + col) * 2;
            unsafe {
                let ptr = (VGA_ADDR as *mut u8).add(offset);
                ptr.write_volatile(b' ');
                ptr.add(1).write_volatile(COLOR);
            }
        }
    }

    fn move_cursor(&self) {
        let pos = (self.row * WIDTH + self.col) as u16;
        let mut ctrl = Port::<u8>::new(0x3D4);
        let mut data = Port::<u8>::new(0x3D5);
        unsafe {
            ctrl.write(0x0F);
            data.write((pos & 0xFF) as u8);
            ctrl.write(0x0E);
            data.write((pos >> 8) as u8);
        }
    }
}

impl fmt::Write for Writer {
    fn write_str(&mut self, s: &str) -> fmt::Result {
        for byte in s.bytes() {
            self.write_byte(byte);
        }
        Ok(())
    }
}

pub fn init() {
    WRITER.lock().clear();
}
