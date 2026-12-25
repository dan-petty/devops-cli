# Design: #11320

## Decisions

### The test freezes the wall clock
The test has the mark `usefixtures("clock")`. `request.ends` and `_seconds_left` then read the same time, so the time limit of the install is 0.1 s on each host. The test asserts this value and not a range. It fails when `run_agent` gives the install no limit or the limit of the settings (1800 s).

`test_run_agent_past_ends_skips_hook_install_and_model_with_timeout` stays as it is. It proves that a past `request.ends` stops the run before the install, with the real clock.

## Rejected alternatives
- **A clock parameter of `run_agent`.** It adds a production interface for one test. `tests/support/fakes/clock.py` controls the clock without it.
- **A longer real time limit.** The result still depends on the load of the host.
- **A limit that starts at the install of the hooks.** It changes the meaning of `request.ends` for each caller of `run_agent`. `_seconds_left` also limits the model turns and the hook runs with it.
- **Fake answers for the git commands.** The module runs git for real (`tests/roadmap/phases/test_roadmap_phase_agent.py`, first lines), and the frozen clock removes the dependence without a second fake.
