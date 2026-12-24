"""Checks for Phase 4 asta-evolve research workflows and asta-assistant routing."""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EVOLVE_SKILLS = REPO_ROOT / "plugins" / "asta-evolve" / "skills"
FLOWS_SKILLS = REPO_ROOT / "plugins" / "asta-flows" / "skills"
ASSISTANT_SKILLS = REPO_ROOT / "plugins" / "asta-assistant" / "skills"

EXPECTED_PHASE4_WORKFLOWS = {
    "evolve-setup": ("evaluator-red-team.md",),
    "evolve": ("literature-in-the-loop.md",),
    "evolve-inspect": (
        "certify-claim.md",
        "explain-with-theorizer.md",
        "lineage-analysis.md",
        "replicate.md",
        "model-discovery.md",
        "falsify.md",
        "reproduce-published.md",
    ),
}


def test_phase4_research_workflows_exist_and_are_linked():
    for skill, workflows in EXPECTED_PHASE4_WORKFLOWS.items():
        skill_dir = EVOLVE_SKILLS / skill
        skill_md = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        for filename in workflows:
            workflow_path = skill_dir / "workflows" / filename
            assert workflow_path.is_file(), f"missing workflow: {workflow_path}"
            assert f"workflows/{filename}" in skill_md, (
                f"{skill}/SKILL.md does not link workflows/{filename}"
            )


def test_no_cross_skill_relative_links_in_asta_evolve():
    bad = []
    link_re = re.compile(r"\]\((\.\./[^)]+)\)")
    for md in EVOLVE_SKILLS.rglob("*.md"):
        for target in link_re.findall(md.read_text(encoding="utf-8")):
            bad.append(f"{md.relative_to(REPO_ROOT)} -> {target}")
    assert not bad, (
        "Use bundle:skill references instead of relative cross-skill links:\n"
        + "\n".join(bad)
    )


def test_replicate_workflow_is_independent_and_uses_toml_set_syntax():
    text = (EVOLVE_SKILLS / "evolve-inspect" / "workflows" / "replicate.md").read_text(
        encoding="utf-8"
    )
    assert "asta evolve start TASK" in text
    assert "search.operators={rewrite = 1}" in text
    assert '{"rewrite":1}' not in text
    assert "single-incumbent" in text
    assert "task.target" in text
    assert "search.repair.immediate" in text
    assert "search.selection" in text


def test_falsify_workflow_documents_inclusive_target_semantics():
    text = (EVOLVE_SKILLS / "evolve-inspect" / "workflows" / "falsify.md").read_text(
        encoding="utf-8"
    )
    assert "inclusive" in text
    assert "score >= target" in text


def test_literature_workflow_acknowledges_research_step_without_duplicate_note():
    text = (
        EVOLVE_SKILLS / "evolve" / "workflows" / "literature-in-the-loop.md"
    ).read_text(encoding="utf-8")
    assert "--research-step" in text
    assert "inject RUN CANDIDATE_DIR --note-file NOTE.md" not in text


def test_lineage_analysis_workflow_uses_unbiased_packets_export():
    text = (
        EVOLVE_SKILLS / "evolve-inspect" / "workflows" / "lineage-analysis.md"
    ).read_text(encoding="utf-8")
    assert "asta evolve packets RUN --format csv --spreadsheet-safe" in text
    assert "--include-auxiliary" in text
    assert "parse_failed" in text


