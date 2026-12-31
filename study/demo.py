"""Replay the Fig. 3 decisions or the Fig. 4 recovery without launching a simulation."""
import argparse
import json
import math
import os
from pathlib import Path
import tempfile

from mtagent import campaign_manager
from study import run_downstream_strict_production as driver
from study import verify
from study.inputs import ROOT, command_digest, lammps_text


def decide(trace, step, origin):
    """Fit only the current window. No saved decisions are inputs to this function."""
    samples = verify.window(trace, step, driver.WINDOW_STEPS)
    fit = driver.fit_final(samples, step)
    failed = verify.failed_criteria(fit)
    # Use the study's fixed lower-RH block length, not the generic agent default.
    decision = campaign_manager.decide(
        {"status": "not_equilibrated" if failed else "equilibrated", "step_end": step},
        {"adaptive_extension": {"segment_size": driver.SEGMENT_STEPS}},
        max_total_steps_per_rh_override=driver.MAX_TOTAL_STEPS, rh_start_step=origin,
    )
    return dict(step=step, local_step=decision["elapsed_steps_current_rh"],
                changes={k: fit[k] for k in verify.FIELDS}, failed=failed,
                action=decision["action"], extra_steps=decision["next_segment_steps"]
                if decision["action"] == "continue_current_rh" else 0)


def replay(example):
    sid = "Mt_Na_LC040_N16" if example == "na" else "Mt_K_LC040_N16"
    states = verify.grouped("states.csv")
    runs = verify.grouped("segments.csv")
    key = sid, "0.3"
    state, = states[key]
    origin = int(state["origin"])
    trace = verify.load_trace(state, runs[key])
    checks = verify.grouped("checks.csv")[key]
    saved = {int(c["final_step"]): c for c in checks}
    verify.verify_segments(state, runs[key], states[sid, "0.9"][0])
    verify.verify_segments(states[sid, "0.1"][0], runs[sid, "0.1"], state)
    report = dict(mode="offline_replay", system_id=sid, rh=0.3, origin=origin,
                  series=state["series"], window_steps=driver.WINDOW_STEPS,
                  absolute_limits=verify.LIMITS, decisions=[])
    if example == "k":
        recovery = verify.verify_recovery(state, runs[key], checks)
        report["historical_pause"] = recovery
        step = recovery["pause_step"]
    else:
        step = origin + 26_000_000  # First panel in Fig. 3

    previews = {}
    while True:
        result = decide(trace, step, origin)
        action = result["action"]
        if action == "flag_for_manual_check":
            raise ValueError(f"RH step limit reached at {step}; review required")
        advance = action == "write_data_and_continue_next_rh"
        check = saved.get(step)
        verify.require(check and (check["passed"] == "True") == advance
                       and all(math.isclose(value, float(check[k]), abs_tol=1e-8)
                               for k, value in result["changes"].items()), ("fit", step))

        # Select the recorded successor only after computing the action.
        target = "0.1" if advance else "0.3"
        run, = [r for r in runs[sid, target] if int(r["start_step"]) == step]
        text = lammps_text(run)
        preview = text.replace(str(ROOT) + os.sep, "")
        verify.require(command_digest(preview) == run["commands_sha256"], ("commands", step))
        result.update(next_rh=float(target), read_restart=run["read_restart"], input=run["input"])
        report["decisions"].append(result)
        previews[run["input"]] = preview
        if advance:
            break
        step += result["extra_steps"]
        verify.require(step == int(run["retained_through"]), ("restart boundary", step))
    return report, previews


def show(report):
    print(f"Offline replay: {report['system_id']} at RH 0.3 (no simulation or LLM)")
    if "historical_pause" in report:
        pause = report["historical_pause"]
        print(f"Recorded pause: {pause['pause_step']:,} absolute steps. After correction, "
              f"only {pause['steps_at_current_rh']:,} count toward {driver.MAX_TOTAL_STEPS:,}.")
    print("Fitted changes over the last 1M steps: water counts (molecules), spacing (Å).")
    print("Limits: |change| < 5 for each count and < 0.1 Å for spacing.")
    print("   RH steps     Total   Interlayer   External   Spacing   Decision")
    for row in report["decisions"]:
        f = row["changes"]
        why = ", ".join(verify.FIELDS[key].replace("_", " ") for key in row["failed"])
        msg = f"Continue +{row['extra_steps']:,} ({why})" if why else "Accept; prepare RH 0.1"
        print(f"{row['local_step']:11,} {f['total']:9.3f} {f['interlayer']:12.3f}"
              f" {f['external']:10.3f} {f['basal']:9.3f}   {msg}")
    last = report["decisions"][-1]
    print(f"Next input: {last['input']} reads {Path(last['read_restart']).name}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("example", choices=("na", "k"), default="na", nargs="?")
    parser.add_argument("--out", type=Path, help="Keep decisions and input previews in a new directory")
    args = parser.parse_args()
    report, previews = replay(args.example)
    with tempfile.TemporaryDirectory() as tmp:
        dest = args.out or Path(tmp) / "demo"
        try:
            dest.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            parser.error(f"{dest} exists; choose a new output directory")
        (dest / "decisions.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
        for name, text in previews.items():
            if Path(name).name != name:
                raise ValueError(f"Expected an input filename, got {name!r}")
            (dest / (name + ".preview")).write_text("# Offline preview only; paths are illustrative.\n" + text)
        show(report)
        if args.out:
            print(f"Decisions and input previews: {dest}")
        else:
            print("Use --out NEW_DIR to keep decisions.json and input previews.")


if __name__ == "__main__":
    main()
