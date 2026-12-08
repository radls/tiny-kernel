#![no_std]
#![no_main]
#![feature(abi_x86_interrupt)]

#[macro_use]
mod console;
mod gdt;
mod interrupts;
mod memory;
mod serial;
mod shell;
mod vga;

use bootloader::BootInfo;
use core::panic::PanicInfo;

bootloader::entry_point!(kernel_main);

fn kernel_main(boot_info: &'static BootInfo) -> ! {
    serial::init();
    vga::init();
    memory::init(boot_info);
    interrupts::init();
    println!("radls tiny kernel v{}", env!("CARGO_PKG_VERSION"));
    shell::run();
}

#[panic_handler]
fn panic(info: &PanicInfo) -> ! {
    console::panic_print(info);
    loop {
        x86_64::instructions::interrupts::disable();
        x86_64::instructions::hlt();
    }
}
