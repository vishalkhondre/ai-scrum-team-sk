# Example run: delivery slot booking

Output of one full run from [requirement.txt](requirement.txt). Nothing here was edited by hand.

- `artefacts/`: brief, backlog, design, tests and review, as the agents handed them over
- `src/`, `tests/`: the feature. All 81 tests passed on the first attempt

The agents' prompts were answered by Claude models, relayed through files because no API key was available. Bookings are kept in memory, a limit the architect lists in `artefacts/Design.json`.

Run its tests from this folder:

```bash
PYTHONPATH=src python -m pytest tests
```
