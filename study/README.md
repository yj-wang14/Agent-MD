# From the paper to the code

Run `python -m study.verify` at the repository root. This new offline check
uses the original input generators and fitting function. It is separate from
the code that ran the simulations.

## 1. Planning and preparation (Figs. 1 and 2, Table S1)

The [study design](../campaigns/montmorillonite_desorption/README.md)
explains the shared reference. The researchers specified the question and
observables, supplied earlier LAMMPS inputs and approved the five systems and
stability criteria. They worked interactively with GPT-5.5 through Codex.
They did not train or fine-tune a model.

The Python [planner](../mtagent/plan_campaign.py) reads the system definitions.
In [run_campaign.py](../mtagent/run_campaign.py), `execute_plan_claycode_inputs`
calls [generate_plan](../mtagent/plan_claycode_inputs.py) for the selected system.
`execute_run_claycode` launches the external builder. Subsequent tasks prepare
the case and call [prepare_case.py](../mtagent/prepare_case.py), which coordinates
conversion, model preparation and validation in [scripts](../scripts).
The verifier tests input generation, not external model construction.

## 2. Sampling (Fig. 3, Figs. S1–S2, Tables S2–S4)

Try `python -m study.demo --out demo-na` for Fig. 3 or
`python -m study.demo k --out demo-k` for Fig. 4. The [offline example](demo.py)
calls the historical `fit_final` on the time series, then passes the stability
result and RH-local budget to the Python [manager](../mtagent/campaign_manager.py).
It checks each decision against [saved fits](../data/study/checks.csv) and
regenerates the corresponding next input from the segment records. The K example
starts at the recorded pause and applies the corrected rule. It does not
recreate the LLM review. This is a demonstration, not the historical execution
loop: it checks the temperature, water balance, sampling interval and restart
references, but does not read binary checkpoints or scan live simulation logs.

The first GCMC block at RH 0.9 ran for 100,000 steps. Extensions ran for
one or two million steps. The researchers reviewed the five high-RH results
before authorizing the lower RH runs. At RH 0.3 and 0.1, each GCMC block ran
for two million steps. The first input at each RH includes a separate
10,000-step relaxation. For the actual sequence within each state use
[segments.csv](../data/study/segments.csv), not the generic task planner.

[run_downstream_strict_production.py](run_downstream_strict_production.py)
is the retained **corrected** driver for RH 0.3 and 0.1. It imports the accepted
RH 0.9 results; it did not run the entire high-RH stage. The public copy
adds a warning and disables direct launch because the original `main` changes
workspaces. The function bodies are unchanged.

| Function | Role |
| --- | --- |
| `generate_start_input` | Calls [start_next_rh](../mtagent/start_next_rh.py) to select the archived restart and [generate_initial_input](../mtagent/run_initial.py) to write the next RH and water vapor pressure. |
| `generate_continue_input` | Invokes [generate_gcmc_input](../mtagent/generate_gcmc_input.py) for another segment at the same RH. |
| `run_lammps_segment` | Launches LAMMPS, checks process and log status, and looks for errors. |
| `fit_final`, `analyze` | Fit each observable over the final million steps; check the fitted changes, restart, monitor and error conditions. |
| `run_rh_until_pass`, `strict_archive` | Record the result, extend sampling, stop at a limit, or archive the accepted state. |

For a fitted line, the change is its slope times 1,000,000 steps. Its absolute
value must be **below** five molecules for total, interlayer and external water
and **below** 0.1 Å for basal spacing, all in the same window. This tests
stability over 1 ns, not thermodynamic equilibrium. For Na–LC0.4 at RH 0.3,
the checks at 26, 28 and 30 million local steps correspond to absolute steps
34.1, 36.1 and 38.1 million in [checks.csv](../data/study/checks.csv).
The generic [earlier analyzer](../mtagent/analyze_gcmc_equilibrium_restart.py)
uses different measures; its defaults are not the final criteria.

## 3. Supervision and recovery (Fig. 4, Section S2)

Examples of researcher instructions reported in the study:

> The run should continue automatically until all systems are completed or blocked.

> Do not start RH0.3 unless RH0.9 is archived.

> Only report when a system/RH passes, fails, or needs recovery.

The LLM used wait commands in an interactive Codex session to review records
intermittently. The Python driver did not call the LLM between segments or
wait for its approval. During a review the LLM alerted the researchers to a
pause in K–LC0.4. Independent Ca–LC0.4 could run while K was on hold.

The [pause record](../data/study/recovery.json) shows why the distinction
between local and absolute step counts matters. At RH 0.3 the simulation
had reached step 60,100,000, but 42,100,000 steps came from RH 0.9.
Only 18,000,000 counted toward the 60,000,000 limit. The LLM corrected and
tested the code. After researcher approval, K resumed from that checkpoint
and ran three more segments to step 66,100,000. The four monitored values
agree across restart. This is not a test of bitwise trajectory identity.

The [restart examples](checkpoints.md) include this checkpoint and a LAMMPS
`run 0` input to inspect all four quantities before taking another step.
Only selected checkpoints are supplied, not every intermediate restart.

See the corrected loop above and [manager regression tests](../tests/test_campaign_manager.py).
The separate [optional interface](../mtagent/agent_escalation.py) supports
structured escalation and explicit Codex invocation. The
[retrospective test](../data/historical_replay/README.md) demonstrates that
interface, not how the original pause was detected.

## 4. Numerical results (Fig. 5 and supplementary tables)

Use the [data guide](../data/study/README.md) for definitions, source records,
window lengths and exclusions. The retained study outputs can be checked
without running a new simulation. The study logs identify LAMMPS 22 Jul 2025
Update 2 and GROMACS 2023.3. Rebuilding atomistic structures and running
LAMMPS requires local tools, generated topology and group files, and appropriate
paths. The [ClayFF coefficients and SPC/E template](../campaigns/montmorillonite_desorption/templates)
are included. This repository is not a turnkey rerun.
