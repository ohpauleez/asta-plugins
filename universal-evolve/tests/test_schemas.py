"""Every schema kind has a golden example that validates (Phase 0.1)."""

import copy
import json

import pytest
from click.testing import CliRunner

from universal_evolve import schemas
from universal_evolve.cli import cli
from universal_evolve.errors import EvolveError


@pytest.mark.parametrize("kind", sorted(schemas.REGISTRY))
def test_every_kind_has_a_valid_example(kind):
    example = schemas.example(kind)
    schemas.validate(kind, example)
    assert (
        example.get("schema", f"universal-evolve/{kind}/1")
        == f"universal-evolve/{kind}/1"
    )
    printed = CliRunner().invoke(cli, ["schema", kind, "--example"])
    assert printed.exit_code == 0 and json.loads(printed.output) == example


def test_examples_contain_no_host_paths():
    from importlib.resources import files
    from pathlib import Path

    for path in files("universal_evolve.schemas").joinpath("examples").iterdir():
        text = path.read_text()
        assert "/tmp/" not in text, path.name
        assert (
            Path.home().as_posix() == "/home/user" or Path.home().as_posix() not in text
        )


@pytest.mark.parametrize(
    "kind,change",
    [
        ("final", lambda d: d["attempts"][0].pop("status")),
        ("final", lambda d: d["attempts"][0].update(kind="peek")),
        ("validation", lambda d: d["checks"][0].pop("passed")),
        ("event", lambda d: d.update(type="Not A Type")),
        ("result", lambda d: d.update(metrics={"combined_score": 1})),
        ("usage", lambda d: d.update(cost_basis="guess")),
        ("task", lambda d: d["evaluate"].update(timeuot="1s")),
    ],
)
def test_examples_mutated_out_of_contract_are_rejected(kind, change):
    document = copy.deepcopy(schemas.example(kind))
    change(document)
    with pytest.raises(EvolveError):
        schemas.validate(kind, document)
