import pytest
from hypothesis import given
from hypothesis import strategies as st

from universal_evolve.errors import EvolveError
from universal_evolve.formats import dumps
from universal_evolve.responses import parse, protect

PARENT = b"protected\r\n# EVOLVE-BLOCK-START\r\nold\r\n# EVOLVE-BLOCK-END\r\nend\r\n"


@given(st.text(alphabet="abcdefghijklmnopqrstuvwxyz 0123456789", max_size=200))
def test_region_restore_keeps_exact_protected_bytes(value):
    child = PARENT.replace(b"protected", b"changed").replace(b"old", value.encode())
    restored, changed = protect(PARENT, child, "python", "restore")
    assert restored == PARENT.replace(b"old", value.encode())
    assert changed


def test_region_invalid_structure_is_not_restored():
    for child in (
        PARENT.replace(b"START", b"BAD"),
        PARENT.replace(b"old", b"# EVOLVE-BLOCK-START"),
        PARENT + PARENT,
    ):
        with pytest.raises(EvolveError, match="out_of_region"):
            protect(PARENT, child, "python", "restore")
    with pytest.raises(EvolveError):
        protect(PARENT, PARENT.replace(b"protected", b"bad"), "python", "reject")


@pytest.mark.parametrize(
    "message",
    [
        b'{"summary":"x","files":[],"edits":[]}',
        b'{"summary":"x","files":[{"path":"../escape","content":"x"}]}',
        b'{"summary":"x", "files": invalid}',
        b'{"summary":"x","edits":[{"path":"x","search":"a","replace":"b"}]}',
        b'{"summary":"x","files":[{"path":"x","content":"a"},{"path":"x","content":"b"}]}',
    ],
)
def test_malformed_and_ambiguous_responses(message):
    with pytest.raises(EvolveError):
        parse(message, {"x": b"aa"})


def test_edits_are_ordered_and_paths_can_repeat():
    response = {
        "summary": "x",
        "edits": [
            {"path": "x", "search": "a", "replace": "b"},
            {"path": "x", "search": "b", "replace": "c"},
        ],
    }
    assert parse(dumps(response).encode(), {"x": b"a"})[0] == {"x": b"c"}


def test_nested_fences_and_search_replace():
    files, _ = parse(b'````python path=x\ntext = "```"\n````\n', {"x": b"old"})
    assert files["x"] == b'text = "```"\n'
    files, _ = parse(
        b"x\n<<<<<<< SEARCH\nold\n=======\nnew\n>>>>>>> REPLACE\n", {"x": b"old\n"}
    )
    assert files["x"] == b"new\n"


def test_no_fallback_from_malformed_json_or_search():
    for response in (
        b'{"summary":"```\\nnew\\n```"}',
        b"<<<<<<< SEARCH\nold\n```\nnew\n```",
    ):
        with pytest.raises(EvolveError):
            parse(response, {"x": b"old\n"})
