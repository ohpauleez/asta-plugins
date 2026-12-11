//! Fixed harness for kernel-speed: correctness first, then timing.
//!
//! It shares a process with the candidate, so its integrity is weaker than a
//! split evaluator's: the candidate can observe and influence this process.
//! Every timed call's result is still checked against the reference.
//! Writes one JSON object to stdout; exits non-zero only if it cannot run.

use std::env;
use std::fs;
use std::hint::black_box;
use std::time::Instant;

use candidate::crc32c;

struct SplitMix64(u64);

impl SplitMix64 {
    fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    fn bytes(&mut self, length: usize) -> Vec<u8> {
        (0..length).map(|_| (self.next() & 0xFF) as u8).collect()
    }
}

fn reference(data: &[u8]) -> u32 {
    let mut crc = !0u32;
    for &byte in data {
        crc ^= byte as u32;
        for _ in 0..8 {
            crc = if crc & 1 == 1 { (crc >> 1) ^ 0x82F6_3B78 } else { crc >> 1 };
        }
    }
    !crc
}

fn quote(text: &str) -> String {
    let escaped: String = text
        .chars()
        .filter(|c| !c.is_control())
        .flat_map(|c| match c {
            '"' => vec!['\\', '"'],
            '\\' => vec!['\\', '\\'],
            other => vec![other],
        })
        .collect();
    format!("\"{escaped}\"")
}

fn cpu_model() -> String {
    fs::read_to_string("/proc/cpuinfo")
        .ok()
        .and_then(|info| {
            info.lines()
                .find(|line| line.starts_with("model name"))
                .and_then(|line| line.split(':').nth(1))
                .map(|name| name.trim().to_string())
        })
        .unwrap_or_else(|| "unknown".into())
}

fn governor() -> String {
    fs::read_to_string("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
        .map(|value| value.trim().to_string())
        .unwrap_or_else(|_| "unknown".into())
}

fn main() {
    let seed: u64 = env::var("EVOLVE_SEED").ok().and_then(|s| s.parse().ok()).unwrap_or(0);
    let regime = env::var("UE_REGIME").unwrap_or_else(|_| "development".into());
    let mut rng = SplitMix64(seed ^ 0x6B65_726E_656C);

    // RFC 3720, appendix B.4, plus two short strings.
    let ascending: Vec<u8> = (0..32).collect();
    let descending: Vec<u8> = (0..32).rev().collect();
    let fixed: [(&[u8], u32); 6] = [
        (b"", 0x0000_0000),
        (b"123456789", 0xE306_9283),
        (&[0u8; 32], 0x8A91_36AA),
        (&[0xFFu8; 32], 0x62A8_AB43),
        (&ascending, 0x46DD_794E),
        (&descending, 0x113F_DB5C),
    ];
    let fixed_ok = fixed.iter().all(|(data, crc)| crc32c(data) == *crc);

    let mut mismatches = 0usize;
    let mut first_mismatch = String::from("null");
    for index in 0..10_000 {
        let length = (rng.next() % 4097) as usize;
        let data = rng.bytes(length);
        let (got, want) = (crc32c(&data), reference(&data));
        if got != want {
            if mismatches == 0 {
                first_mismatch = format!(
                    "{{\"buffer\": {index}, \"length\": {length}, \"got\": {got}, \"want\": {want}}}"
                );
            }
            mismatches += 1;
        }
    }

    // A sample the trusted scorer recomputes independently from the same seed.
    let mut sample_rng = SplitMix64(seed ^ 0x5341_4D50_4C45);
    let mut sample = Vec::new();
    for _ in 0..64 {
        let length = (sample_rng.next() % 2049) as usize;
        sample.push(crc32c(&sample_rng.bytes(length)).to_string());
    }

    let sizes: [usize; 3] = if regime == "final" { [16, 4096, 1 << 20] } else { [64, 1024, 65536] };
    let mut timing = Vec::new();
    let mut timed_wrong = 0usize;
    for size in sizes {
        let data = rng.bytes(size);
        let want = reference(&data);
        let repetitions = (262_144 / size).max(1);
        let mut samples = Vec::new();
        for round in 0..35 {
            let start = Instant::now();
            for _ in 0..repetitions {
                if crc32c(black_box(&data)) != want {
                    timed_wrong += 1;
                }
            }
            let nanos = start.elapsed().as_nanos() as f64;
            if round >= 5 {
                samples.push(nanos / (repetitions * size) as f64);
            }
        }
        samples.sort_by(|a, b| a.partial_cmp(b).unwrap());
        let median = (samples[14] + samples[15]) / 2.0;
        timing.push(format!("\"{size}\": {median:e}"));
    }

    println!(
        "{{\"fixed_ok\": {fixed_ok}, \"random_buffers\": 10000, \"random_mismatches\": {mismatches}, \
\"first_mismatch\": {first_mismatch}, \"timed_wrong\": {timed_wrong}, \"sample\": [{}], \
\"ns_per_byte\": {{{}}}, \"rustc\": {}, \"cpu\": {}, \"governor\": {}}}",
        sample.join(", "),
        timing.join(", "),
        quote(&env::var("RUSTC_VERSION").unwrap_or_else(|_| "unknown".into())),
        quote(&cpu_model()),
        quote(&governor()),
    );
}
