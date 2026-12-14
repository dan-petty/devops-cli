# Proposal: Drop redundant git calls from the lane clone sync (#9217)

## Why

Each lane clone sync ran seven git processes, including an extra GitHub round trip (`git remote set-head origin --auto`), a redundant `git reset --hard`, and repeated `git config user.name` / `user.email` writes.

## What Changes

- Replace `fetch` + `remote set-head origin --auto` in `_default_branch` (`src/devops_cli/roadmap/run.py`) with `git -c remote.origin.followRemoteHEAD=always fetch --prune origin`.
- Drop `reset --hard` after `checkout --force -B`, write `user.name`/`user.email` only at clone time and on the first sync per clone per process, and update `ensure_checkout.__doc__`.
- Install git >= 2.48 from Debian `trixie-backports` in `Dockerfile` (`service-deps`) and assert git >= 2.48 in `smoke.Dockerfile` (`service-smoke`).
- Update `SimulatedGit` and add unit tests in `tests/roadmap/test_roadmap_run_checkout.py`.
