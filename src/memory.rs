use core::sync::atomic::{AtomicU64, AtomicUsize, Ordering};

use bootloader::bootinfo::{BootInfo, MemoryRegionType};

static USABLE_BYTES: AtomicU64 = AtomicU64::new(0);
static USABLE_REGIONS: AtomicUsize = AtomicUsize::new(0);

pub fn init(boot_info: &BootInfo) {
    let mut bytes = 0u64;
    let mut regions = 0usize;
    for region in boot_info.memory_map.iter() {
        if region.region_type == MemoryRegionType::Usable {
            bytes += region.range.end_addr() - region.range.start_addr();
            regions += 1;
        }
    }
    USABLE_BYTES.store(bytes, Ordering::Relaxed);
    USABLE_REGIONS.store(regions, Ordering::Relaxed);
}

pub fn usable_mib() -> u64 {
    USABLE_BYTES.load(Ordering::Relaxed) / (1024 * 1024)
}

pub fn usable_regions() -> usize {
    USABLE_REGIONS.load(Ordering::Relaxed)
}
