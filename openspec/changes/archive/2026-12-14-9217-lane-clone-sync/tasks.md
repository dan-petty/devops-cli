## Tasks

- [x] 1. Update `_default_branch` and `ensure_checkout` in `src/devops_cli/roadmap/run.py` to use `remote.origin.followRemoteHEAD=always`, drop `reset --hard`, and write identity only on first sync per clone per process.
- [x] 2. Install git >= 2.48 from Debian `trixie-backports` in `Dockerfile` and assert version >= 2.48 in `smoke.Dockerfile`.
- [x] 3. Update `SimulatedGit` and add unit tests in `tests/roadmap/test_roadmap_run_checkout.py`.
