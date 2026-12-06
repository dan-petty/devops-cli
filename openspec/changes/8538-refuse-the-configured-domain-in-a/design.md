# Design

## Decisions

- **The private config holds one rule and extends no file.** The config holds a `title` and one `[[rules]]` entry with the `id` `configured-domain` and a `regex` that matches the configured domain. It has no `[extend]` and no `[allowlist]`. The allowlist of `.gitleaks.toml:6-13` holds 4 paths, and the first two are `^tests/` and `^openspec/changes/archive/`, so a config that extends that file misses a domain in those paths (Rejected alternatives).
- **Each new run checks that its config is present before it starts gitleaks.** With no config source, and with an empty `GITLEAKS_CONFIG_TOML`, gitleaks reads `.gitleaks.toml` of the target and exits 0 with no domain rule: the probe printed `INF no leaks found` and exit 0. A run that skipped this check would pass silently.
- **A missing or empty config warns and exits 0.** The runner pod and a fresh clone hold no private config, and a person writes it after the merge. A fail would block the implement job and each clone that a person has not provisioned yet. The warning names the variable and the path, so the gap stays visible on each run.
- **The hook sets `verbose: true`.** pre-commit hides the output of a hook that passes. Without the key, `pre-commit run --config ../pc.yaml gitleaks-domain` printed `Passed` and no line of the script, so the warning was invisible. With the key, it printed the warning under `Passed`. The cost is the banner of gitleaks on each commit.
- **The hook runs at the stage `pre-commit` only, with no `stages` key, like the hook `gitleaks` (`.pre-commit-config.yaml:108-112`).** `default_stages` is `[pre-commit]` (`.pre-commit-config.yaml:3`). The stage `manual`, which `make lint` and the job `static` run, therefore needs no private config, and the CI step alone checks the pull request range.
- **The local config path is `.data/gitleaks/domain.toml`, and the variable `GITLEAKS_DOMAIN_CONFIG` names it.** `.gitignore:74` holds `.data/*`, so git never tracks the file, and AGENTS.md rule 12 puts a local file of an agent under `.data/`. The variable lets a git worktree, which holds its own `.data/`, name the copy of the main checkout.
- **The CI step reads the repository secret `GITLEAKS_DOMAIN_CONFIG_TOML` through the variable `GITLEAKS_CONFIG_TOML`, and gives no `--config`.** A repository secret keeps the domain out of git, and gitleaks reads the content of the variable. `--config` outranks the variable, so the step gives none. The present step keeps `--config .gitleaks.toml` and its behavior is unchanged: with `GITLEAKS_CONFIG_TOML` set beside `--config .gitleaks.toml`, the run printed `INF no leaks found` and exited 0.
- **The step sits in the job `static` of `.github/workflows/ci.yml`, after the step "Run gitleaks on pull request range" (`:94-100`).** The job is the required check `Static Analysis`, so a failure of the step blocks the merge. The job checks out with `fetch-depth: 0` (`:54-58`), so the range of the base and the head resolves.
- **No file under `src/` changes.** The entry `sh -c` gives `sh` as the program of the hook (`tests/roadmap/test_roadmap_runner_tools.py:46-60`), and `sh` and `gitleaks` are already held (`src/devops_cli/roadmap/runner_tools.py:147`, `:167`), so the runner pod runs the hook with no change. The test of the table fails only on a reason that names no hook (`tests/roadmap/test_roadmap_runner_tools.py:156-174`), so a new hook needs no entry.
- **The ADR line and `make lint` stay in the tasks, with no spec requirement.** A dated line of a record and a passing gate are one-time results, not a behavior that a scenario can assert. `openspec/config.yaml` keeps a documentation edit out of the delta, and the `ci-gitleaks` delta holds the behavior of the two runs.

## The hook

The hook joins `.pre-commit-config.yaml` after the hook `gitleaks` (`:108-112`):

