"""A deterministic mock proposer, for end-to-end runs at zero spend (Phase 0.8).

It edits the parent's evolve-block regions in a workspace, the way a files-mode
proposer would, but with seeded text mutations instead of a model:

- perturb a numeric literal (floats by a few per cent, integers by one);
- swap a string literal for a word from the task description's backticked terms;
- for ``crossover``, take the secondary parent's regions;
- rarely, delete a line, which usually breaks the candidate (exercises ``fix``).

Same seed, same packets, same edits. It never reports a score.
"""

import random
import re
from pathlib import Path

from .. import engine, selection
from ..formats import loads
from ..projector import replay

NUMBER = re.compile(r"(?<![\w.])(\d+\.\d+(?:[eE][-+]?\d+)?|\d+)(?![\w.])")
STRING = re.compile(r"\"([A-Za-z_][A-Za-z0-9_-]{0,31})\"")
TERM = re.compile(r"`([A-Za-z_][A-Za-z0-9_-]{0,31})`")
BLOCK = re.compile(r"(EVOLVE-BLOCK-START[^\n]*\n)(.*?)(\n[^\n]*EVOLVE-BLOCK-END)", re.S)


class MockProposer:
    def __init__(self, rng_seed: int = 0, *, break_rate: float = 0.05):
        self.rng_seed = rng_seed
        self.break_rate = break_rate

    def edit(self, region: str, rng: random.Random, vocabulary: list[str]) -> str:
        if rng.random() < self.break_rate:
            lines = region.split("\n")
            filled = [i for i, line in enumerate(lines) if line.strip()]
            if filled:
                del lines[rng.choice(filled)]
                return "\n".join(lines)
        strings = list(STRING.finditer(region)) if vocabulary else []
        numbers = list(NUMBER.finditer(region))
        if strings and (not numbers or rng.random() < 0.5):
            match = rng.choice(strings)
            return (
                region[: match.start(1)]
                + rng.choice(vocabulary)
                + region[match.end(1) :]
            )
        if not numbers:
            return region
        match = rng.choice(numbers)
        literal = match.group(1)
        if "." in literal:
            value = float(literal) * (1 + rng.gauss(0, 0.05))
            replacement = repr(value)
        else:
            replacement = str(max(0, int(literal) + rng.choice((-1, 1))))
        return region[: match.start(1)] + replacement + region[match.end(1) :]

    def respond(self, workspace: Path) -> list[str]:
        """Write the response files; returns the paths it changed."""
        packet = loads((workspace / "packet.json").read_bytes())
        rng = random.Random(f"{self.rng_seed}/{packet['id']}")
        description = (workspace / "task/description.md").read_text()
        vocabulary = sorted(set(TERM.findall(description)))
        changed = []
        for path in sorted((workspace / "response/files").rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(workspace / "response/files")
            source = path.read_text()
            donor = workspace / "secondary" / relative
            if packet["operator"] == "crossover" and donor.is_file():
                regions = iter(m.group(2) for m in BLOCK.finditer(donor.read_text()))
                edited = BLOCK.sub(
                    lambda m: m.group(1) + next(regions, m.group(2)) + m.group(3),
                    source,
                )
            else:
                edited = BLOCK.sub(
                    lambda m: (
                        m.group(1) + self.edit(m.group(2), rng, vocabulary) + m.group(3)
                    ),
                    source,
                )
            if edited != source:
                path.write_text(edited)
                changed.append(relative.as_posix())
        (workspace / "response/summary.md").write_text(
            f"Mock {packet['operator']} edit of {', '.join(changed) or 'nothing'}.\n"
        )
        return changed


def drive(
    store,
    proposer: MockProposer,
    proposals: int,
    *,
    inject_dir: Path | None = None,
    note_file: Path | None = None,
):
    """Ask, respond and tell until the budget or ``proposals`` runs out.

    Odd-numbered tells use ``--no-wait`` and ``work`` evaluates them, so both
    paths run. One note and one injection go in early, when given.
    """
    outcomes = []
    for index in range(proposals):
        state = store.read()["run"]
        if (
            state["status"] != "active"
            or state["issued"] >= state["config"]["budget"]["proposals"]
        ):
            break
        packet = engine.ask(store)
        proposer.respond(Path(packet["workspace"]))
        outcomes.append(engine.tell(store, packet["id"], no_wait=index % 2 == 1))
        if index == 1 and note_file:
            engine.note_add(store, note_file, author="mock")
        if index == 2 and inject_dir:
            outcomes.append(engine.inject(store, inject_dir, no_wait=True))
        if index % 2 == 1:
            engine.work(store)
    engine.work(store)
    return outcomes


def replay_audit(store) -> list[str]:
    """S9: the event log must reproduce the state, every decision and the archive."""
    problems = []
    events = list(store.events())
    state = store.read()
    if replay(events) != state:
        problems.append("replaying the event log does not reproduce the state")
    for pid, packet in sorted(state["packets"].items()):
        if "decision_state_seq" not in packet:
            continue  # injections are not selection decisions
        source = replay(e for e in events if e["seq"] <= packet["decision_state_seq"])
        decision = selection.decide(source, int(pid[2:]))
        recorded = {
            k: packet[k] for k in ("island", "operator", "parents", "inspirations")
        }
        if decision != recorded:
            problems.append(
                f"{pid}: replayed decision {decision} != recorded {recorded}"
            )
    return problems
