# Design: #11359

## Decisions
The test controls the clock that `run_agent` reads. The design is in the change `11320-hook-install-timeout-clock`.

## Rejected alternatives
- **Close this item as a duplicate of #11320.** Each of the two items records the same test failure, and one pull request can close both (ADR 0058).
- **Fake answers for the git commands.** The module `tests/roadmap/phases/test_roadmap_phase_agent.py` runs git for real. The frozen clock removes the dependence on its speed.
