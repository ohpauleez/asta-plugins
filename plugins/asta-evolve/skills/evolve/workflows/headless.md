# Native unattended loop

Install optional SDK support from the **local** engine checkout if desired:
`uv tool install /absolute/path/to/universal-evolve --with headless-cli`.
Check `asta evolve doctor --json` and `headless --check` without making model calls.
OpenCode v2 needs the Headless fork 0.7.1 or later (it advertises `opencode-v2`);
preflight refuses upstream 0.7.0, whose read-only permissions v2 would ignore.

Configure `[proposer]` in the task (or `run` flags): kind `headless`, agent/model,
effort, mode, profile, billing, timeout and concurrency (default 2). Start the run
with all budgets fixed, including an authorized cost threshold and the cost bases
the agent reports, then run in the background with the harness shell tool:

```sh
asta evolve start TASK --run RUN --set budget.proposals=50 --set budget.evaluations=150 \
  --set budget.cost_usd=5 --set 'budget.cost_bases=["native-reported"]' --json
asta evolve run RUN --agent claude --mode message --profile cooperative --billing subscription --json
```

`run` refuses a Headless proposer without `budget.cost_usd` (raise it with
`extend RUN --cost-usd N`); `--no-cost-limit` needs explicit operator consent.
A run started in-session needs `--proposer headless`; nothing is chosen for you.
Before the first call, `run` prints the agent, resolved model and limits on
stderr; confirm them. If `status` warns that cost is reported under an uncounted
basis, the threshold cannot stop on it: stop and fix `budget.cost_bases`.

The Claude example uses `none` with a supported Claude Code version. OpenCode
message/cooperative is read-only but permits host-wide reads; message/contained
uses Headless Docker and read-only. Files/contained uses full tools in the packet
container. Files/cooperative requires the operator's explicit `--trust-local`.
Contained preflight requires a reachable Docker daemon. Never change to
cooperative automatically if that fails. A command proposer runs cooperatively
unless the operator wraps its command in their own container. With the fork, an
operator may wrap a cooperative agent with `HEADLESS_AGENT_BIN=/path/to/wrapper`
(for example bubblewrap); it is not containment evidence for the contained profile.

Contained agents receive staged authentication files, not your entire settings
directory or OpenCode database. A DB-backed host login (OpenCode v2) is not
portable to a container; arrange a container login or API-key variables first. A
Podman Docker-compatible service/client can provide the Docker interface, but check
both the client and the agent version inside its image. An image with old OpenCode
is not evidence for current OpenCode acceptance.

Claude/Codex subscription prevents paid fallback; `auto`/`api` require explicit
consent. The runner renews leases, counts physical attempts before launching,
captures raw responses/usage and holds one run lock. Another `run` exits 8;
ask/tell/status from other processes still work. No transaction spans a proposer
or evaluator call. In message mode a packet larger than the agent's prompt limit
is skipped; ten in a row exit 12. Any other runner failure exits non-zero and
leaves the run resumable: diagnose, then `run` again.

Wait for the background completion notification; use `status` for an operator
check, `stop RUN --wait` to cancel, and `extend` to raise a limit before restarting.
Do not poll a background command for completion when the harness notifies you.
Report the funnel, cost bases and any containment/acceptance gaps honestly.
