# Make CRC-32C fast

`src/lib.rs` implements `pub fn crc32c(data: &[u8]) -> u32`: CRC-32C (Castagnoli, reflected polynomial
0x82F63B78, initial value and final XOR 0xFFFFFFFF). The first line, `#![forbid(unsafe_code)]`, is protected. Use
no external crates; the standard library is available.

The harness checks the RFC 3720 test vectors and 10,000 seeded random buffers of up to 4 KiB, and every timed
call. Any wrong answer makes the candidate invalid. It then measures the median ns/byte at 64 B, 1 KiB and 64 KiB
(5 warm-up rounds, 30 samples). Score: the geometric mean of the three (minimize). The final uses 16 B, 4 KiB and
1 MiB with new seeds, on the same host.

The build is `rustc --edition 2021 -C opt-level=3 -C codegen-units=1` for a generic x86-64 target: no
`target-cpu=native`, so hardware CRC instructions are available only through runtime detection in safe code, if at
all. Timing depends on the host, and the harness shares a process with the candidate, so this task's integrity is
weaker than a split evaluator's.
