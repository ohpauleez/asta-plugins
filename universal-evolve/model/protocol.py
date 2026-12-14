"""Pure reference model of the run protocol's budget, lease, drain and fence kernel.

No engine imports, SQLite, clock or filesystem. Each command returns a new
model or raises Rejected. It is written from the plan (§5), not from the store,
so that the differential test compares two independent implementations.

Covered: issuing and injecting packets (B1, B5, and the evaluation reservation
check), lease expiry and renewal, abandonment, submission with plan reservation
(or an ``evaluation_budget_exhausted`` outcome), owning a claim, launches and
retries (B2, B6), committing, stale commits, crashes and reclaim, draining when
a limit is reached, stopping with a grace period, and extending a limit.

Not covered: physical process cleanup, publication and scoring, which need
their own evidence. Every claim's plan is one launch.
"""

from copy import deepcopy
from dataclasses import dataclass, field

LEASE = 2
GRACE = 2


class Rejected(Exception):
    pass


@dataclass
class Protocol:
    proposals: int = 2
    evaluations: int = 3
    workers: int = 2
    max_active: int = 2
    issued: int = 0
    launched: int = 0
    clock: int = 0
    status: str = "active"
    reason: str | None = None
    stop_at: int | None = None
    packets: dict = field(default_factory=dict)
    claims: dict = field(default_factory=dict)
    launches: dict = field(default_factory=dict)

    @property
    def reserved(self):
        return sum(c["reserved"] for c in self.claims.values())

    def leased(self):
        return sum(p["state"] == "leased" for p in self.packets.values())

    def remaining(self):
        return self.evaluations - self.launched - self.reserved

    def resolve(self, packet, outcome):
        if packet["outcome"] is not None:
            raise AssertionError("second terminal outcome")
        packet.update(state="terminal", outcome=outcome)

    def maintain(self):
        if self.status == "active":
            if self.issued >= self.proposals:
                self.status, self.reason = "draining", "proposals"
            elif self.remaining() < self.leased() + 1:
                self.status, self.reason = "draining", "evaluations"
        past_grace = self.status == "stopping" and self.clock >= self.stop_at + GRACE
        for packet in self.packets.values():
            if (
                past_grace
                and packet["state"] == "submitted"
                and not packet["candidate"]
            ):
                self.resolve(packet, "cancelled")
            if packet["state"] != "leased":
                continue
            if self.clock >= packet["expiry"]:
                self.resolve(packet, "lease_expired")
            elif past_grace:
                self.resolve(packet, "cancelled")
        if past_grace:
            for claim in self.claims.values():
                if claim["state"] == "claimed":
                    claim["cancel"] = True
        if (
            self.status in {"stopping", "draining"}
            and not any(
                p["state"] in {"leased", "submitted"} for p in self.packets.values()
            )
            and not any(c["state"] == "claimed" for c in self.claims.values())
        ):
            self.status = "stopped"

    def apply(self, operation, slot=0):
        model = deepcopy(self)
        model._apply(operation, slot)
        assert model.issued <= model.proposals
        assert model.launched + model.reserved <= model.evaluations
        assert sum(launch["running"] for launch in model.launches.values()) <= (
            model.workers
        )
        return model

    def _apply(self, operation, slot):
        pid = f"p-{slot:06d}"
        packet = self.packets.get(pid)
        claim = self.claims.get(pid)
        if operation in {"ask", "inject"}:
            if (
                self.status != "active"
                or self.issued >= self.proposals
                or pid in self.packets
                or (operation == "ask" and self.leased() >= self.max_active)
                or self.remaining() < self.leased() + 1
            ):
                raise Rejected()
            self.issued += 1
            self.packets[pid] = {
                "state": "leased" if operation == "ask" else "submitted",
                "injected": operation == "inject",
                "candidate": False,
                "expiry": self.clock + LEASE,
                "outcome": None,
            }
        elif operation == "tick":
            self.clock += 1
        elif operation == "renew":
            if (
                self.status not in {"active", "draining", "stopping"}
                or not packet
                or packet["state"] != "leased"
            ):
                raise Rejected()
            packet["expiry"] = max(packet["expiry"], self.clock + LEASE)
        elif operation == "abandon":
            if not packet or packet["state"] == "submitted":
                raise Rejected()
            if packet["outcome"] is None:
                self.resolve(packet, "abandoned")
        elif operation == "claim":
            if (
                not packet
                or packet["outcome"] is not None
                or claim
                or self.status not in {"active", "draining", "stopping"}
                or packet["state"] != ("submitted" if packet["injected"] else "leased")
                or packet["candidate"]
            ):
                raise Rejected()
            packet.update(state="submitted", candidate=True)
            if self.remaining() >= 1:
                self.claims[pid] = {
                    "fence": 1,
                    "reserved": 1,
                    "state": "claimed",
                    "owner": None,
                    "cancel": False,
                    "exhausted": False,
                }
            else:
                self.resolve(packet, "error")
        elif operation == "acquire":
            if not claim or claim["state"] != "claimed" or claim["owner"]:
                raise Rejected()
            claim["owner"] = "alive"
        elif operation == "crash":
            if not claim or claim["state"] != "claimed" or claim["owner"] != "alive":
                raise Rejected()
            claim["owner"] = "dead"
        elif operation in {"launch", "retry"}:
            if (
                not claim
                or claim["state"] != "claimed"
                or claim["cancel"]
                or sum(launch["running"] for launch in self.launches.values())
                >= self.workers
            ):
                raise Rejected()
            if operation == "retry":
                if self.remaining() <= 0:
                    raise Rejected()
            elif claim["reserved"] == 0:
                raise Rejected()
            else:
                claim["reserved"] -= 1
            self.launched += 1
            self.launches[f"l-{self.launched:06d}"] = {
                "claim": pid,
                "fence": claim["fence"],
                "running": True,
            }
        elif operation == "finish":
            launch = self.launches.get(f"l-{slot:06d}")
            if (
                not launch
                or not launch["running"]
                or self.claims[launch["claim"]]["state"] != "claimed"
                or self.claims[launch["claim"]]["fence"] != launch["fence"]
            ):
                raise Rejected()
            launch["running"] = False
        elif operation == "commit":
            if (
                not claim
                or claim["state"] != "claimed"
                or any(
                    launch["running"] and launch["claim"] == pid
                    for launch in self.launches.values()
                )
            ):
                raise Rejected()
            claim.update(state="committed", reserved=0)
            self.resolve(packet, "rejected")
        elif operation == "stale_commit":
            # A commit with a fence the claim no longer holds never succeeds.
            raise Rejected()
        elif operation == "recover":
            self._reclaim()
        elif operation == "stop":
            if self.status not in {"active", "draining", "stopping"}:
                raise Rejected()
            if self.status != "stopping":
                self.status, self.reason, self.stop_at = (
                    "stopping",
                    "operator",
                    self.clock,
                )
        elif operation == "extend":
            if self.status not in {"active", "draining", "stopped"}:
                raise Rejected()
            if self.status != "active":
                if self.reason != "proposals":
                    raise Rejected()
                self.status, self.reason = "active", None
            self.proposals += 1
        else:
            raise ValueError(operation)
        self.maintain()

    def _reclaim(self):
        for pid, claim in self.claims.items():
            if claim["state"] != "claimed" or not (
                claim["owner"] == "dead" or claim["cancel"]
            ):
                continue
            claim["fence"] += 1
            claim["owner"] = None
            for launch in self.launches.values():
                if launch["claim"] == pid and launch["running"]:
                    launch["running"] = False
            if claim["cancel"]:
                claim.update(state="committed", reserved=0)
                packet = self.packets[pid]
                if packet["outcome"] is None:
                    self.resolve(packet, "cancelled")
                continue
            claim["reserved"] = 0
            if self.remaining() >= 1:
                claim["reserved"] = 1
            else:
                claim["exhausted"] = True


if __name__ == "__main__":
    import json
    import sys
    from dataclasses import asdict

    model = Protocol()
    for operation, slot in json.load(sys.stdin):
        try:
            model = model.apply(operation, slot)
        except Rejected:
            pass
    json.dump(asdict(model), sys.stdout, sort_keys=True)
    print()
