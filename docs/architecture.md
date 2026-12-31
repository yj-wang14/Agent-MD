# Architecture

Researchers selected the systems and approved the criteria proposed by the
language model. The Python campaign agent read the configuration and saved
state, prepared inputs, launched simulations and applied the approved rules.
The language model reviewed progress intermittently in a separate Codex
session. The simulation loop did not call it or wait for a response.

See the [study guide](../study/README.md) for the implementation and
[event interface](event_interface.md) for the optional review mechanism.
