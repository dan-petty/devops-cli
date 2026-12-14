# Proposal: Document CI locked venv exception and make release_title stdlib-only (#8930)

## Why
`docs/SDLC.md` and `docs/TESTING.md` state that CI jobs run with no package install, conflicting with workflows that run `uv sync --locked` to test the pull request's `uv.lock`. Additionally, `devops_cli.github.release_title.main()` imports `devops_cli.core.repo.find_repo_root`, pulling third-party packages (`psutil`, `pydantic`, `httpx2`) and preventing `python -S` execution without a virtual environment.

## What Changes
- Add `--config` (default `release-please-config.json`) to `devops_cli.github.release_title.main()`, drop the `find_repo_root` import, and print the release decision on exit 0.
- Add isolated `python -S -m devops_cli.github.release_title` subprocess tests in `tests/github/test_release_title.py`.
- Update `docs/SDLC.md` and `docs/TESTING.md` to record the `uv sync --locked` / `setup-toolchain` project-dependency exception and list each workflow allowed under it.
