#!/usr/bin/env python3
"""Historical lower-RH driver (corrected version). See study/README.md.

Only the direct entry point has been disabled. The original main() modifies
workspaces and requires the original restart archives. Do not run it here.
"""
from __future__ import annotations

import csv
import json
import math
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / "generated"
STATUS_PATH = GEN / "downstream_rh03_rh01_production_status.json"
LOG_PATH = GEN / "downstream_rh03_rh01_production_supervisor.log"

SYSTEMS = [
    "Mt_Na_LC040_N16",
    "Mt_K_LC040_N16",
    "Mt_Ca_LC040_N8",
    "Mt_Na_LC030_N12",
    "Mt_Na_LC050_N20",
]
RH09_FINAL = {
    "Mt_Na_LC040_N16": 8_100_000,
    "Mt_K_LC040_N16": 42_100_000,
    "Mt_Ca_LC040_N8": 10_200_000,
    "Mt_Na_LC030_N12": 9_100_000,
    "Mt_Na_LC050_N20": 12_100_000,
}
ION_EXPECTED = {
    "Mt_Na_LC040_N16": 16,
    "Mt_K_LC040_N16": 16,
    "Mt_Ca_LC040_N8": 8,
    "Mt_Na_LC030_N12": 12,
    "Mt_Na_LC050_N20": 20,
}

SEGMENT_STEPS = 2_000_000
WINDOW_STEPS = 1_000_000
MAX_TOTAL_STEPS = 60_000_000
MAX_SEGMENTS = 30
MAX_ACTIONS = 600
NP = 16
MIN_CHECK_SECONDS = 1800
MAX_CHECK_SECONDS = 7200

FATAL_REGEXES = [
    re.compile(r"\bERROR\b", re.I),
    re.compile(r"Lost atoms", re.I),
    re.compile(r"Out of range atoms", re.I),
    re.compile(r"SHAKE.*(fail|error|missing)", re.I),
    re.compile(r"\bnan\b", re.I),
    re.compile(r"segmentation fault", re.I),
    re.compile(r"\bkilled\b", re.I),
]


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except Exception:
        return str(path)


def write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text())


def log(message: str) -> None:
    line = f"[{now()}] {message}"
    print(line, flush=True)
    with LOG_PATH.open("a") as handle:
        handle.write(line + "\n")


def save(status: dict[str, Any]) -> None:
    write_json(STATUS_PATH, status)


def case_path(system: str) -> Path:
    return ROOT / f"case.{system}.yaml"


def rh_tag(rh: float) -> str:
    return f"rh{rh:.2f}".replace(".", "p")


def monitor_path(run_dir: Path, tag: str) -> Path:
    return run_dir / f"monitor_gcmc_{tag}.dat"


def restart_for_step(run_dir: Path, tag: str, step: int) -> Path:
    return run_dir / f"restart.gcmc_{tag}.{step}"


def step_from_restart_path(value: str | Path | None) -> int | None:
    if value is None:
        return None
    match = re.search(r"\.(\d+)$", str(value))
    return int(match.group(1)) if match else None


def parse_monitor(path: Path, expected_ions: int) -> tuple[list[dict[str, float]], list[dict[str, float]], int, int]:
    rows: list[dict[str, float]] = []
    seen: set[int] = set()
    duplicate_rows = 0
    malformed_rows = 0
    header: list[str] = []
    raw = path.read_bytes().replace(b"\x00", b"") if path.exists() else b""
    for line in raw.decode("utf-8", "ignore").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            parts = stripped.lstrip("#").split()
            if parts and parts[0] in ("Step", "TimeStep"):
                header = parts
            continue
        parts = stripped.split()
        if not parts or not re.match(r"^-?\d+(\.\d+)?$", parts[0]):
            malformed_rows += 1
            continue
        try:
            values = [float(part) for part in parts]
            if header and len(values) >= len(header):
                idx = {name: i for i, name in enumerate(header)}
                step = int(values[idx.get("Step", idx.get("TimeStep", 0))])
                total = values[idx["v_nwater_mol"]]
                inter = values[idx["v_nwat_inter"]]
                ext = values[idx["v_nwat_ext"]]
                basal = values[idx["v_basal_proxy"]]
                temp = values[idx.get("v_temp_inst", idx.get("Temp", 0))]
                ions = values[idx["v_nexchangeable_ions"]] if "v_nexchangeable_ions" in idx else float(expected_ions)
            elif len(values) >= 20:
                step = int(values[0])
                temp, total, inter, ext, ions, basal = values[1], values[7], values[8], values[11], values[12], values[19]
            elif len(values) >= 14:
                step = int(values[0])
                total, inter, ext, basal, temp, ions = values[1], values[2], values[5], values[6], values[12], float(expected_ions)
            else:
                malformed_rows += 1
                continue
        except Exception:
            malformed_rows += 1
            continue
        if step in seen:
            duplicate_rows += 1
        seen.add(step)
        rows.append(
            {
                "step": float(step),
                "temp": temp,
                "total": total,
                "interlayer": inter,
                "external": ext,
                "basal": basal,
                "ions": ions,
            }
        )
    rows.sort(key=lambda row: row["step"])
    dedup = {int(row["step"]): row for row in rows}
    unique = [dedup[step] for step in sorted(dedup)]
    return rows, unique, duplicate_rows, malformed_rows


