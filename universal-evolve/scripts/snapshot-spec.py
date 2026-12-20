"""Build the standalone normative spec; rebase reference links, not contract text.

Runtime code never depends on the plan or this generator. --check fails when
docs/spec.md no longer matches the plan, so revise the plan, then regenerate.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", nargs="?", type=Path, default=ROOT.parent / "universal-evolve.md"
    )
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    content = args.source.read_bytes()
    text = content.decode("utf-8")
    revision = re.search(r"revision (\d+)", text)[1]
    start = text.index("## 4. Open formats (normative)")
    end = text.index("## 11. CLI surface")
    pins = json.loads((ROOT / "src/universal_evolve/reference-pins.json").read_text())

    def reference_link(match):
        directory, path = match.groups()
        pin = pins["openevolve" if directory == "openevolve" else "shinkaevolve"]
        repository = pin["repository"].removesuffix(".git")
        kind = "tree" if not path or path.endswith("/") else "blob"
        return f"]({repository}/{kind}/{pin['revision']}/{path})"

    sections = re.sub(
        r"\]\(references/(openevolve|ShinkaEvolve)/(.*?)\)",
        reference_link,
        text[start:end].rstrip(),
    )
    spec = (
        "# universal-evolve: normative specification\n\n"
        f"Generated from revision {revision} of the implementation plan, sections 4–10.\n"
        "Contract text is verbatim; repository-relative reference links resolve to the supported immutable pins.\n"
        f"Source SHA-256: `{hashlib.sha256(content).hexdigest()}`.\n\n"
        "**This specification is the target contract, not a claim that every\n"
        "capability or evidence obligation has been implemented.** See\n"
        "[evidence.md](evidence.md) for the current milestone, known defects and\n"
        "release blockers. Section references (§2, §15, Appendix E) point into the plan.\n\n"
        + sections
        + "\n"
    )
    destination = ROOT / "docs/spec.md"
    if args.check:
        if destination.read_text() != spec:
            raise SystemExit("docs/spec.md is out of sync")
    else:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(spec, encoding="utf-8")


if __name__ == "__main__":
    main()
