"""Exercise only the ClayCode input-writing stage, never the builder."""
import argparse
import hashlib
import json
from pathlib import Path

from mtagent import generate_gcmc_input, plan_campaign, run_campaign, run_initial

ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN = ROOT / "campaigns/montmorillonite_desorption/campaign.yaml"


def lammps_text(run):
    """Render one recorded segment in memory. Referenced restarts need not exist."""
    sid, rh = run["system_id"], float(run["rh"])
    case = CAMPAIGN.parent / "cases" / f"case.{sid}.yaml"
    cfg = plan_campaign.load_yaml(case)
    template = (case.parent / cfg["water"]["molecule_template"]).resolve()
    cfg["water"]["molecule_template"] = str(template)
    folder = ROOT / "examples" / sid
    steps = int(run["executed_to"]) - int(run["gcmc_start"])
    source = Path(run["read_restart"])
    if run["input"].endswith("_initial"):
        text, *_ = run_initial.generate_initial_input(
            case_cfg=cfg, repo_root=ROOT, run_dir=folder, start_source=ROOT / source,
            start_source_kind="equilibration_restart" if rh == .9 else "archived_restart",
            groups_regions=folder / "inputs" / f"{sid}_groups_regions.inc",
            molecule_template=template,
            rh=rh, segment_steps_override=steps,
        )
        return text
    return generate_gcmc_input.generate_input(
        case_cfg=cfg, decision={"next_segment_steps": steps}, run_dir=folder,
        restart_file=source, output_input=folder / run["input"], rh=rh,
        segment_steps_override=steps,
    )


def command_digest(text):
    """Ignore comments, whitespace and installation directories, not restart names."""
    commands = []
    for line in text.splitlines():
        tokens = line.split("#", 1)[0].split()
        if tokens:
            if tokens[0] in ("read_restart", "include", "molecule"):
                tokens[-1] = Path(tokens[-1]).name
            commands.append(tokens)
    return hashlib.sha256(json.dumps(commands).encode()).hexdigest()


def generate(dest: Path):
    cfg = plan_campaign.load_yaml(CAMPAIGN)
    for key in ("claycode_yaml", "claycode_csv"):
        cfg["templates"][key] = str(ROOT / cfg["templates"][key])
    dest = dest.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    plan = plan_campaign.make_plan(CAMPAIGN, base_dir=ROOT)
    result = {}
    for task in plan["planned_tasks"]:
        if task["stage"] != "plan_claycode_inputs":
            continue
        sid = task["system_id"]
        run_campaign.execute_plan_claycode_inputs(
            campaign_cfg=cfg, plan=plan, task=task, campaign_path=CAMPAIGN,
            base_dir=dest, force=False,
        )
        model = run_campaign.campaign_system_config(cfg, sid)
        expected = run_campaign.expected_planner_metadata(cfg, model)
        if not run_campaign.planner_outputs_match(task, dest, expected):
            raise ValueError(f"Input metadata mismatch: {sid}")
        result[sid] = expected
    if len(result) != len(cfg["systems"]):
        raise ValueError("Incomplete set of system inputs")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="A new output directory")
    print(json.dumps(generate(parser.parse_args().destination), indent=2))