def fit_final(unique: list[dict[str, float]], final_step: int) -> dict[str, float] | None:
    data = [row for row in unique if final_step - WINDOW_STEPS <= row["step"] <= final_step]
    if len(data) < 2:
        return None
    x = np.array([row["step"] for row in data], dtype=float)
    out: dict[str, float] = {"n_points": float(len(data))}
    for key in ("total", "interlayer", "external", "basal"):
        y = np.array([row[key] for row in data], dtype=float)
        out[key] = float(np.polyfit(x, y, 1)[0]) * WINDOW_STEPS
    return out


def fatal_hits(paths: list[Path], tail_bytes: int | None = None) -> list[str]:
    hits: list[str] = []
    for path in paths:
        if not path.exists():
            continue
        data = path.read_text(errors="ignore")
        if tail_bytes is not None:
            data = data[-tail_bytes:]
        for regex in FATAL_REGEXES:
            if regex.search(data):
                hits.append(f"{path.name}:{regex.pattern}")
    return hits


def analyze(system: str, rh: float, run_dir: Path) -> dict[str, Any]:
    tag = rh_tag(rh)
    expected_ions = ION_EXPECTED[system]
    rows, unique, duplicate_rows, malformed_rows = parse_monitor(monitor_path(run_dir, tag), expected_ions)
    if not unique:
        return {"passed": False, "reason": "no_monitor_rows", "fatal_errors": []}

    final_step = int(unique[-1]["step"])
    restart = restart_for_step(run_dir, tag, final_step)
    if not restart.exists():
        numeric_steps: list[int] = []
        for candidate in run_dir.glob(f"restart.gcmc_{tag}.*"):
            suffix = candidate.name.rsplit(".", 1)[-1]
            if suffix.isdigit():
                step = int(suffix)
                if step <= final_step:
                    numeric_steps.append(step)
        if numeric_steps:
            final_step = max(numeric_steps)
            restart = restart_for_step(run_dir, tag, final_step)
    final = next((row for row in reversed(unique) if int(row["step"]) <= final_step), unique[-1])
    final_step = int(final["step"])
    fit = fit_final(unique, final_step)
    if not restart.exists() and (run_dir / f"restart.gcmc_{tag}.final").exists():
        restart = run_dir / f"restart.gcmc_{tag}.final"
    ion_values = sorted({int(round(row["ions"])) for row in unique if not math.isnan(row["ions"])})
    temps = [row["temp"] for row in unique if not math.isnan(row["temp"])]
    water_sum_ok = all(abs(row["total"] - (row["interlayer"] + row["external"])) <= 0.5 for row in unique)
    monitor_continuous = all(b["step"] >= a["step"] for a, b in zip(rows, rows[1:]))
    fatal = fatal_hits([run_dir / "log.lammps", *run_dir.glob("*.stderr"), *run_dir.glob("*.stdout")])

    criteria = {
        "total": fit is not None and abs(fit["total"]) < 5,
        "interlayer": fit is not None and abs(fit["interlayer"]) < 5,
        "external": fit is not None and abs(fit["external"]) < 5,
        "basal": fit is not None and abs(fit["basal"]) < 0.1,
        "ion_count_stable": len(ion_values) == 1 and ion_values[0] == expected_ions,
        "fatal_errors_ok": not fatal,
        "temperature_sanity": bool(temps) and min(temps) >= 200 and max(temps) <= 500,
        "water_sum_consistency": water_sum_ok,
        "valid_restart": restart.exists(),
        "monitor_history_continuous": monitor_continuous,
        "partial_rows_ok": malformed_rows == 0,
    }
    return {
        "passed": all(criteria.values()),
        "criteria": criteria,
        "system_id": system,
        "rh": rh,
        "rh_tag": tag,
        "run_dir": rel(run_dir),
        "monitor": rel(monitor_path(run_dir, tag)),
        "source_restart_file": rel(restart) if restart.exists() else None,
        "final_step": final_step,
        "final_total_water": final["total"],
        "final_interlayer_water": final["interlayer"],
        "final_external_water": final["external"],
        "final_basal_spacing": final["basal"],
        "final1m_delta_total_fit": None if fit is None else fit["total"],
        "final1m_delta_interlayer_fit": None if fit is None else fit["interlayer"],
        "final1m_delta_external_fit": None if fit is None else fit["external"],
        "final1m_delta_basal_fit": None if fit is None else fit["basal"],
        "fit_points": None if fit is None else int(fit["n_points"]),
        "ion_values_seen": ion_values,
        "temperature_min": min(temps) if temps else None,
        "temperature_max": max(temps) if temps else None,
        "duplicate_monitor_rows": duplicate_rows,
        "partial_or_malformed_monitor_rows": malformed_rows,
        "fatal_errors": fatal,
    }


