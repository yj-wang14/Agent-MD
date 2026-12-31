# Illustrative event replay

This is a **retrospective interface test**, not the live supervision session.
The [example](v1.0/results/canonical_run/20260708T071912Z/k_rh03_absolute_timestep_budget)
shows an event, bundled evidence and a structured response. It was assembled
after recovery, and even includes a later continuation decision. Do not use it
as a contemporaneous record or as a blinded test of the LLM. For the production
pause see [the actual records](../study/recovery.json).

The four evidence files are unchanged from the retained replay. Two hashes
already differed in the frozen replay manifest; the cause is not established.
For those files the old values are retained as `legacy_manifest_sha256`.
`sha256` always describes the bytes supplied here. This check establishes
file integrity within this distribution, not the provenance of the old hashes.
