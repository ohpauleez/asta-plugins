#![forbid(unsafe_code)]
//! CRC-32C (Castagnoli), reflected polynomial 0x82F63B78.

// EVOLVE-BLOCK-START
/// The bitwise baseline: correct, and slow.
pub fn crc32c(data: &[u8]) -> u32 {
    let mut crc = !0u32;
    for &byte in data {
        crc ^= byte as u32;
        for _ in 0..8 {
            let mask = (crc & 1).wrapping_neg();
            crc = (crc >> 1) ^ (0x82F6_3B78 & mask);
        }
    }
    !crc
}
// EVOLVE-BLOCK-END
