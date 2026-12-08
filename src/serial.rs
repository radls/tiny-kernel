use spin::Mutex;
use uart_16550::SerialPort;

pub const COM1: u16 = 0x3F8;

pub static PORT: Mutex<SerialPort> = Mutex::new(unsafe { SerialPort::new(COM1) });

pub fn init() {
    PORT.lock().init();
}

pub fn try_recv() -> Option<u8> {
    x86_64::instructions::interrupts::without_interrupts(|| PORT.lock().try_receive().ok())
}
