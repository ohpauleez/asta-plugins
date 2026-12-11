# TLA+ model of the run protocol

`Protocol.tla` is a small, finite model of the run protocol in plan §5. It covers:

- issuing packets, including injections, only when every leased packet stays evaluable;
- renewing, expiring and abandoning leases;
- `tell`, claims, launches and retries;
- a submission whose plan no longer fits, which is resolved rather than left held;
- committing an outcome, checked only by the fence, as the store does;
- a worker crash, and a worker that stalls (stays alive but stops heartbeating), followed by a reclaim;
- draining when a limit is reached, stopping with a grace period, and extending a limit;
- sealing, final attempts and notes.

Workers are processes; `Slots` is the store-wide launch limit (budget invariant B6).

It checks these safety properties:

- the proposal and evaluation budgets hold;
- running launches never exceed `Slots`;
- each packet has at most one terminal outcome (every resolution increments a counter);
- no commit is made by anyone but the claim's current owner, although a stalled worker can try after a reclaim;
- a sealed run has no open packets.

And these liveness properties (`Small.cfg`), under weak fairness of the protocol's own steps:

- `LeasesResolve`: every leased packet eventually reaches an outcome;
- `DrainCompletes`: a draining run eventually stops, or is stopped or extended.

## Running TLC

Use the official TLA+ 1.7.4 `tla2tools.jar` (SHA-256
`936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88`). The wrapper verifies the checksum, and keeps
the jar in `$XDG_CACHE_HOME/universal-evolve/` unless you pass `--jar`:

```sh
python ../scripts/check-model.py --download              # fetch the pinned jar once
python ../scripts/check-model.py                         # Small.cfg
python ../scripts/check-model.py --full --workers 4      # Protocol.cfg
```

Or run TLC from this directory:

```sh
java -cp PATH/tla2tools-1.7.4.jar tlc2.TLC -workers 4 -config Protocol.cfg Protocol.tla
```

| Configuration | Bounds | Checks | Last result (2026-12-11) |
|---|---|---|---|
| `Small.cfg` | 2 packets, 2 workers sharing 1 slot, at most 1 proposal and 2 evaluations | `Safety`, `LeasesResolve`, `DrainCompletes` | 85,456 distinct states; no error |
| `Protocol.cfg` | The plan's bounds: 3 packets, 2 workers sharing 1 slot, at most 2 proposals and 3 evaluations, one retry per packet, one crash or stall | `Safety` | 11,354,272 distinct states (53,354,045 generated); no error; 2 min 18 s on 4 workers |

No symmetry reduction is used, because TLC's symmetry reduction is unsound when checking liveness.

**The invariants are not vacuous.** Removing the fence increment from `Reclaim` makes a stalled worker's stale
commit succeed, and removing the slot check from `Start` exceeds `Slots`; TLC reports a `Safety` violation in both
cases.

## Limits

This is a finite abstraction, **not a proof that the implementation is correct**.

- **What it simplifies:**
  - each claim's plan is one launch, not arbitrary stages and repeats;
  - time, process death and heartbeats are abstract (a stalled worker stands for a missed `claim_ttl`);
  - a lease can be renewed only once;
  - there is no filesystem, SQLite, cost threshold, private data or real scoring.
- **What connects it to the code:** the Python reference model in `model/` follows the same rules, and the
  differential test in `tests/differential/` runs generated histories against that model and the real store.

The model has not been independently reviewed. Until it is, do not treat it as the plan's completed formal gate.
