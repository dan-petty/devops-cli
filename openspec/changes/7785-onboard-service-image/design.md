# Design

## Decisions

### D1. Copier comes from hashed requirements in a venv of its own

An agent compared five options against two sources. The first source is the install of copier in the devtools image: one venv for each tool, and `uv pip sync --require-hashes` of `python/<tool>.txt` (`Dockerfile` lines 102 to 111 of dan-petty/devtools). The second source is the rule of `CONTRIBUTING.md` (Open Tools and Dependencies) that refuses a strong-copyleft dependency. The choice is a stage `copier` FROM the Python image of the Service: `uv venv --python /usr/local/bin/python3.14 /usr/local/lib/copier` and `uv pip sync --require-hashes` of `python/copier.txt`. Stage `service-deps` copies the venv and links `/usr/local/bin/copier`, as it does for OpenSpec. `python/copier.in` pins `copier==9.19.1`, the version of the devtools image. The `pip-compile` manager of Renovate runs the command of the header of `python/copier.txt` again. So the pin is only in the standard file of its package manager.

### D2. The onboard round asks for its own permission set

The round reads the same rows as the drift check, and writes the labels, the template pull request and the onboarding issue. So `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS` is `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` with `issues`, `pull_requests` and `workflows` at `write`. `run_onboard_for_repo` runs in `token_permissions_scope` of that set. The first source is the GitHub page "Permissions required for GitHub Apps": the Code Quality setup and the bypass actors need Administration write, and environment variables and secrets need Environments read. The second source is the GitHub page "Best practices for creating a GitHub App": ask for the least permissions. The scope gives Administration write to the onboard round only. The round sends the writes of rows 8 and 9 only, because the check pass has no `--confirm` and the write pass has `only={8, 9}`.

### D3. The process keeps one token for each permission set

The lanes of the Service are threads (`RepoWorker.start` in `src/devops_cli/server/service.py`), and a phase scope is a context variable of one thread. The kept token was one slot, so each change between the onboard lane and another lane minted a new token. `_github_tokens` maps the key of each permission set to its token and its expiry. Renewal, the kept token after a failed renewal (#6671) and `reset_github_token` work for each key as they did for the one slot.

### D4. The webhook URL step names a path that changes no config file

An agent does step 6 under the owner direction of 2026-12-03, and AGENTS.md rule 12 forbids an agent edit of `config.yaml`. So the step names the Service overrides of the environment repository and the variable of the setting, which `setting_variables()` gives, in place of `devops config set`.

## Rejected alternatives

- **Copier as an optional extra of the package**: rejected. `uv add --optional onboard copier==9.19.1` added `jinja2-ansible-filters` 1.3.2 to `uv.lock`, which is GPL-3.0, and `CONTRIBUTING.md` refuses a strong-copyleft dependency. `docs/repos/onboard.md` (The baseline) runs copier as a program for this reason.
- **Copy the copier venv of the devtools image**: rejected. That venv runs on `/usr/bin/python3.14` (`Dockerfile` line 106 of dan-petty/devtools), and the Service image has `/usr/local/bin/python3.14` only.
- **Run the onboard round in a runner Job, as CronJob `repos-drift` does**: rejected as the larger change. It needs a new Job kind in `src/devops_cli/roadmap/job_launcher.py`, a command for the Job, a change of the admission policy `roadmap-service-jobs`, and a token setting of the Job, and the Job still needs the same Administration write. Estimate: 400 to 600 lines, about 600k tokens and 6 hours, against about 200k tokens and 3 hours for D1 to D3.
- **Add the permissions to the token of the Service, as the metrics row did**: rejected. Each row of the Service would hold Administration write, and ADR 0015 says that a token that a bug or a prompt injection reaches cannot change repository settings.
- **Read the 403 of row 4 as `not available`**: rejected. The drift Job, whose token has Administration write, reads 404 for the same route, so the 403 names a missing permission. Such a mapping would also hide a lost grant in the drift check (AGENTS.md rule 2).
- **The phase scope with one kept token**: rejected by D3: the onboard lane and each other lane would mint a token at each change.