```yaml
      # The domain of the cluster is a value of the local config and of a repository secret, and of
      # no file of this repository. The private config holds one rule and extends no file: the
      # allowlist of .gitleaks.toml skips tests/, so an extending config would miss a domain there
      # (#8538).
      - id: gitleaks-domain
        name: gitleaks-domain (scan staged changes for the configured domain)
        entry: sh -c
        args:
          - |
            config="${GITLEAKS_DOMAIN_CONFIG:-.data/gitleaks/domain.toml}"
            if [ ! -s "$config" ]; then
              echo "The hook gitleaks-domain cannot read the private config at $config. Set GITLEAKS_DOMAIN_CONFIG to the path of a gitleaks config that holds the rule of the configured domain, or write that file. The domain check did not run."
              exit 0
            fi
            gitleaks git --pre-commit --redact --staged --verbose --config "$config"
        language: unsupported
        pass_filenames: false
        verbose: true
```

## The step

The step joins the job `static` of `.github/workflows/ci.yml` after the step "Run gitleaks on pull request range" (`:94-100`):

```yaml
      # The domain of the cluster stays out of this repository: the private config comes from a
      # repository secret, and a pull request from a fork gets no secret. A run with no config warns
      # and passes. The step gives no `--config`, because `--config` outranks the variable
      # (gitleaks --help), and the fallback .gitleaks.toml holds no domain rule (#8538).
      - name: Run gitleaks on the configured domain in the pull request range
        if: github.event_name == 'pull_request'
        timeout-minutes: 2
        env:
          BASE_SHA: ${{ github.event.pull_request.base.sha }}
          HEAD_SHA: ${{ github.event.pull_request.head.sha }}
          GITLEAKS_CONFIG_TOML: ${{ secrets.GITLEAKS_DOMAIN_CONFIG_TOML }}
        run: |
          if [ -z "${GITLEAKS_CONFIG_TOML:-}" ]; then
            echo "The private gitleaks config of the configured domain is absent, so the domain check did not run. A fork pull request gets no repository secret."
            exit 0
          fi
          gitleaks git --log-opts="${BASE_SHA}..${HEAD_SHA}" --redact --verbose
```

## Rejected alternatives

- **A domain rule in `.gitleaks.toml`.** That file is public, so the rule would show the domain in git, and AGENTS.md rule 10 keeps the domain out of the repository.
- **A private config that extends `.gitleaks.toml`.** The allowlist of `.gitleaks.toml:6-13` skips `^tests/`, `^openspec/changes/archive/` and two more paths. In the scratch clone, the config with `[extend] path = ".gitleaks.toml"` printed `File: b.txt` and `WRN leaks found: 1`, against 2 findings and both files for the config that extends nothing.
- **A custom check, a `devops` command, or a config that the hook generates from `config.yaml`.** The issue rejects a custom check, gitleaks covers the need, and code that generates the config is code that the project must keep. The change adds no line of code.
- **Fail closed when the config is absent.** The runner pod and a fresh clone hold no private config, so a fail blocks the implement job that adds the hook and each clone before a person provisions it.
- **A fixed path under the home folder of the user, such as `$HOME/.config/devops-cli/`.** The path is outside the checkout, so `git check-ignore` cannot prove it stays out of git, and the runner pod would need a mount of the home folder.
- **The stage `pre-push` for the hook.** A push runs the fast static checks of the changed files (`docs/SDLC.md:204`), and the issue names the commit and the pull request. The hook also has no meaning at a push: `--staged` scans the staged changes of a commit.
- **`hook:gitleaks-domain` in `RUNNER_TOOLS`.** No test requires it: `tests/roadmap/test_roadmap_runner_tools.py:156-174` fails only on a reason that names no hook, and the pod already holds `sh` and `gitleaks`. The issue bounds the change to two entries and one secret.
- **A scenario for the ADR line or for `make lint`.** A document edit and a gate result are not a behavior, and the `ci-gitleaks` delta holds the behavior of the two runs.

## Risks

- A pull request from a fork gets no repository secret, so the CI step warns and passes and names no domain there. The check of the domain on such a pull request is the review of a person.
- The local copy is stale when the domain changes, because a person writes it by hand. The warning and the review of a person name the file, and the hook reads the file on each run.
- A malformed private config fails the run, because gitleaks exits 1 on a config that it cannot parse (the probe printed `FTL unable to load gitleaks config`). A person repairs the file.
- gitleaks is a tool of the devtools image, so a change of its version changes both runs with no edit of this repository.
- The hook prints the banner of gitleaks on each commit, because `verbose: true` shows the output of a hook that passes. The warning of a missing config is the reason for the key.
