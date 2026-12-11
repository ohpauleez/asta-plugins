--------------------------- MODULE Protocol ---------------------------
(* A finite model of the run protocol (plan §5): budgets, leases, draining,
   stopping, claims with fences, crashes and stalls, reclaim and sealing.
   Workers are processes; Slots is the store-wide launch limit (B6). *)
EXTENDS Naturals, FiniteSets, TLC
CONSTANTS Packets, Workers, Slots, ProposalLimit, EvaluationLimit
VARIABLE s
vars == <<s>>
RECURSIVE Sum(_, _)
Sum(f, domain) == IF domain = {} THEN 0 ELSE
    LET x == CHOOSE x \in domain : TRUE IN f[x] + Sum(f, domain \ {x})
Reserved == Sum(s.reserved, Packets)
Remaining == s.evaluationLimit - s.launched - Reserved
Running == {w \in Workers : s.job[w] # "none"}
Open == {p \in Packets : s.packet[p] \in {"leased", "submitted"}}
Leased == {p \in Packets : s.packet[p] = "leased"}

Init == s = [status |-> "active", reason |-> "none", issued |-> 0, launched |-> 0,
    proposalLimit |-> 1, evaluationLimit |-> EvaluationLimit,
    packet |-> [p \in Packets |-> "idle"], left |-> [p \in Packets |-> 0],
    renewed |-> [p \in Packets |-> FALSE], claimed |-> [p \in Packets |-> FALSE],
    reserved |-> [p \in Packets |-> 0], owner |-> [p \in Packets |-> "none"],
    fence |-> [p \in Packets |-> 0],
    held |-> [w \in Workers |-> [p \in Packets |-> 0]],
    job |-> [w \in Workers |-> "none"], alive |-> [w \in Workers |-> TRUE],
    silent |-> [w \in Workers |-> FALSE],
    done |-> [p \in Packets |-> FALSE], retries |-> [p \in Packets |-> 0],
    commits |-> [p \in Packets |-> 0], staleCommitted |-> FALSE,
    crashes |-> 0, stopAge |-> 0, notes |-> 0, finals |-> 0]

(* A packet is issued only if it, and every leased packet, could be evaluated. *)
Issue(p, inject) ==
    /\ s.status = "active" /\ s.issued < s.proposalLimit
    /\ s.packet[p] = "idle"
    /\ Remaining >= Cardinality(Leased) + 1
    /\ s' = [s EXCEPT !.issued = @ + 1,
        !.packet[p] = IF inject THEN "submitted" ELSE "leased", !.left[p] = 2]

(* A limit drains the run: no new packets, work in progress finishes. *)
Drain == /\ s.status = "active"
    /\ (s.issued = s.proposalLimit \/ Remaining < Cardinality(Leased) + 1)
    /\ s' = [s EXCEPT !.status = "draining", !.reason = "limit"]

Renew(p) == /\ s.status \in {"active", "draining", "stopping"}
    /\ s.packet[p] = "leased" /\ s.left[p] > 0 /\ ~s.renewed[p]
    /\ s' = [s EXCEPT !.left[p] = 2, !.renewed[p] = TRUE]

Expire(p) == /\ s.packet[p] = "leased" /\ s.left[p] = 0
    /\ s' = [s EXCEPT !.packet[p] = "terminal", !.commits[p] = @ + 1]

Abandon(p) == /\ s.packet[p] = "leased" /\ s.left[p] > 0
    /\ s' = [s EXCEPT !.packet[p] = "terminal", !.commits[p] = @ + 1]

Tell(p) == /\ s.status \in {"active", "draining", "stopping"}
    /\ s.packet[p] = "leased" /\ s.left[p] > 0
    /\ s' = [s EXCEPT !.packet[p] = "submitted"]

Claim(p, w) == /\ s.packet[p] = "submitted" /\ ~s.claimed[p]
    /\ s.alive[w] /\ ~s.silent[w] /\ s.job[w] = "none" /\ Remaining >= 1
    /\ s' = [s EXCEPT !.claimed[p] = TRUE, !.reserved[p] = 1,
        !.owner[p] = w, !.fence[p] = 1, !.held[w][p] = 1]

(* The plan no longer fits: the packet is resolved, never left held. *)
Unaffordable(p) == /\ s.packet[p] = "submitted" /\ ~s.claimed[p] /\ Remaining < 1
    /\ s' = [s EXCEPT !.packet[p] = "terminal", !.commits[p] = @ + 1]

Start(p, w) == /\ s.status \in {"active", "draining", "stopping"}
    /\ s.claimed[p] /\ s.owner[p] = w /\ s.alive[w] /\ ~s.silent[w]
    /\ s.held[w][p] = s.fence[p] /\ s.job[w] = "none" /\ s.reserved[p] = 1
    /\ Cardinality(Running) < Slots
    /\ s' = [s EXCEPT !.reserved[p] = 0, !.launched = @ + 1, !.job[w] = p]

Finish(w) == /\ s.alive[w] /\ s.job[w] \in Packets
    /\ s' = [s EXCEPT !.done[s.job[w]] = TRUE, !.job[w] = "none"]

Retry(p) == /\ s.claimed[p] /\ s.done[p] /\ s.retries[p] = 0 /\ Remaining >= 1
    /\ s' = [s EXCEPT !.reserved[p] = 1, !.done[p] = FALSE, !.retries[p] = 1]

(* The store accepts a commit whenever the worker's fence is still the claim's,
   whoever the worker is. staleCommitted records a commit by anyone but the
   current owner, so it holds only if reclaiming always moves the fence on. *)
