use core::cell::UnsafeCell;
use spin::Lazy;
use x86_64::structures::gdt::{Descriptor, GlobalDescriptorTable, SegmentSelector};
use x86_64::structures::tss::TaskStateSegment;
use x86_64::VirtAddr;

pub const DOUBLE_FAULT_IST_INDEX: u16 = 0;

const STACK_SIZE: usize = 4096 * 5;

#[repr(C, align(16))]
struct IstStack([u8; STACK_SIZE]);

/// Must be writable: an immutable static lands in read-only `.rodata`, and the
/// double-fault handler would triple-fault. `UnsafeCell` puts it in `.bss`.
static DOUBLE_FAULT_STACK: SyncUnsafeCell<IstStack> =
    SyncUnsafeCell(UnsafeCell::new(IstStack([0; STACK_SIZE])));

static TSS: Lazy<TaskStateSegment> = Lazy::new(|| {
    let mut tss = TaskStateSegment::new();
    let start = VirtAddr::from_ptr(DOUBLE_FAULT_STACK.0.get().cast::<u8>());
    tss.interrupt_stack_table[DOUBLE_FAULT_IST_INDEX as usize] = start + STACK_SIZE as u64;
    tss
});

struct Selectors {
    code_selector: SegmentSelector,
    tss_selector: SegmentSelector,
}

static GDT: Lazy<(GlobalDescriptorTable, Selectors)> = Lazy::new(|| {
    let mut gdt = GlobalDescriptorTable::new();
    let code_selector = gdt.append(Descriptor::kernel_code_segment());
    let tss_selector = gdt.append(Descriptor::tss_segment(&TSS));
    (
        gdt,
        Selectors {
            code_selector,
            tss_selector,
        },
    )
});

pub fn init() {
    use x86_64::instructions::segmentation::{Segment, CS};
    use x86_64::instructions::tables::load_tss;

    GDT.0.load();
    unsafe {
        CS::set_reg(GDT.1.code_selector);
        load_tss(GDT.1.tss_selector);
    }
}

#[repr(transparent)]
struct SyncUnsafeCell<T>(UnsafeCell<T>);

// SAFETY: the stack is only written by the CPU on exception entry onto the IST
// stack, which is never aliased by Rust code (only its address is read, once).
unsafe impl<T> Sync for SyncUnsafeCell<T> {}
