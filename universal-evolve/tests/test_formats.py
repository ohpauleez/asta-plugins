import hashlib
import os
import struct

import pytest
from hypothesis import given
from hypothesis import strategies as st

from universal_evolve.errors import EvolveError
from universal_evolve.formats import (
    candidate_paths,
    dumps,
    identity,
    loads,
    path_name,
    read_tree,
    text,
    toml_dump,
)


@pytest.mark.parametrize(
    "value",
    [
        b"NaN",
        b"Infinity",
        b"-Infinity",
        b"9007199254740993",
        b'{"a":1,"a":2}',
        b'"\xff"',
        b"\xef\xbb\xbf{}",
        b'"\\ud800"',
    ],
)
def test_strict_json(value):
    with pytest.raises(EvolveError):
        loads(value)


@pytest.mark.parametrize(
    "path", ["../x", "/x", "x//y", "x/./y", "x/../y", "a\\b", "", "x y", "a" * 256]
)
def test_paths(path):
    with pytest.raises(EvolveError):
        path_name(path)


def test_case_and_directory_collisions():
    for paths in (["A.py", "a.py"], ["a", "a/b"]):
        with pytest.raises(EvolveError):
            candidate_paths(paths)


@given(st.binary(max_size=2000), st.binary(max_size=2000))
def test_identity_exact_bytes(a, b):
    expected = hashlib.sha256(b"universal-evolve/candidate-id/1\n")
    for name, content in ((b"a.py", a), (b"z.py", b)):
        expected.update(
            struct.pack(">Q", len(name))
            + name
            + struct.pack(">Q", len(content))
            + content
        )
    assert identity({"z.py": b, "a.py": a}) == expected.hexdigest()


def test_triple_quoted_identity_regression():
    assert identity({"x.py": b'x="""hello\nworld"""\n'}) != identity(
        {"x.py": b'x="""hello world"""\n'}
    )


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "fifo", "directory_link"])
def test_tree_rejects_all_special_files_even_unpermitted(tmp_path, kind):
    (tmp_path / "good").write_bytes(b"good")
    bad = tmp_path / "ignored"
    if kind == "symlink":
        bad.symlink_to("good")
    elif kind == "hardlink":
        os.link(tmp_path / "good", bad)
    elif kind == "fifo":
        os.mkfifo(bad)
    else:
        bad.symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(EvolveError):
        read_tree(tmp_path, ["good"], 10)


def test_unpermitted_file_is_not_opened(tmp_path, monkeypatch):
    from universal_evolve import formats

    (tmp_path / "good").write_bytes(b"good")
    (tmp_path / "ignored").write_bytes(b"secret")
    original, opened = formats.read_regular, []

    def spy(root, path, limit):
        opened.append(path)
        return original(root, path, limit)

    monkeypatch.setattr(formats, "read_regular", spy)
    assert read_tree(tmp_path, ["good"], 10) == ({"good": b"good"}, ["ignored"])
    assert opened == ["good"]


def test_toml_round_trip():
    import tomllib

    data = {
        "x": True,
        "list": [{"weight": 1.5, "name": "x"}],
        "nested": {"x.y": [1, "abc"]},
    }
    assert tomllib.loads(toml_dump(data)) == data
    assert loads(dumps(data)) == data
    assert text(b"x\r\n") == "x\r\n"
