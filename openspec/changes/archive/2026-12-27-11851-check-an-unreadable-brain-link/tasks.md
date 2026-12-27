# Tasks

## 1. An address that cannot be read stops no run

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_gate.py`, `tests/roadmap/test_brain_store.py`, `tests/roadmap/test_brain_proposals.py`, `tests/roadmap/test_brain_gate.py`.

- [x] 1.1 Add the tests: a source that cannot be read is refused with `source` and nothing is stored; five links with one good link at the end, where only the good link is checked; one accept run that decides three proposals with such a link in the middle; the gate marks such an address. Each fails before the code change.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_store.py tests/roadmap/test_brain_proposals.py tests/roadmap/test_brain_gate.py`
- [x] 1.2 Read each address of a record through one function that gives None for a text that the parser refuses, refuse such a source in `propose`, and give `checked: false` for each link check that fails.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_store.py tests/roadmap/test_brain_proposals.py tests/roadmap/test_brain_gate.py`

## Workflow follow-up

- Pending an agent: after the release, run `devops brain add --kind insight --title 'Link check' --body 'A test of the refusal.' --source 'url:https://[your-host'` on a workstation with `roadmap.brain.url` set and post the answer (expected `refused:source`, exit 1) on #11851.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
