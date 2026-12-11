from pathlib import Path

import pytest

from universal_evolve import engine, templates
from universal_evolve.formats import loads
from universal_evolve.recovery import open_run


@pytest.fixture
def task(tmp_path):
    path = tmp_path / "task"
    templates.init(path)
    return path


@pytest.fixture
def started(task, tmp_path):
    result = engine.start(task, tmp_path / "run", work_root=tmp_path / "work")
    store = open_run(Path(result["run"]))
    yield store
    store.close()


def start_run(task, tmp_path, name="run", **kwargs):
    result = engine.start(task, tmp_path / name, work_root=tmp_path / "work", **kwargs)
    return open_run(Path(result["run"]))


def message(content, *, path="solution.py", summary="test"):
    from universal_evolve.formats import dumps

    return dumps(
        {"summary": summary, "files": [{"path": path, "content": content}]}
    ).encode()


def improve(store):
    packet = engine.ask(store)
    return engine.tell(store, packet["id"], message=improved(store, packet["id"]))


def improved(store, pid, *, body=b"[x*x for x in values]"):
    """A message response that improves the packet's parent."""
    parent = engine.candidate_files(store, store.read()["packets"][pid]["parents"][0])[
        "solution.py"
    ]
    start = parent.index(b"# EVOLVE-BLOCK-START")
    end = parent.index(b"    # EVOLVE-BLOCK-END")
    content = parent[:start] + b"# EVOLVE-BLOCK-START\n    return " + body + b"\n"
    return message((content + parent[end:]).decode())


def json_file(path):
    return loads(path.read_bytes())


def toml_load(task):
    """The raw (not normalized) task configuration."""
    import tomllib

    return tomllib.loads((task / "evolve.toml").read_text())


def edit_task(task, change):
    """Apply ``change`` to the raw configuration and write it back."""
    from universal_evolve.formats import toml_dump

    config = toml_load(task)
    change(config)
    (task / "evolve.toml").write_text(toml_dump(config))
