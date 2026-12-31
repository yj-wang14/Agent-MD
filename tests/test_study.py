"""No LAMMPS, ClayCode, MPI or LLM is needed for these checks."""
import hashlib
import json
from pathlib import Path
import subprocess

import pytest

from mtagent import prepare_case, run_claycode
from study.inputs import CAMPAIGN, ROOT, command_digest, generate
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


def test_distributed_case_paths(tmp_path):
    # Preview both stages without requiring ClayCode or privately supplied files.
    models = generate(tmp_path / "model-inputs")
    for sid in models:
        path = CAMPAIGN.parent / "cases" / f"case.{sid}.yaml"
        cfg = prepare_case.load_case_yaml(path)
        builder = run_claycode.build_plan(cfg, path)
        inputs = prepare_case.build_plan(cfg, path, ROOT)["inputs"]
        for key in ("input_yaml", "exp_csv"):
            assert (tmp_path / builder[key].relative_to(ROOT)).is_file()
        for ext in ("gro", "top"):
            raw = CAMPAIGN.parent / "work" / sid / "raw" / f"{sid}_5_4.{ext}"
            assert builder["destination_" + ext] == Path(inputs["raw_" + ext]) == raw
        clayff = Path(inputs["forcefield_file"])
        assert clayff == CAMPAIGN.parent / "templates/clayff-paper-2021"
        assert clayff.is_file()
        assert Path(inputs["molecule_template"]).is_file()
        assert inputs["spce_source"] == inputs["molecule_template"]


def test_replay_evidence_bytes():
    bundle, = (ROOT / "data/historical_replay").rglob("evidence_bundle.json")
    for entry in json.loads(bundle.read_text())["files"]:
        data = (bundle.parent / entry["evidence_path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"]
