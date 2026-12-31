"""Recalculate the study results offline. Run from a source checkout."""
import csv
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import yaml

from mtagent import campaign_manager
from study import run_downstream_strict_production as driver
from study.inputs import ROOT, command_digest, generate, lammps_text

DATA = ROOT / "data/study"
FIELDS = {"total": "total_water", "interlayer": "interlayer_water",
          "external": "external_water", "basal": "basal_spacing"}
RH = ("0.9", "0.3", "0.1")
LIMITS = {"total": 5, "interlayer": 5, "external": 5, "basal": 0.1}


def require(condition, context):
    if not condition:
        raise ValueError(f"Study verification failed: {context}")


def rows(name):
    with (DATA / name).open(newline="") as f:
        return list(csv.DictReader(f))


def grouped(name):
    groups = defaultdict(list)
    for row in rows(name):
        groups[row["system_id"], row.get("rh", row.get("RH"))].append(row)
    return groups


def verify_models():
    with TemporaryDirectory() as tmp:
        dest = Path(tmp) / "inputs"
        inputs = generate(dest)
        models = rows("models.csv")
        require(len(models) == 5 and {m["system_id"] for m in models} == set(inputs), "models")
        for m in models:
            sid = m["system_id"]
            stem = dest / "examples" / sid / "claycode_inputs" / sid
            for ext in ("yaml", "csv"):
                text = stem.with_suffix("." + ext).read_text()
                values = yaml.safe_load(text) if ext == "yaml" else list(csv.reader(text.splitlines()))
                digest = hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()
                require(digest == m[ext + "_sha256"], (sid, ext))
            require(m["cation"] == inputs[sid]["cation"], sid)
            require(m["converted_passed"] == m["prepared_passed"] == "True", sid)
            for region in ("bottom", "interlayer", "top"):
                require(int(m[region]) == inputs[sid][f"target_{region}_ions"], (sid, region))
            require(int(m["ions"]) == inputs[sid]["total_cation_count"], sid)
            require(int(m["atoms"]) == int(m["clay_atoms"]) + int(m["ions"]) + 3*int(m["waters"]), sid)
            require(abs(float(m["net_charge_e"])) <= .004 + 1e-12, sid)
    return inputs


def verify_segments(state, runs, previous):
    sid, rh = state["system_id"], state["rh"]
    tag = driver.rh_tag(float(rh))
    origin = int(state["origin"])
    if previous is None:
        require(origin == 0 and rh == "0.9", sid)
        parent = f"examples/{sid}/inputs/restart.pre_gcmc.final"
    else:
        require(origin == int(previous["accepted_step"]) == int(runs[0]["start_step"]), (sid, rh))
        parent = previous["archived_restart"]
    require(len({r["input"] for r in runs}) == len(runs), ("duplicate run", sid, rh))
    for i, r in enumerate(runs):
        initial = i == 0
        require(r["input"].endswith("_initial") == initial, r)
        start, lo, end, stop = (int(r[k]) for k in
                                ("start_step", "gcmc_start", "executed_to", "retained_through"))
        if i:
            require(start == int(runs[i-1]["retained_through"]), r)
            parent = f"restart.gcmc_{tag}.{start}"
            if r["read_restart"].endswith(".final"):
                require(start == int(runs[i-1]["executed_to"]), r)
                parent = f"restart.gcmc_{tag}.final"
        require(r["read_restart"] == parent, r)
        require(lo - start == (10_000 if initial else 0) and lo < stop <= end, r)
        lengths = (100_000,) if initial else (1_000_000, 2_000_000)
        require(end-lo in (lengths if rh == "0.9" else (driver.SEGMENT_STEPS,)), r)
        require(math.isclose(float(r["p_h2o_atm"]), float(rh)*1011.71/101325), r)
        require(int(r["wall_seconds"]) > 0, r)
        require(command_digest(lammps_text(r)) == r["commands_sha256"], ("LAMMPS input", sid, r["input"]))
    require(int(state["accepted_step"]) == driver.step_from_restart_path(state["archived_restart"])
            == int(runs[-1]["retained_through"]), (sid, rh))


def failed_criteria(fit):
    return [key for key, limit in LIMITS.items() if not abs(fit[key]) < limit]


def stability(fit):
    """The four numerical tests in the archived analyze(), not the file/error guards."""
    return not failed_criteria(fit)


