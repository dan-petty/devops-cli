# Design

## Decisions
- Remove the override where it starts, in the environment of the runner image. Only the `agent` container runs `uv` (`src/devops_cli/roadmap/steps/fix_checks_phases.py`: `prepare` runs "no `uv`, no hook and no fixer"), and the three containers share the image, so one removal serves all of them.
- Keep `UV_PYTHON` in `_PASSED_VARIABLES` of `src/devops_cli/roadmap/implement/implement_shell.py`. A person can set it for `--phase all` on a workstation, and the shell must then run the interpreter of the checks.
- Keep `UV_PYTHON` in stage `uv-seed-build`. The stage ships only the uv cache and `seed.json`, so the variable reaches no Job.
- Keep `UV_PYTHON_DOWNLOADS=never`.

## Rejected alternatives
- Pick the interpreter in `bootstrap_checkout` and set `UV_PYTHON` for each checkout. `uv lock` can run before the bootstrap (`src/devops_cli/roadmap/phases/rebase.py:146`), tier 1 of `fix-checks` runs `uv run` with no bootstrap, and `run_subprocess` refuses a `UV_PYTHON` from a caller (`CONST_CODE_LOADING_ENV_PATTERNS`). The code would change the process environment at several entry points, as a second fix on the first one.
- A global pin of uv (`uv python pin --global`). uv 0.13.10 stops on a global pin that `requires-python` excludes: `resolved to Python 3.14.10, which is incompatible with the project's Python requirement`.
- Name only `3.14` in `.python-version` of devops-cli. It changes the pin of the development environment, and the image holds `3.14.10`.