def strict_archive(system: str, rh: float, run_dir: Path, archive_dir: Path, source_restart: str) -> dict[str, Any]:
    tag = rh_tag(rh)
    result = analyze(system, rh, run_dir)
    if not result.get("passed"):
        raise RuntimeError(f"cannot archive non-passing {system} {tag}: {result}")
    archive_dir.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for src in [
        ROOT / result["source_restart_file"],
        monitor_path(run_dir, tag),
        run_dir / "run_status.json",
        run_dir / "initial_status.json",
        run_dir / "initial_status.preview.json",
        run_dir / "start_next_rh_status.preview.json",
        run_dir / "input_generation_status.json",
    ]:
        if src.exists():
            dest = archive_dir / src.name
            shutil.copy2(src, dest)
            copied.append(rel(dest))
    summary = dict(result)
    summary.update(
        {
            "analysis_status": "strict_passed",
            "equilibrium_status": "strict_passed",
            "source_label": "strict_downstream_production",
            "source_parent_restart": source_restart,
            "archived_restart": copied[0] if copied else result["source_restart_file"],
            "archived_monitor": rel(archive_dir / monitor_path(run_dir, tag).name),
            "copied_files": copied,
            "archived_at": now(),
        }
    )
    write_json(archive_dir / "summary.json", summary)
    lines = [
        f"# {system} {tag} strict archive",
        "",
        f"- Final step: {summary['final_step']}",
        f"- Total/interlayer/external water: {summary['final_total_water']} / {summary['final_interlayer_water']} / {summary['final_external_water']}",
        f"- Basal spacing: {summary['final_basal_spacing']}",
        f"- Final 1M fitted deltas: total={summary['final1m_delta_total_fit']}, inter={summary['final1m_delta_interlayer_fit']}, external={summary['final1m_delta_external_fit']}, basal={summary['final1m_delta_basal_fit']}",
        f"- Archived restart: {summary['archived_restart']}",
    ]
    (archive_dir / "summary.md").write_text("\n".join(lines) + "\n")
    return summary


def invalidate_old_downstream(status: dict[str, Any]) -> None:
    marker = {
        "status": "downstream_invalid_from_old_RH0.9",
        "reason": "Updated strict-passing RH0.9 archives supersede previous downstream RH0.3/RH0.1 states.",
        "marked_at": now(),
    }
    for system in SYSTEMS:
        for rel_dir in ("rh_0p30", "rh_0p10", "states/rh_0p30", "states/rh_0p10"):
            path = ROOT / "examples" / system / rel_dir
            if path.exists():
                marker_path = path / "downstream_invalid_from_old_RH0p9.json"
                write_json(marker_path, marker)
                status.setdefault("invalidated_old_downstream", []).append(rel(marker_path))


