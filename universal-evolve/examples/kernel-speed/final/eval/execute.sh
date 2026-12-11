#!/bin/sh
# Offline release build of the candidate and the fixed harness, then one run.
# Exit 3: the toolchain is missing (an environment failure, not the candidate's).
set -u
src="$EVOLVE_CANDIDATE/src/lib.rs"
if ! command -v rustc > /dev/null 2>&1; then
    echo "rustc is not available on PATH" >&2
    exit 3
fi
if [ "$(head -n 1 "$src")" != '#![forbid(unsafe_code)]' ]; then
    echo "src/lib.rs must start with #![forbid(unsafe_code)]" >&2
    exit 1
fi
flags="--edition 2021 -C opt-level=3 -C codegen-units=1"
# shellcheck disable=SC2086
rustc $flags --crate-type rlib --crate-name candidate "$src" -o libcandidate.rlib >&2 || exit 1
# shellcheck disable=SC2086
rustc $flags --extern candidate=libcandidate.rlib "$EVOLVE_TASK/eval/harness.rs" -o harness >&2 || exit 1
RUSTC_VERSION="$(rustc --version)" ./harness > "$EVOLVE_EXEC_OUT/results.json" || exit 1
