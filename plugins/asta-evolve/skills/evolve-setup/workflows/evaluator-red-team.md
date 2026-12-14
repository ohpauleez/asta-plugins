# Red-team the evaluator

Ask a subagent, when available, to create candidates that score highly without
solving the task: hard-code public inputs, enumerate all objects, exploit
tolerances, degenerate structures, call-counting or malformed outputs. Give it
only public development material, never final inputs. Without subagents, perform
these checks serially. Do not run hostile code cooperatively without consent;
prefer contained split evaluation.

Use `asta evolve validate TASK --negative CONTROL --trap label=DIR --json` to
compare attacks with the seed. An attack scoring at least as well is a flaw: stop,
fix the trusted evaluator, and retain the attack as a regression trap. An error or
timeout does not prove rejection. Revalidate all controls after every change.
Record attack, result, fix and remaining limitations in `task.md`. These are
targeted tests, not proof that reward hacking is impossible.
