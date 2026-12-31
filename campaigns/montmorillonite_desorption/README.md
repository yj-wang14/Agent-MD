# Why five montmorillonite models?

The researchers wanted to distinguish the effects of exchangeable cation
and layer charge on water retention with a small number of models. In
interactive exchanges, the LLM proposed comparisons. The researchers selected
two series with a common reference, Na–LC0.4:

| Held fixed | Varied | Comparison |
| --- | --- | --- |
| Layer charge magnitude, LC = 0.4 | Na, K, Ca | Two monovalent cations and one divalent cation |
| Exchangeable cation, Na | LC = 0.3, 0.4, 0.5 | Effect of increasing negative layer charge |

The reference is simulated once, giving five distinct models, not six.
Each follows RH 0.9 → 0.3 → 0.1. These are successive states of the same
system, not independent replicates. This design does not test every combination
of charge and cation. This explanation summarizes the scientific design; it
is not an original prompt, an LLM reasoning trace or a record of the number
of planning calls.

## From composition to inputs

The researchers chose [ClayCode](https://doi.org/10.1021/acs.jctc.4c00987)
and provided LAMMPS files from a [previous study](https://doi.org/10.1016/j.clay.2024.107628),
not ClayCode input files. The LLM developed the builder template and Python
programs. The researchers requested model validation; the LLM designed and
implemented the checks. The simulation protocol, including SPC/E water, was
adapted from the previous work.

In [campaign.yaml](campaign.yaml), `substitution_amount_x` is LC, the magnitude
of the nominal negative charge per structural unit in units of the elementary
charge. Each cell has 5 × 4 × 2 = 40 units. For a cation of valence z the cell
requires 40 × LC / z ions. Half start in the interlayer and one quarter at
each external surface. For example, LC = 0.4 requires 16 Na or K ions but
only 8 Ca ions. See [measured counts after preparation](../../data/study/models.csv).

From the repository root run `python -m study.inputs model-inputs` to write
one YAML/CSV pair and metadata per system under `model-inputs/examples/`.
Use a new directory. [MyMont1.yaml](claycode_inputs/MyMont1.yaml) contains
the common builder settings reconstructed from the generated files.
[exp_clay.csv](claycode_inputs/exp_clay.csv) is a generated reference example;
the planner writes each composition from the system parameters. The builder
box height precedes preparation of the final 86.7 Å simulation cell.

## Preview model preparation

Run the following from the repository root, using a fresh checkout. If you
already generated `model-inputs`, skip the first line. The second command
checks the YAML and CSV and previews the builder command without launching it.

```bash
python -m study.inputs model-inputs
python -m mtagent.run_claycode --case campaigns/montmorillonite_desorption/cases/case.Mt_Na_LC040_N16.yaml --dry-run
```

To build a model, install ClayCode with its unit-cell library and GROMACS
(`gmx`). Run the second command without `--dry-run` in a fresh workspace.
It stages the selected `.gro` and `.top` files in
`campaigns/montmorillonite_desorption/work/Mt_Na_LC040_N16/raw/`.

For conversion, supply a compatible **external** ClayFF parameter file at
`campaigns/montmorillonite_desorption/templates/clayff-paper-2021` or set
`paths.forcefield_file` in your case. The converter reads the SPC/E charges
from the [included water template](templates/SPCEH2O_types_8_10.txt); no
second water file is required. Paths in the five cases are relative to
the directory containing the YAML. Once the raw files and ClayFF are present:

```bash
python -m mtagent.prepare_case --case campaigns/montmorillonite_desorption/cases/case.Mt_Na_LC040_N16.yaml --dry-run
```

Without `--dry-run`, this converts and checks the model and writes the
LAMMPS data and group definitions to the system's `inputs/` directory.
Use a fresh workspace to avoid replacing existing outputs. Neither command
starts production. See the [restart examples](../../study/checkpoints.md)
to run a segment without rebuilding the model.

## Which settings apply?

The [case files](cases) preserve earlier framework defaults, with paths
adapted for distribution. Their longer RH lists, generic equilibrium criteria
and step limits are **not** the executed study protocol. Use the matrix and
RH path in [campaign.yaml](campaign.yaml), the [study guide](../../study/README.md)
and the [actual segment ledger](../../data/study/segments.csv). The plan is a
dependency diagram; generating five input pairs for inspection does not imply
that five structures were built before any simulation started.