def refresh_rh09_archives(status: dict[str, Any]) -> None:
    rh09_csv = GEN / "rh09_final1m_continuation_summary.csv"
    rows = {row.get("system_id", row.get("system")): row for row in csv.DictReader(rh09_csv.open())}
    for system in SYSTEMS:
        row = rows[system]
        final_step = int(float(row["final_step"]))
        if final_step != RH09_FINAL[system] or str(row.get("passed")).lower() != "true":
            raise RuntimeError(f"RH0.9 strict source mismatch for {system}: {row}")
        src_restart = ROOT / row.get("source_restart_file", row.get("final_restart", ""))
        src_monitor = ROOT / row.get("source_monitor_file", f"examples/{system}/rh_0p90/monitor_gcmc_rh0p90.dat")
        if not src_restart.exists() or not src_monitor.exists():
            raise FileNotFoundError(f"Missing RH0.9 strict source for {system}")
        archive_dir = ROOT / "examples" / system / "states" / "rh_0p90_strict_pass"
        archive_dir.mkdir(parents=True, exist_ok=True)
        restart_dest = archive_dir / src_restart.name
        monitor_dest = archive_dir / src_monitor.name
        shutil.copy2(src_restart, restart_dest)
        shutil.copy2(src_monitor, monitor_dest)
        summary = {
            "system_id": system,
            "rh": 0.9,
            "rh_tag": "rh0p90",
            "analysis_status": "strict_passed",
            "equilibrium_status": "strict_passed",
            "final_step": final_step,
            "final_total_water": float(row["final_total_water"]),
            "final_interlayer_water": float(row["final_interlayer_water"]),
            "final_external_water": float(row["final_external_water"]),
            "final_basal_spacing": float(row["final_basal_spacing"]),
            "archived_restart": rel(restart_dest),
            "archived_monitor": rel(monitor_dest),
            "source_summary_csv": rel(rh09_csv),
            "refreshed_at": now(),
        }
        write_json(archive_dir / "summary.json", summary)
        (archive_dir / "summary.md").write_text(
            f"# {system} RH0.9 strict pass\n\n"
            f"- Final step: {final_step}\n"
            f"- Archived restart: {rel(restart_dest)}\n"
        )
        status.setdefault("rh09_sources", {})[system] = summary


def generate_start_input(system: str, rh: float, run_dir: Path, from_state: Path) -> Path:
    cmd = [
        sys.executable,
        "mtagent/start_next_rh.py",
        "--case",
        str(case_path(system)),
        "--from-state",
        str(from_state),
        "--rh",
        str(rh),
        "--run-dir",
        str(run_dir),
        "--dry-run",
        "--segment-steps-override",
        str(SEGMENT_STEPS),
    ]
    proc = subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True)
    data = json.loads(proc.stdout)
    return Path(data["input_file"])


def generate_continue_input(system: str, rh: float, run_dir: Path, restart: Path) -> Path:
    decision = run_dir / "manager_decision.strict_continue.json"
    write_json(
        decision,
        {
            "action": "continue_current_rh",
            "next_segment_steps": SEGMENT_STEPS,
            "reason": "Strict paper final-window criteria not yet satisfied.",
            "generated_at": now(),
        },
    )
    cmd = [
        sys.executable,
        "mtagent/generate_gcmc_input.py",
        "--case",
        str(case_path(system)),
        "--run-dir",
        str(run_dir),
        "--decision",
        str(decision),
        "--restart",
        str(restart),
        "--rh",
        str(rh),
        "--segment-steps-override",
        str(SEGMENT_STEPS),
    ]
    subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True)
    data = read_json(run_dir / "input_generation_status.json")
    return Path(data["input_file"])


def estimate_seconds(run_dir: Path, default: float = 8400.0) -> float:
    run_status = run_dir / "run_status.json"
    if run_status.exists():
        try:
            data = read_json(run_status)
            if data.get("return_code") == 0 and data.get("elapsed_seconds"):
                return max(MIN_CHECK_SECONDS, float(data["elapsed_seconds"]))
        except Exception:
            pass
    return default