def test_index_report_helper_builds_commands_and_verifies_sha256(tmp_path):
    import hashlib
    import json
    import subprocess
    import sys

    script = EVOLVE_SKILLS / "evolve-inspect" / "scripts" / "index-report.py"
    assert script.is_file()
    run_dir = tmp_path / "sample-run"
    run_dir.mkdir()
    report_bytes = b"# Sample Report\n"
    (run_dir / "report.md").write_bytes(report_bytes)
    (run_dir / "run.json").write_text(
        json.dumps({"id": "r-20261221-abc123", "task_name": "demo"}), encoding="utf-8"
    )
    run_bytes = (run_dir / "run.json").read_bytes()
    manifest = {
        "schema": "universal-evolve/manifest/1",
        "run": "r-20261221-abc123",
        "files": {
            "report.md": hashlib.sha256(report_bytes).hexdigest(),
            "run.json": hashlib.sha256(run_bytes).hexdigest(),
        },
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    ok = subprocess.run(
        [sys.executable, str(script), str(run_dir), "--dry-run"],
        capture_output=True,
        text=True,
        check=True,
    )
    cmds = [json.loads(line) for line in ok.stdout.splitlines() if line.strip()]
    assert len(cmds) == 2
    assert cmds[0][:5] == ["asta", "documents", "--root", ".asta/evolve", "add"]
    assert cmds[0][5].startswith("file://")

    # Tampered file must fail SHA-256 verification.
    (run_dir / "report.md").write_bytes(b"# Tampered\n")
    bad = subprocess.run(
        [sys.executable, str(script), str(run_dir), "--dry-run"],
        capture_output=True,
        text=True,
    )
    assert bad.returncode != 0
    assert "SHA-256 mismatch" in bad.stderr


def test_assistant_routing_includes_asta_evolve_checks_and_readonly_review():
    plan_work = (ASSISTANT_SKILLS / "plan-work" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "asta-evolve" in plan_work
    assert "asta-tools:experiment" in plan_work
    assert 'status == "stopped"' in plan_work

    review_plan = (ASSISTANT_SKILLS / "review-plan" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "asta-evolve:evolve" in review_plan
    assert "7." in review_plan
    assert "negative control" in review_plan
    assert "final.dir" in review_plan
    assert "Check 7" in review_plan
    assert "stopped-state" in review_plan

    do_work = (ASSISTANT_SKILLS / "do-work" / "SKILL.md").read_text(encoding="utf-8")
    assert "Skill(asta-evolve:*)" in do_work
    assert "asta evolve run" in do_work
    assert "background" in do_work
    assert 'status == "stopped"' in do_work

    review_work = (ASSISTANT_SKILLS / "review-work" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    frontmatter = review_work.split("---\n", 2)[1]
    assert "Read(.asta/evolve/**)" in frontmatter
    assert "Skill(asta-evolve:evolve-inspect)" not in frontmatter
    assert "asta-evolve:evolve-inspect" in review_work
    assert "asta-tools:check-claims" in review_work
    assert "Launch item" in review_work
    assert "side by side" in review_work


def _workflow_names(workflows_dir: Path) -> set[str]:
    names: set[str] = set()
    for entry in workflows_dir.iterdir():
        if entry.is_file() and entry.suffix == ".md":
            names.add(entry.stem)
        elif entry.is_dir() and (entry / "README.md").is_file():
            names.add(entry.name)
    return names


def _parse_workflow_dispatch_table(plan_work: str) -> dict[str, str]:
    section = plan_work.split("## Workflow dispatch", 1)[1].split("\n## ", 1)[0]
    rows: dict[str, str] = {}
    for line in section.splitlines():
        if not line.startswith("|") or line.startswith("|---"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 3 or cells[1] == "Skill":
            continue
        skill = cells[1].strip("`")
        rows[skill] = cells[2]
    return rows


def test_assistant_discovers_and_dispatches_flows_and_evolve_workflows():
    plan_work = (ASSISTANT_SKILLS / "plan-work" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    review_plan = (ASSISTANT_SKILLS / "review-plan" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    do_work = (ASSISTANT_SKILLS / "do-work" / "SKILL.md").read_text(encoding="utf-8")
    review_work = (ASSISTANT_SKILLS / "review-work" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    brainstorm = (ASSISTANT_SKILLS / "brainstorm" / "SKILL.md").read_text(
        encoding="utf-8"
    )

    # do-work must be allowed to invoke asta-flows alongside asta-tools and asta-evolve.
    do_work_frontmatter = do_work.split("---\n", 2)[1]
    assert "Skill(asta-tools:*)" in do_work_frontmatter
    assert "Skill(asta-flows:*)" in do_work_frontmatter
    assert "Skill(asta-evolve:*)" in do_work_frontmatter

    # plan-work's Workflow dispatch table must pair each skill with its exact workflows on disk.
    dispatch_rows = _parse_workflow_dispatch_table(plan_work)
    expected_by_skill = {
        "asta-flows:run-workflow": _workflow_names(
            FLOWS_SKILLS / "run-workflow" / "workflows"
        ),
        "asta-evolve:evolve-setup": _workflow_names(
            EVOLVE_SKILLS / "evolve-setup" / "workflows"
        ),
        "asta-evolve:evolve": _workflow_names(EVOLVE_SKILLS / "evolve" / "workflows"),
        "asta-evolve:evolve-inspect": _workflow_names(
            EVOLVE_SKILLS / "evolve-inspect" / "workflows"
        ),
    }
    for skill, expected_workflows in expected_by_skill.items():
        assert skill in dispatch_rows, f"plan-work dispatch table missing {skill}"
        listed = set(re.findall(r"`([a-z0-9-]+)`", dispatch_rows[skill]))
        assert listed == expected_workflows, (
            f"plan-work dispatch row for {skill} drifted: "
            f"listed={sorted(listed)}, expected={sorted(expected_workflows)}"
        )

    # Core evolve-inspect operations must be advertised and accepted without a sub-workflow name.
    assert "no sub-workflow required" in dispatch_rows["asta-evolve:evolve-inspect"]
    assert "do not require a named sub-workflow" in review_plan

    # Check 7 in review-plan must be scoped by operation (setup/audit vs launch vs post-run).
    assert "Setup / evaluator red-team" in review_plan
    assert "Search launch" in review_plan
    assert "Post-run inspection, verification, finalization & analysis" in review_plan
    assert "do not require search budgets or proposer configuration" in review_plan
    assert (
        "without requiring search-launch budgets/billing or re-validating negative controls"
        in review_plan
    )

    # Mandatory workflow check-in/approval gates must be preserved across plan-work and do-work.
    assert "autodiscovery-exploration" in plan_work
    assert "check-in" in plan_work
    assert "status: needs-input" in do_work
    assert "how to resume" in do_work
    assert "autodiscovery-exploration" in do_work

    # review-work must handle setup/red-team/post-run analysis items alongside launch & inspect.
    assert "Setup / red-team / post-run analysis item" in review_work

    # review-plan and brainstorm must also know about asta-flows and asta-evolve workflows.
    assert "asta-flows:run-workflow" in review_plan
    assert "asta-evolve:evolve-setup" in review_plan
    assert "asta-evolve:evolve-inspect" in review_plan
    assert "asta-flows:run-workflow" in brainstorm
    assert "asta-evolve:evolve-setup" in brainstorm
    assert "asta-evolve:evolve-inspect" in brainstorm