Commit(p, w) == /\ s.claimed[p] /\ s.alive[w]
    /\ s.held[w][p] = s.fence[p] /\ s.fence[p] > 0
    /\ s.reserved[p] = 0
    /\ \A worker \in Workers : s.job[worker] # p
    /\ s' = [s EXCEPT !.claimed[p] = FALSE, !.packet[p] = "terminal",
        !.commits[p] = @ + 1, !.staleCommitted = @ \/ s.owner[p] # w]

Crash(w) == /\ s.crashes = 0 /\ s.alive[w]
    /\ s' = [s EXCEPT !.alive[w] = FALSE, !.crashes = 1]

(* A worker that stops sending heartbeats is still alive, and may resume and
   try to commit later. *)
Stall(w) == /\ s.crashes = 0 /\ s.alive[w] /\ ~s.silent[w]
    /\ s' = [s EXCEPT !.silent[w] = TRUE, !.crashes = 1]

Reclaim(p, w) == /\ s.claimed[p] /\ s.owner[p] # w
    /\ (~s.alive[s.owner[p]] \/ s.silent[s.owner[p]])
    /\ s.alive[w] /\ ~s.silent[w] /\ s.job[w] = "none"
    /\ s' = [s EXCEPT !.fence[p] = @ + 1, !.held[w][p] = s.fence[p] + 1,
        !.owner[p] = w, !.done[p] = FALSE,
        !.job = [worker \in Workers |-> IF s.job[worker] = p THEN "none" ELSE s.job[worker]],
        !.reserved[p] = IF Remaining + s.reserved[p] >= 1 THEN 1 ELSE 0]

Stop == /\ s.status \in {"active", "draining"}
    /\ s' = [s EXCEPT !.status = "stopping", !.reason = "operator"]
Tick == s' = [s EXCEPT
    !.left = [p \in Packets |-> IF s.left[p] > 0 THEN s.left[p] - 1 ELSE 0],
    !.stopAge = IF s.status = "stopping" /\ @ < 2 THEN @ + 1 ELSE @]
StopGrace == /\ s.status = "stopping" /\ (s.stopAge = 2 \/ (Open = {} /\ Running = {}))
    /\ s' = [s EXCEPT !.status = "stopped",
        !.packet = [p \in Packets |-> IF p \in Open THEN "terminal" ELSE s.packet[p]],
        !.commits = [p \in Packets |-> IF p \in Open THEN s.commits[p] + 1 ELSE s.commits[p]],
        !.claimed = [p \in Packets |-> FALSE], !.reserved = [p \in Packets |-> 0],
        !.job = [w \in Workers |-> "none"]]
DrainDone == /\ s.status = "draining" /\ Open = {} /\ Running = {}
    /\ s' = [s EXCEPT !.status = "stopped"]
Extend == /\ s.status \in {"draining", "stopped"} /\ s.reason = "limit"
    /\ s.proposalLimit < ProposalLimit
    /\ s' = [s EXCEPT !.proposalLimit = @ + 1, !.status = "active",
        !.reason = "none", !.stopAge = 0]
Seal == /\ s.status = "stopped" /\ Open = {} /\ Running = {}
    /\ s' = [s EXCEPT !.status = "sealed"]
Verify(w, heldout) == /\ s.finals < 1 /\ s.job[w] = "none" /\ s.alive[w]
    /\ Cardinality(Running) < Slots
    /\ (~heldout \/ s.status = "sealed")
    /\ s' = [s EXCEPT !.finals = @ + 1, !.job[w] = "final"]
FinishFinal(w) == /\ s.job[w] = "final"
    /\ s' = [s EXCEPT !.job[w] = "none"]
Note == /\ s.notes < 1 /\ s.status # "sealed"
    /\ s' = [s EXCEPT !.notes = @ + 1]

Next == (\E p \in Packets : Issue(p, FALSE) \/ Issue(p, TRUE) \/ Renew(p) \/
    Expire(p) \/ Abandon(p) \/ Tell(p) \/ Unaffordable(p) \/ Retry(p)) \/
    (\E p \in Packets, w \in Workers : Claim(p,w) \/ Start(p,w) \/ Commit(p,w) \/ Reclaim(p,w)) \/
    (\E w \in Workers : Finish(w) \/ Crash(w) \/ Stall(w) \/ Verify(w,TRUE) \/
        Verify(w,FALSE) \/ FinishFinal(w)) \/
    Drain \/ Stop \/ Tick \/ StopGrace \/ DrainDone \/ Extend \/ Seal \/ Note

Safety == /\ s.issued <= s.proposalLimit /\ s.proposalLimit <= ProposalLimit
    /\ s.launched + Reserved <= s.evaluationLimit /\ s.finals <= 1
    /\ Cardinality(Running) <= Slots
    /\ \A p \in Packets : s.commits[p] <= 1
    /\ ~s.staleCommitted
    /\ (s.status = "sealed" => Open = {})

Fairness == /\ WF_vars(Tick) /\ WF_vars(StopGrace) /\ WF_vars(DrainDone)
    /\ \A p \in Packets : /\ WF_vars(Expire(p)) /\ WF_vars(Unaffordable(p))
                          /\ WF_vars(\E w \in Workers : Claim(p, w))
                          /\ WF_vars(\E w \in Workers : Start(p, w))
                          /\ WF_vars(\E w \in Workers : Commit(p, w))
                          /\ WF_vars(\E w \in Workers : Reclaim(p, w))
    /\ \A w \in Workers : WF_vars(Finish(w)) /\ WF_vars(FinishFinal(w))
Spec == Init /\ [][Next]_vars /\ Fairness

LeasesResolve == \A p \in Packets : (s.packet[p] = "leased") ~> (s.packet[p] # "leased")
(* A drained run finishes its work and stops, unless it is stopped or extended. *)
DrainCompletes == (s.status = "draining") ~> (s.status # "draining")
=============================================================================
