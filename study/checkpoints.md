# Selected LAMMPS restart examples

The separate [Agent-MD-restart-examples.zip](https://github.com/yj-wang14/Agent-MD/releases/download/v1.1.0/Agent-MD-restart-examples.zip)
archive contains 21
checkpoints from the study. These are examples, **not a complete archive**
of the 126 simulation segments. Each example has its own folder. No setup
with ClayCode or a language model is needed to read a saved checkpoint.

The ZIP is not part of the Git checkout. Its SHA-256 digest is
`ada8d440d4c59bd029fc83f76ef8bb268ff7cc0f04c8963536cfa0a96dcf68e0`.

| Folder within a system | Checkpoints | What the checkpoint represents |
| --- | ---: | --- |
| `pre-gcmc/` | 5 | After initial equilibration, before RH 0.9 |
| `accepted-rh0.9/` | 5 | Accepted at RH 0.9; used to start RH 0.3 |
| `accepted-rh0.3/` | 5 | Accepted at RH 0.3; used to start RH 0.1 |
| `accepted-rh0.1/` | 5 | Final state of the drying path; inspection only |
| `pause-rh0.3/` (K–LC0.4 only) | 1 | Step 60,100,000, before resuming at RH 0.3 (Fig. 4) |

## Inspect without advancing time

Use a compatible LAMMPS build. The study used LAMMPS **22 Jul 2025, Update 2**
on x86-64 Linux with 16 MPI ranks. Binary restarts are build- and platform-dependent.
The inputs use molecular topologies, PPPM, rigid bodies, SHAKE and GCMC.
After extracting the ZIP, start in its `Agent-MD-restart-examples` directory.
On Linux, `sha256sum -c SHA256SUMS` checks the extracted files.

Every folder has an `in.inspect` input that reads its restart and prints the
saved step and atom count. For the K–LC0.4 pause, `in.check` also restores the
simulation settings and prints the observables with `run 0` (no time integration):

```sh
cd K-LC0.4/pause-rh0.3
lmp -log none -nocite -in in.inspect
lmp -log none -nocite -in in.check
```

At step 60,100,000 the production log recorded 130 water molecules (79
interlayer, 51 external) and a basal spacing of 12.92 Å. Inspect
`v_nwater_mol`, `v_nwat_inter`, `v_nwat_ext` and `v_basal_proxy`.
The counter includes 42,100,000 steps inherited from RH 0.9.
On one rank, LAMMPS reports that the checkpoint was written with 16 ranks.
The original setup also gives warnings about the small residual charge,
GCMC full energy and neighbor exclusions with KSpace. These examples retain
the recorded settings; the check tests the saved observables, not the force field.

## Optional: run one segment

Only the 16 checkpoints with an actual subsequent segment have `in.resume`.
Use a **fresh copy** of one example folder as the working directory. This
command starts a real calculation, writes new outputs and can take hours:

```sh
mpirun -np 16 lmp -in in.resume
```

The inputs preserve the recorded commands and segment lengths, with local
paths for the supplied files. New RH inputs start with 10,000 relaxation
steps. The K pause example resumes at the same RH for 2,000,000 steps
without repeating that relaxation. The inputs run a single segment, not the
remaining campaign. Do not run them in an existing production directory.

In the ZIP, `manifest.csv` links each file to the system, absolute step,
original path, checksum and, where applicable, the next input and RH.
The 15 accepted checksums match `data/study/states.csv` in the code release.
The restart examples do not establish that a new trajectory will match
the original step by step. Use `python -m study.verify` in the code release
to reproduce the analysis of the original time series without LAMMPS.
