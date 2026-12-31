# Study records

These are compact exports of the five accepted drying paths. Paths in the
records refer to the original runs. The [separate restart examples](../../study/checkpoints.md)
include a manifest mapping 21 selected files to those paths, not the full history.
Run `python -m study.verify` from the repository root to check the records.

| File | Contents and original source |
| --- | --- |
| [models.csv](models.csv) | Composition, initial ion distribution, cell charge and validation results (Table S1). From each system's `*_v2.check.json`, `*_prepared.check.json` and `*_prepared.report.json`, with hashes of the original ClayCode YAML and CSV. |
| [states.csv](states.csv) | The 15 accepted endpoints, origins, restart identifiers and source hashes from `authoritative_manifest.csv` and the corresponding archives. |
| [series](series) | Per-state time series for Figs. 2–5, S1 and S2: absolute step, total/interlayer/external water molecules per cell, basal spacing in Å and temperature in K. These are observables, not atomistic trajectories. |
| [segments.csv](segments.csv) | One row per contributing GCMC block. Input, restart and run boundaries from the LAMMPS input and output files. Wall times come from the indicated line of each corresponding `.stdout` (Fig. 4a and Table S2). |
| [checks.csv](checks.csv) | Signed fitted changes and recorded outcomes from `rh09_final1m_continuation_summary.csv` and the checks array in `downstream_rh03_rh01_production_status.json`. Select `passed=True` for Table S3. |
| [averages.csv](averages.csv) | Fig. 5 and Table S4 source values: means and sample standard deviations (denominator n−1) from the accepted time series. |
| [recovery.json](recovery.json) | The actual K–LC0.4 pause record, selected lines of `downstream_rh03_rh01_production_supervisor.log` and four observables from the last and first thermodynamic rows across the restart (Section S2). |

## Time and counting conventions

Subtract `origin` from absolute step for the RH-local axis. It is zero at
RH 0.9, including the initial relaxation in the counter, and the preceding
accepted step at lower RH. The 1 fs timestep gives 1 ns per million steps.
Monitor samples are 1,000 steps apart. For duplicate steps the last observation
is used. Data beyond the accepted checkpoint are excluded, including ten
samples each for Na–LC0.4 and K–LC0.4 at RH 0.1. Both endpoints are included
in each fit and average: 501, 1,001 and 2,001 observations for 0.5, 1 and 2 ns.

Count a completed GCMC block once if it contributed to the accepted trajectory.
The 15 initial blocks and 111 continuations exclude failed attempts, superseded
branches and separate preparation runs. If a restart used a point before the
end of a block, `retained_through` precedes `executed_to`. Wall time still
counts the whole contributing run, including any relaxation in that invocation,
but not idle time. The `figure_bar` order groups high-RH runs by system and
separates K runs before and after restart at RH 0.3. It is not a calendar.

**Segments and saved checks are different records.** The check table has five
final high-RH checks and 68 lower-RH checks. The first contributing Na–LC0.4
block at RH 0.3 has no separate surviving check in that array. No decision was
invented for it. The 25 averaging windows are 15 final 1 ns windows plus two
additional windows at RH 0.3 for each of five systems.

## Verification boundaries

The export was checked against the original inputs, accepted restart and
summary hashes, and the total water counts in retained LAMMPS output.
The public verifier checks the exported values without opening binary restarts.
The optional example archive has its own SHA256SUMS and inspection inputs.
It uses [fit_final](../../study/run_downstream_strict_production.py) for the
numerical criteria. It does not repeat every original runtime safeguard.

The ClayCode input hashes use parsed YAML mappings and CSV rows serialized
with Python's `json.dumps(..., sort_keys=True)`. The LAMMPS hashes use the
command tokens, not comments, spacing or machine-specific directories.
Filenames remain significant; RH handoffs separately check the full relative
restart references. See [inputs.py](../../study/inputs.py). Regeneration uses
the recorded segment lengths and parent restarts; it is not an independent
reconstruction of all historical decisions.
