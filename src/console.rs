use core::fmt;
use core::panic::PanicInfo;
use spin::MutexGuard;

use crate::serial;
use crate::vga;

#[macro_export]
macro_rules! print {
    ($($arg:tt)*) => {{
        $crate::console::_print(core::format_args!($($arg)*));
    }};
}

#[macro_export]
macro_rules! println {
    () => {
        $crate::print!("\n")
    };
    ($($arg:tt)*) => {{
        $crate::print!($($arg)*);
        $crate::print!("\n");
    }};
}

struct Dual<'a> {
    vga: &'a mut vga::Writer,
    serial: &'a mut uart_16550::SerialPort,
}

impl fmt::Write for Dual<'_> {
    fn write_str(&mut self, s: &str) -> fmt::Result {
        self.vga.write_str(s)?;
        for byte in s.bytes() {
            self.serial.send_raw(byte);
        }
        Ok(())
    }
}

fn lock_or_force<T>(mutex: &'static spin::Mutex<T>) -> MutexGuard<'static, T> {
    match mutex.try_lock() {
        Some(guard) => guard,
        None => {
            unsafe { mutex.force_unlock() };
            mutex.lock()
        }
    }
}

pub fn _print(args: fmt::Arguments) {
    x86_64::instructions::interrupts::without_interrupts(|| {
        let mut vga = vga::WRITER.lock();
        let mut serial = serial::PORT.lock();
        let mut dual = Dual {
            vga: &mut vga,
            serial: &mut serial,
        };
        let _ = fmt::Write::write_fmt(&mut dual, args);
    });
}

pub fn panic_print(info: &PanicInfo) {
    x86_64::instructions::interrupts::disable();
    let mut vga = lock_or_force(&vga::WRITER);
    let mut serial = lock_or_force(&serial::PORT);
    let mut dual = Dual {
        vga: &mut vga,
        serial: &mut serial,
    };
    let _ = fmt::Write::write_fmt(&mut dual, format_args!("KERNEL PANIC: {info}\n"));
}
