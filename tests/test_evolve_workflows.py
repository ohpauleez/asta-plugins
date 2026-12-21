"""Checks for Phase 4 asta-evolve research workflows and asta-assistant routing."""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EVOLVE_SKILLS = REPO_ROOT / "plugins" / "asta-evolve" / "skills"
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
    assert "parse_failed" in text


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
