# Agent-MD

**Selective use of large language models for sustained automation of molecular simulation workflows**

How long should a simulation run, and when can the next one start? In this
montmorillonite study, the answer depended on the water populations and basal
spacing measured along each trajectory. The researchers selected the systems and
approved the criteria. A large language model (LLM) helped design and implement
the workflow and reviewed progress intermittently. The Python campaign agent
prepared inputs, ran simulations and made routine continuation decisions.

This repository contains the framework, the study-specific analysis and
production code, and numerical records for five systems at three relative
humidities (RH). The [study guide](study/README.md) maps the paper to the code
and data. The [earlier preprint](https://doi.org/10.48550/arXiv.2608.07637)
uses a different title and figure numbering.

## Try a decision from the paper

Use Python 3.10 or newer. From the root of a **source checkout**, in a new
virtual environment:

```bash
python -m pip install -e ".[dev]"
python -m study.demo
```

**When can Na–LC0.4 move from RH 0.3 to 0.1?** The [demo](study/demo.py)
fits the last million steps of each recorded window in Fig. 3. It uses the
four fitted changes together. The step counter here starts at RH 0.3.

| Steps at RH 0.3 | What the fit shows | Decision |
| ---: | --- | --- |
| 26 million | Basal spacing changes by −0.181 Å; the limit is 0.1 Å in magnitude. | Continue for 2 million steps |
| 28 million | Spacing now passes, but the total water count changes by +5.10 molecules; the limit is 5. | Continue for 2 million steps |
| 30 million | All four changes are below their limits. | Accept and prepare the RH 0.1 input |

Run `python -m study.demo k` for the K–LC0.4 pause in Fig. 4. It shows why
the corrected step counter allowed another segment, then follows the three
extensions to acceptance. Both examples run offline using the published
time series. They do not launch LAMMPS, call an LLM or need restart files.

Add `--out demo-na` or `--out demo-k` to keep `decisions.json` and the
LAMMPS input **previews** in a new directory. For a real simulation segment
use the [restart examples](study/checkpoints.md) instead.

## Check the study offline

```bash
python -m study.verify
python -m pytest -q -rs
```

Once dependencies are installed, these checks require no network connection,
LLM, API key, ClayCode or LAMMPS. The verifier uses temporary files and prints
a JSON summary. Expect **5 models, 15 accepted states, 10 RH transitions and
126 contributing simulation segments** (653,521 seconds of combined runtime).

The verifier regenerates the five ClayCode input pairs and the LAMMPS commands
for each recorded segment. It checks them against hashes of the archived inputs,
recalculates fitted changes and averages from the supplied time series, and
checks the restart and step accounting for K–LC0.4. It does **not** run a new
simulation, reproduce a conversation or establish thermodynamic equilibrium.

## Where to start

| Question | Code and evidence |
| --- | --- |
| Why these five models? | [Design and researcher input](campaigns/montmorillonite_desorption/README.md), [system matrix](campaigns/montmorillonite_desorption/campaign.yaml) |
| How were inputs prepared? | [Input generators](study/inputs.py), [model preparation](mtagent/prepare_case.py), [composition and checks](data/study/models.csv) |
| How was sampling extended or stopped? | [Study driver: fit_final, analyze and run_rh_until_pass](study/run_downstream_strict_production.py), [recorded checks](data/study/checks.csv) |
| How did the next RH start? | [RH handoff](mtagent/start_next_rh.py), [segment ledger](data/study/segments.csv) |
| What happened when K–LC0.4 paused? | [Pause, restart and log excerpts](data/study/recovery.json), [budget regression tests](tests/test_campaign_manager.py) |
| Can I load a saved system? | [Selected LAMMPS restart examples and instructions](study/checkpoints.md) |
| What changed with cation and layer charge? | [Time series](data/study/series), [averages and standard deviations](data/study/averages.csv) |

## Inspect the inputs and plan

Use a new output directory. These commands write input and plan files only.

```bash
python -m study.inputs model-inputs
python -m mtagent.plan_campaign --campaign campaigns/montmorillonite_desorption/campaign.yaml --output campaign.plan.json --markdown campaign.plan.md
```

For a ClayCode dry run, see [model preparation](campaigns/montmorillonite_desorption/README.md#preview-model-preparation).
The plan shows task dependencies, not a chronological log. The generic
[framework](mtagent) includes earlier sampling policies and an optional Codex
interface. For the paper's final criterion **use the study driver**, not the
generic analyzer or case defaults. The [retrospective example](data/historical_replay)
is not a transcript of production supervision.

## Restart examples and scope

The optional [Agent-MD-restart-examples.zip](https://github.com/yj-wang14/Agent-MD/releases/download/v1.1.0/Agent-MD-restart-examples.zip)
archive contains 21 selected
checkpoints, not the full restart history: five after initial equilibration,
15 accepted states and the K–LC0.4 pause at RH 0.3. The [guide](study/checkpoints.md)
explains how to inspect them, check the four values in Fig. 4 and Section S2
without advancing time, or run one of the 16 supplied follow-up segments.
The archive is not included in this checkout. You do not need it for
`python -m study.verify`.

The [study templates](campaigns/montmorillonite_desorption/templates) include
the ClayFF coefficients and SPC/E water file used for all five systems.
Rebuilding and running the models still requires ClayCode with its unit-cell
library, GROMACS, LAMMPS and a local simulation workspace.
The code archive does not contain binary restarts, raw logs or private conversations.
The records support independent **reanalysis** and the selected examples support
continuation, not an exact replay of all trajectories.

The software is distributed under the [MIT license](LICENSE). The
[ClayFF coefficient file](THIRD_PARTY_NOTICES.md#clayff-coefficients) is
separately licensed under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/).
See [citation metadata](CITATION.cff).

For the original framework snapshot accompanying the preprint, see
[v1.0.0 (commit e7d266b)](https://github.com/yj-wang14/Agent-MD/tree/e7d266b70acc8e40f43d5ae8c7e645f2006eda47).
The audit files under `release_audit/` describe that snapshot only.