def window(trace, end, length):
    data = [r for r in trace if end-length <= r["step"] <= end]
    require(len(data) == length // 1000 + 1, ("incomplete window", end, length))
    return data


def load_trace(state, runs):
    end = int(state["accepted_step"])
    trace = [{k: float(v) for k, v in r.items()} for r in rows(state["series"])]
    steps = np.arange(int(runs[0]["gcmc_start"]), end+1, 1000)
    require(np.array_equal(steps, [r["step"] for r in trace]), state["series"])
    require(all(200 <= r["temp"] <= 500 and r["interlayer"] + r["external"] == r["total"]
                for r in trace), state["series"])
    return trace


def verify_trace(state, runs, checks, averages):
    end = int(state["accepted_step"])
    trace = load_trace(state, runs)
    require([int(c["final_step"]) for c in checks if c["passed"] == "True"] == [end], state)
    for check in checks:
        step = int(check["final_step"])
        data = window(trace, step, driver.WINDOW_STEPS)
        fit = driver.fit_final(data, step)
        for k in FIELDS:
            require(math.isclose(fit[k], float(check[k]), abs_tol=1e-8), (check, k, fit[k]))
        require(stability(fit) == (check["passed"] == "True"), check)
    lengths = [500000, 1000000, 2000000] if state["rh"] == "0.3" else [1000000]
    require(sorted(int(r["window_steps"]) for r in averages) == lengths, state)
    for ref in averages:
        length = int(ref["window_steps"])
        data = window(trace, end, length)
        require(int(ref["start_step"]) == end-length and int(ref["accepted_step"]) == end
                and int(ref["n_records"]) == len(data), ref)
        for k, field in FIELDS.items():
            x = np.array([r[k] for r in data])
            for name, value in (("mean", x.mean()), ("sd", x.std(ddof=1))):
                require(math.isclose(value, float(ref[f"{field}_{name}"]), abs_tol=1e-8), (ref, k))


def verify_recovery(state, runs, checks):
    event = json.loads((DATA / "recovery.json").read_text())
    pause = event["pause"]
    step = pause["final_step"]
    require(step == 60_100_000 and not pause["passed"] and not pause["fatal_errors"], pause)
    blocked, = [c for c in checks if c["blocked_reason"]]
    require(int(blocked["final_step"]) == step and
            blocked["blocked_reason"] == pause["blocked_reason"] == "max_total_steps_per_rh", blocked)
    for k in FIELDS:
        require(float(blocked[k]) == pause[f"final1m_delta_{k}_fit"], k)
    before, after = event["restart_observations"]
    require(all(before[k] == after[k] for k in ("step", *FIELDS)) and before["step"] == step, before)
    resumed = [r for r in runs if int(r["start_step"]) >= step]
    require(len(resumed) == 3 and resumed[0]["input"] + ".stdout" == after["source"], resumed)
    # Exercise the corrected budget logic, not the historical launcher.
    decision = campaign_manager.decide(
        {"status": "not_equilibrated", "step_end": step}, {},
        max_total_steps_per_rh_override=driver.MAX_TOTAL_STEPS, rh_start_step=int(state["origin"]),
    )
    elapsed = decision["elapsed_steps_current_rh"]
    require(elapsed == 18_000_000 and decision["action"] == "continue_current_rh", decision)
    return {"pause_step": step, "steps_at_current_rh": elapsed, "resumed_segments": len(resumed)}


def verify():
    inputs = verify_models()
    states, runs, checks, averages = (grouped(name + ".csv") for name in
                                      ("states", "segments", "checks", "averages"))
    expected = {(sid, h) for sid in inputs for h in RH}
    require(set(states) == set(runs) == set(checks) == set(averages) == expected, "state coverage")
    counts = dict.fromkeys(RH, 0)
    seconds = transitions = 0
    for sid in inputs:
        previous = None
        for h in RH:
            key = sid, h
            state, = states[key]
            group = runs[key]
            verify_segments(state, group, previous)
            verify_trace(state, group, checks[key], averages[key])
            transitions += int(previous is not None)
            seconds += sum(int(r["wall_seconds"]) for r in group)
            counts[h] += len(group)
            previous = state
    k = ("Mt_K_LC040_N16", "0.3")
    return dict(status="passed", models=len(inputs), accepted_states=len(states),
                transitions=transitions, segments_by_rh=counts, segments=sum(counts.values()),
                matched_lammps_inputs=sum(counts.values()),
                initial=len(states), continuations=sum(counts.values())-len(states),
                wall_seconds=seconds, combined_days=round(seconds/86400, 2),
                fit_windows=sum(map(len, checks.values())), averaging_windows=sum(map(len, averages.values())),
                recovery=verify_recovery(states[k][0], runs[k], checks[k]))


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
