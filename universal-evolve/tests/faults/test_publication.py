import os
import subprocess
import sys

import pytest

from universal_evolve import engine
from universal_evolve.formats import loads
from universal_evolve.projector import replay, sync
from universal_evolve.recovery import open_run
from universal_evolve.store import check

SCRIPT = r"""
import os, sys
from pathlib import Path
from universal_evolve import engine
from universal_evolve.formats import publish_files
from universal_evolve.projector import sync
from universal_evolve.recovery import open_run, publication, recover

store = open_run(Path(sys.argv[1]))
point = sys.argv[2]
if point in {"during_launch", "after_launch_before_finish_tx", "during_reclaim"}:
    packet = engine.ask(store)
    from universal_evolve.formats import dumps
    seed = engine.candidate_files(store, "c-000001")["solution.py"]
    response = dumps({"summary":"test", "files":[{"path":"solution.py", "content":seed.replace(b"list(values)", b"[x*x for x in values]").decode()}]}).encode()
    result = engine.tell(store, packet["id"], message=response, no_wait=True)
    if point == "during_reclaim":
        key = result["candidate"]
        store.acquire(key)
        with store.tx("simulated_crash") as state:
            state["claims"][key]["owner"]["start"] = "dead"
        os.environ["ASTA_EVOLVE_FAULT"] = point
        recover(store)
    else:
        os.environ["ASTA_EVOLVE_FAULT"] = point
        engine.work(store)
else:
    cid = store.allocate("c")
    files = engine.candidate_files(store, "c-000001")
    with publication(store):
        if point == "after_content_write":
            os.environ["ASTA_EVOLVE_FAULT"] = point
        publish_files(store.path / "candidates" / cid, {"files/"+p:b for p,b in files.items()})
        candidate = engine._candidate(store, cid, files)
        if point != "mid_projection":
            os.environ["ASTA_EVOLVE_FAULT"] = point
        with store.tx("candidate_created") as state:
            state["candidates"][cid] = candidate
            store.reserve_claim(state, cid, cid)
        os.environ["ASTA_EVOLVE_FAULT"] = point
        sync(store)
raise SystemExit("fault hook was not reached")
"""


@pytest.mark.parametrize(
    "point",
    [
        "after_content_write",
        "before_commit",
        "after_commit_before_projection",
        "mid_projection",
        "during_launch",
        "after_launch_before_finish_tx",
        "during_reclaim",
    ],
)
def test_crash_rebuilds_committed_state(started, point):
    child = subprocess.run(
        [sys.executable, "-c", SCRIPT, str(started.path), point],
        capture_output=True,
        timeout=30,
        env={k: v for k, v in os.environ.items() if k != "ASTA_EVOLVE_FAULT"},
    )
    assert child.returncode == 91, child.stderr.decode()
    recovered = open_run(started.path)
    try:
        engine.work(recovered)
        sync(recovered, rebuild=True)
        state = recovered.read()
        assert state == replay(recovered.events())
        check(state)
        assert state["run"]["status"] != "failed"
        for candidate in state["candidates"].values():
            assert (started.path / "candidates" / candidate["id"] / "files").is_dir()
        for launch in state["launches"].values():
            if launch.get("content_present", True):
                assert (started.path / "launches" / launch["id"]).is_dir()
        record = loads((started.path / "run.json").read_bytes())
        assert record["projection_seq"] == recovered.events()[-1]["seq"]
    finally:
        recovered.close()


def test_missing_committed_content_fails_closed(started):
    source = started.path / "candidates/c-000001"
    source.rename(started.path / "saved-candidate")
    from universal_evolve.recovery import recover

    recover(started)
    assert started.read()["run"]["status"] == "failed"
    assert started.read()["run"]["stop_reason"] == "content_missing"