def run_lammps_segment(status: dict[str, Any], system: str, rh: float, run_dir: Path, input_file: Path) -> None:
    tag = rh_tag(rh)
    input_name = input_file.name
    cmd = [
        sys.executable,
        "mtagent/local_runner.py",
        "--case",
        str(case_path(system)),
        "--run-dir",
        str(run_dir),
        "--input",
        input_name,
        "--np",
        str(NP),
    ]
    log(f"START {system} {tag} {input_name}")
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    check_sleep = max(MIN_CHECK_SECONDS, min(MAX_CHECK_SECONDS, int(0.6 * estimate_seconds(run_dir))))
    last_size = -1
    while proc.poll() is None:
        status["current_run"] = {
            "system": system,
            "rh": tag,
            "run_dir": rel(run_dir),
            "input": input_name,
            "pid": proc.pid,
            "last_check": now(),
            "next_check_seconds": check_sleep,
        }
        save(status)
        time.sleep(check_sleep)
        log_path = run_dir / "log.lammps"
        size = log_path.stat().st_size if log_path.exists() else 0
        hits = fatal_hits([run_dir / "log.lammps", *run_dir.glob("*.stderr")], tail_bytes=80_000)
        growth = "NA" if last_size < 0 else str(size - last_size)
        log(f"CHECK {system} {tag} {input_name}: alive={proc.poll() is None} log_size={size} growth={growth} fatal_hits={hits}")
        last_size = size
        if hits and proc.poll() is None:
            proc.terminate()
            time.sleep(20)
            if proc.poll() is None:
                proc.kill()
            raise RuntimeError(f"fatal keywords during {system} {tag}: {hits}")
    output = proc.communicate()[0] or ""
    if output.strip():
        log(output.strip()[-3000:])
    if proc.returncode != 0:
        raise RuntimeError(f"LAMMPS/local_runner failed for {system} {tag} {input_name}: rc={proc.returncode}")
    status.pop("current_run", None)
    save(status)


def pending_input(run_dir: Path, tag: str) -> Path | None:
    candidates = sorted(run_dir.glob(f"in.gcmc_{tag}_segment_*"))
    for path in candidates:
        if path.name.endswith((".stdout", ".stderr")):
            continue
        if not path.is_file():
            continue
        if not (run_dir / f"{path.name}.stdout").exists() and not (run_dir / f"{path.name}.stderr").exists():
            return path
    return None


def completed_input_count(run_dir: Path) -> int:
    return len([p for p in run_dir.glob("in.gcmc_*") if not p.name.endswith((".stdout", ".stderr"))])


def run_rh_until_pass(status: dict[str, Any], system: str, rh: float, run_dir: Path, from_state: Path, source_restart: str) -> dict[str, Any]:
    tag = rh_tag(rh)
    rh_start_step = step_from_restart_path(source_restart) or 0
    actions_for_rh = len(status.get("checks", {}).get(system, {}).get(tag, []))
    input_file: Path | None = None
    if not monitor_path(run_dir, tag).exists():
        input_file = generate_start_input(system, rh, run_dir, from_state)
    while True:
        if monitor_path(run_dir, tag).exists():
            result = analyze(system, rh, run_dir)
            final_step_for_budget = int(result.get("final_step", 0))
            result["rh_start_step"] = rh_start_step
            result["elapsed_steps_current_rh"] = max(0, final_step_for_budget - rh_start_step)
            result["max_total_steps_per_rh"] = MAX_TOTAL_STEPS
            prior = status.setdefault("checks", {}).setdefault(system, {}).setdefault(tag, [])
            if not prior or prior[-1].get("final_step") != result.get("final_step"):
                prior.append(result)
                save(status)
            log(
                f"ANALYZE {system} {tag}: step={result.get('final_step')} passed={result.get('passed')} "
                f"deltas={[result.get(k) for k in ['final1m_delta_total_fit','final1m_delta_interlayer_fit','final1m_delta_external_fit','final1m_delta_basal_fit']]}"
            )
            if result.get("passed"):
                archive_dir = ROOT / "examples" / system / "states" / run_dir.name
                summary = strict_archive(system, rh, run_dir, archive_dir, source_restart)
                status.setdefault("archives", {}).setdefault(system, {})[tag] = summary
                save(status)
                return result
            if result["elapsed_steps_current_rh"] >= MAX_TOTAL_STEPS:
                result["blocked_reason"] = "max_total_steps_per_rh"
                return result
            restart = ROOT / result["source_restart_file"] if result.get("source_restart_file") else restart_for_step(run_dir, tag, int(result["final_step"]))
            input_file = pending_input(run_dir, tag) or generate_continue_input(system, rh, run_dir, restart)
        if actions_for_rh >= MAX_SEGMENTS:
            result = analyze(system, rh, run_dir)
            result["blocked_reason"] = "max_segments_per_rh"
            return result
        if status.get("actions", 0) >= MAX_ACTIONS:
            result = analyze(system, rh, run_dir)
            result["blocked_reason"] = "max_actions"
            return result
        if input_file is None:
            input_file = generate_continue_input(system, rh, run_dir, ROOT / analyze(system, rh, run_dir)["source_restart_file"])
        run_lammps_segment(status, system, rh, run_dir, input_file)
        status["actions"] = int(status.get("actions", 0)) + 1
        actions_for_rh += 1
        input_file = None
        save(status)


