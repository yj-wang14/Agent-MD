"""No LAMMPS, ClayCode, MPI or LLM is needed for these checks."""
import hashlib
import json
import subprocess

import pytest

from study.inputs import ROOT, command_digest, generate
from study.verify import FIELDS, stability, verify, window


def test_study_offline(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("The study check must not launch an external process")

    monkeypatch.setattr(subprocess, "Popen", unexpected)
    result = verify()
    assert result["models"] == 5
    assert result["accepted_states"] == result["initial"] == 15
    assert result["transitions"] == 10
    assert result["segments_by_rh"] == {"0.9": 57, "0.3": 54, "0.1": 15}
    assert result["segments"] == result["matched_lammps_inputs"] == 126
    assert result["continuations"] == 111
    assert result["wall_seconds"] == 653521
    assert result["fit_windows"] == 73
    assert result["averaging_windows"] == 25
    assert result["recovery"]["steps_at_current_rh"] == 18_000_000


@pytest.mark.parametrize("key", FIELDS)
def test_strict_limits(key):
    fit = dict.fromkeys(FIELDS, 0.0)
    limit = 0.1 if key == "basal" else 5
    for sign in (-1, 1):
        fit[key] = sign * limit
        assert not stability(fit)
        fit[key] = sign * (limit - 1e-7)
        assert stability(fit)


def test_missing_window_sample():
    with pytest.raises(ValueError, match="incomplete window"):
        window([{"step": 0}, {"step": 2000}], 2000, 2000)


def test_restart_name_is_significant():
    a = command_digest("read_restart run/x.100\nrun 100")
    assert a == command_digest("# comment\nread_restart  other/x.100\nrun  100")
    assert a != command_digest("read_restart run/x.200\nrun 100")


def test_existing_output_directory_is_protected(tmp_path):
    with pytest.raises(FileExistsError):
        generate(tmp_path)


def test_replay_evidence_bytes():
    bundle, = (ROOT / "data/historical_replay").rglob("evidence_bundle.json")
    for entry in json.loads(bundle.read_text())["files"]:
        data = (bundle.parent / entry["evidence_path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"]
