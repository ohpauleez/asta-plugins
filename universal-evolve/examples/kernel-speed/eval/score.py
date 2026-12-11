"""Trusted scorer for kernel-speed. It never builds or runs the candidate.

Valid only if the fixed vectors, all 10,000 random buffers and every timed call
were right, and the 64-buffer sample matches CRCs recomputed here, from the
same seed, by an independent implementation. Score: the geometric mean of the
median ns/byte over the three sizes (minimize). Timing is host-specific.
"""

import json
import math
import os
from pathlib import Path

MASK = 2**64 - 1


class SplitMix64:
    def __init__(self, state):
        self.state = state & MASK

    def next(self):
        self.state = (self.state + 0x9E3779B97F4A7C15) & MASK
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK
        return z ^ (z >> 31)

    def bytes(self, length):
        return bytes(self.next() & 0xFF for _ in range(length))


def table():
    rows = []
    for i in range(256):
        crc = i
        for _ in range(8):
            crc = (crc >> 1) ^ (0x82F63B78 if crc & 1 else 0)
        rows.append(crc)
    return rows


TABLE = table()


def crc32c(data):
    crc = 0xFFFFFFFF
    for byte in data:
        crc = TABLE[(crc ^ byte) & 0xFF] ^ (crc >> 8)
    return crc ^ 0xFFFFFFFF


def relative_log():
    log = Path(os.environ["EVOLVE_EXEC_LOG"]).read_text(errors="replace").strip()
    for variable, label in (
        ("EVOLVE_CANDIDATE", "candidate"),
        ("EVOLVE_TASK", "task"),
        ("EVOLVE_SCRATCH", "scratch"),
        ("EVOLVE_EXEC_OUT", "output"),
    ):
        log = log.replace(os.environ[variable], label)
    return log[-3000:]


def check(results, seed):
    if not results.get("fixed_ok"):
        return "Wrong CRC on the RFC 3720 test vectors."
    if results.get("random_mismatches") != 0:
        return f"Wrong CRC on {results.get('random_mismatches')} of 10000 random buffers; first: {results.get('first_mismatch')}."
    if results.get("timed_wrong") != 0:
        return "Wrong CRC during the timed runs."
    rng = SplitMix64(seed ^ 0x53414D504C45)
    expected = [crc32c(rng.bytes(rng.next() % 2049)) for _ in range(64)]
    if results.get("sample") != expected:
        return "The sample CRCs do not match an independent recomputation."
    return None


def main():
    status = os.environ["EVOLVE_EXECUTE_STATUS"]
    result = {"schema": "universal-evolve/result/1", "valid": False}
    if status == "exit:3":
        raise SystemExit("environment failure:\n" + relative_log())
    if status != "ok":
        result["feedback"] = (
            f"The candidate failed ({status}).\n{relative_log()}".strip()
        )
    else:
        try:
            results = json.loads(
                (Path(os.environ["EVOLVE_EXEC_OUT"]) / "results.json").read_text()
            )
            reason = check(results, int(os.environ["EVOLVE_SEED"]))
        except (OSError, ValueError, TypeError, AttributeError):
            results, reason = {}, "The harness output was missing or malformed."
        timing = results.get("ns_per_byte", {}) if not reason else {}
        if not reason and not (
            len(timing) == 3
            and all(
                isinstance(v, (int, float)) and v > 0 and math.isfinite(v)
                for v in timing.values()
            )
        ):
            reason = "The timings were missing or not positive."
        if reason:
            result["feedback"] = reason
        else:
            mean = math.exp(sum(math.log(v) for v in timing.values()) / len(timing))
            result.update(
                valid=True,
                score=mean,
                metrics={
                    **{f"ns_per_byte_{size}": value for size, value in timing.items()},
                    "rustc": str(results.get("rustc"))[:200],
                    "cpu": str(results.get("cpu"))[:200],
                    "governor": str(results.get("governor"))[:50],
                },
                instances=[
                    {"id": f"size-{size}", "valid": True, "score": value}
                    for size, value in timing.items()
                ],
                feedback="Correct. Median ns/byte: "
                + ", ".join(f"{size} B: {value:.3g}" for size, value in timing.items())
                + f"; geometric mean {mean:.3g}.",
            )
    result["gates"] = {"correct": result["valid"]}
    (Path(os.environ["EVOLVE_OUT"]) / "result.json").write_text(
        json.dumps(result, allow_nan=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
