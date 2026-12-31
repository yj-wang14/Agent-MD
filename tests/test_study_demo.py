"""The demo must work in a source checkout without simulation software."""
import json
import subprocess
import sys

import pytest

from study import demo, verify
from study.inputs import ROOT, command_digest


@pytest.mark.parametrize("example,local,failed_at_start,accepted", [
    ("na", [26, 28, 30], ["basal"], 38_100_000),
    ("k", [18, 20, 22, 24], ["total", "interlayer"], 66_100_000),
])
def test_replay(example, local, failed_at_start, accepted, monkeypatch, tmp_path):
    def no_launch(*args, **kwargs):
        pytest.fail("Offline replay must not start a process")

    monkeypatch.setattr(subprocess, "Popen", no_launch)
    dest = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["demo", example, "--out", str(dest)])
    demo.main()
    report = json.loads((dest / "decisions.json").read_text())
    decisions = report["decisions"]
    assert [d["local_step"] for d in decisions] == [n * 1_000_000 for n in local]
    assert decisions[0]["failed"] == failed_at_start
    if example == "na":
        assert decisions[1]["failed"] == ["total"]
    else:
        assert report["historical_pause"]["pause_step"] == decisions[0]["step"] == 60_100_000
    for d in decisions[:-1]:
        assert d["action"] == "continue_current_rh"
        assert d["extra_steps"] == 2_000_000 and d["next_rh"] == 0.3
    last = decisions[-1]
    assert last["step"] == accepted and not last["failed"]
    assert last["action"] == "write_data_and_continue_next_rh"
    assert last["next_rh"] == 0.1 and last["extra_steps"] == 0
    assert last["read_restart"].endswith(f"/restart.gcmc_rh0p30.{accepted}")
    hashes = {run["input"]: run["commands_sha256"] for run in verify.rows("segments.csv")
              if run["system_id"] == report["system_id"]}
    for d in decisions:
        text = (dest / (d["input"] + ".preview")).read_text()
        assert str(ROOT) not in text
        assert command_digest(text) == hashes[d["input"]]


def test_decision_depends_on_current_window_and_rh_budget():
    step = 60_100_000
    trace = [dict(step=i, total=100, interlayer=60, external=40, basal=12)
             for i in range(step - 1_000_000, step + 1, 1000)]
    assert demo.decide(trace, step, 42_100_000)["failed"] == []
    for row in trace:
        row["basal"] += (row["step"] - step) / 5_000_000
    assert demo.decide(trace, step, 42_100_000)["failed"] == ["basal"]
    assert demo.decide(trace, step, 0)["action"] == "flag_for_manual_check"


def test_demo_refuses_existing_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["demo", "--out", str(tmp_path)])
    with pytest.raises(SystemExit) as exc:
        demo.main()
    assert exc.value.code == 2
    assert not list(tmp_path.iterdir())