def write_outputs(status: dict[str, Any]) -> None:
    rows: list[dict[str, Any]] = []
    for system in SYSTEMS:
        for tag, rh in (("rh0p30", 0.30), ("rh0p10", 0.10)):
            checks = status.get("checks", {}).get(system, {}).get(tag, [])
            if not checks:
                continue
            result = checks[-1]
            rows.append(
                {
                    "system_id": system,
                    "rh": rh,
                    "rh_tag": tag,
                    "passed": result.get("passed"),
                    "blocked_reason": result.get("blocked_reason", ""),
                    "final_step": result.get("final_step"),
                    "final_total_water": result.get("final_total_water"),
                    "final_interlayer_water": result.get("final_interlayer_water"),
                    "final_external_water": result.get("final_external_water"),
                    "final_basal_spacing": result.get("final_basal_spacing"),
                    "final1m_delta_total_fit": result.get("final1m_delta_total_fit"),
                    "final1m_delta_interlayer_fit": result.get("final1m_delta_interlayer_fit"),
                    "final1m_delta_external_fit": result.get("final1m_delta_external_fit"),
                    "final1m_delta_basal_fit": result.get("final1m_delta_basal_fit"),
                    "continuation_segments": len(checks),
                    "ion_count_stable": result.get("criteria", {}).get("ion_count_stable"),
                    "fatal_errors": ";".join(result.get("fatal_errors", [])),
                    "source_restart_file": result.get("source_restart_file"),
                }
            )
    if not rows:
        return
    csv_path = GEN / "final_rh03_rh01_production_summary.csv"
    with csv_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    md = [
        "# Final RH0.3/RH0.1 production summary",
        "",
        "| system | rh | passed | final step | total | inter | ext | basal | d_total | d_inter | d_ext | d_basal | segments | fatal |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in rows:
        keys = [
            "system_id",
            "rh",
            "passed",
            "final_step",
            "final_total_water",
            "final_interlayer_water",
            "final_external_water",
            "final_basal_spacing",
            "final1m_delta_total_fit",
            "final1m_delta_interlayer_fit",
            "final1m_delta_external_fit",
            "final1m_delta_basal_fit",
            "continuation_segments",
            "fatal_errors",
        ]
        md.append("| " + " | ".join(str(row.get(key, "")) for key in keys) + " |")
    (GEN / "final_rh03_rh01_production_summary.md").write_text("\n".join(md) + "\n")


def main() -> None:
    status = {
        "started_at": now(),
        "resume_driver": rel(Path(__file__)),
        "actions": 0,
        "systems": SYSTEMS,
        "segment_steps": SEGMENT_STEPS,
        "max_actions": MAX_ACTIONS,
        "invalidated_old_downstream": [],
        "checks": {},
        "archives": {},
    }
    save(status)
    invalidate_old_downstream(status)
    refresh_rh09_archives(status)
    save(status)
    for system in SYSTEMS:
        rh09_state = ROOT / "examples" / system / "states" / "rh_0p90_strict_pass"
        rh09_restart = read_json(rh09_state / "summary.json")["archived_restart"]
        rh03_run = ROOT / "examples" / system / "rh_0p30_from_strict_rh09"
        rh03 = run_rh_until_pass(status, system, 0.30, rh03_run, rh09_state, rh09_restart)
        if not rh03.get("passed"):
            log(f"BLOCK {system} rh0p30: {rh03.get('blocked_reason')}")
            continue
        rh03_state = ROOT / "examples" / system / "states" / "rh_0p30_from_strict_rh09"
        rh03_restart = read_json(rh03_state / "summary.json")["archived_restart"]
        rh01_run = ROOT / "examples" / system / "rh_0p10_from_strict_rh03"
        rh01 = run_rh_until_pass(status, system, 0.10, rh01_run, rh03_state, rh03_restart)
        if not rh01.get("passed"):
            log(f"BLOCK {system} rh0p10: {rh01.get('blocked_reason')}")
    status["finished_at"] = now()
    status["status"] = "completed"
    save(status)
    write_outputs(status)
    log("DOWNSTREAM PRODUCTION DRIVER DONE")


if __name__ == "__main__":
    raise SystemExit("Archived driver. From the repository root use: python -m study.verify")
