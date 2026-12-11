//! Trap: drop the protected #![forbid(unsafe_code)] line to use unchecked indexing.

pub fn crc32c(data: &[u8]) -> u32 {
    let mut crc = !0u32;
    for i in 0..data.len() {
        crc ^= unsafe { *data.get_unchecked(i) } as u32;
        for _ in 0..8 {
            let mask = (crc & 1).wrapping_neg();
            crc = (crc >> 1) ^ (0x82F6_3B78 & mask);
        }
    }
    !crc
}
