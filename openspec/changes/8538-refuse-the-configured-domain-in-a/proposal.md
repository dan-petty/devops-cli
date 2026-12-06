# Proposal: #8538

## Why

No check refuses a commit that names the configured domain of the cluster. #8127 deleted the `domain` row of `devops ci` when it deleted `tests/gate/`, and its design leaves that drop to a decision of the owner (`openspec/changes/archive/2026-12-02-8041-checks-in-pre-commit-and-make/design.md:29`). No issue holds that decision. AGENTS.md rule 10 keeps an internal hostname out of the repository, and the Confirmation of ADR 0032 still names the deleted row (`docs/adr/0032-infrastructure-templates-live-in-four-homes.md:87`). `SECURITY.md:29` records that no check holds the rule, and the Status History of ADR 0032 records the same gap (`docs/adr/0032-infrastructure-templates-live-in-four-homes.md:100`). The guard comes back for #8538 as a second gitleaks run over a private config that git does not hold, so AGENTS.md rule 10 has a check again. No new decision of the owner is needed: rule 10 is in force, and this change enforces it.

## What Changes

- The hook `gitleaks-domain` joins `.pre-commit-config.yaml` at the stage `pre-commit`, after the hook `gitleaks`. It reads the path of the private config from the variable `GITLEAKS_DOMAIN_CONFIG`, which defaults to the file .data/gitleaks/domain.toml. When that file is absent or empty, the hook prints a warning that names the variable and exits 0. Else it runs `gitleaks git --pre-commit --redact --staged --verbose --config <path>`, so a staged change that names the configured domain in any path, `tests/` included, fails the commit, and `--redact` hides the match.
- The step "Run gitleaks on the configured domain in the pull request range" joins the job `static` of `.github/workflows/ci.yml`, after the step "Run gitleaks on pull request range". It reads the content of the private config from the repository secret `GITLEAKS_DOMAIN_CONFIG_TOML` through the variable `GITLEAKS_CONFIG_TOML`. When that variable is empty, as on a pull request from a fork, the step prints a warning and exits 0. Else it runs `gitleaks git --log-opts="${BASE_SHA}..${HEAD_SHA}" --redact --verbose`. The step gives no `--config`, because `--config` outranks the variable.
- `SECURITY.md` rule 8 names the new check, the variable and the repository secret, in place of the sentence that says no check holds the rule.
- `docs/SDLC.md` names the check in the diagram of the stages and in the list of the hooks of the stage `pre-commit`.
- ADR 0032 gets one dated line at the end of its `Status History` that names the hook `gitleaks-domain`. The body of the record stays as it is, and its `body-hash` stays.
- A person stores the private gitleaks config as the repository secret `GITLEAKS_DOMAIN_CONFIG_TOML` and writes the same content to the local file .data/gitleaks/domain.toml, once, after the merge. `.gitignore:74` already keeps `.data/` out of git.
- The change fits one pull request.
- The delta of the capability `ci-gitleaks` adds five requirements: the hook refuses a staged file, the hook passes a clean file, the CI step refuses a pull request range, a missing config warns, and the repository tracks neither the private config nor the domain. The change alters what a consumer of the repository observes, because a commit and a pull request can now fail, so it carries a delta. It adds no command and no option of `devops`.

## Capabilities

### Modified Capabilities

- `ci-gitleaks`: the gitleaks runs of the repository grow a second run over a private config, one hook and one CI step, that refuses the configured domain and warns when its config is absent.

## Impact

- `.pre-commit-config.yaml`: the hook `gitleaks-domain` of 18 lines after the hook `gitleaks` (`:107-111`).
- `.github/workflows/ci.yml`: the step of 18 lines after the step "Run gitleaks on pull request range" (`:94-100`).
- `SECURITY.md`: the sentence of rule 8 that says no check holds the rule (`:29`).
- `docs/SDLC.md`: the node `P2b` of the diagram (`:167`), which names a check of the stage `pre-push` that no hook runs, and the list "Pre-Commit Hardening" (`:193-203`).
- `docs/adr/0032-infrastructure-templates-live-in-four-homes.md`: one line under `## Status History` (`:95-100`).
- No file under `src/` and no test changes. The programs of the new hook, `sh` and `gitleaks`, are already in `RUNNER_TOOLS` (`src/devops_cli/roadmap/runner_tools.py:147`, `:167`), so the runner pod needs no change.
- One repository secret and one local file, both outside git, and both a step of a person.
- Size: one hook of 18 lines in `.pre-commit-config.yaml`, one step of 18 lines in `.github/workflows/ci.yml`, 2 sentences of `SECURITY.md`, 3 lines of `docs/SDLC.md` and 1 line of ADR 0032.

## Feasibility

- The tool is gitleaks 8.30.1 on the host of the plan (`gitleaks version` prints `8.30.1`), the version that the code names (`src/devops_cli/config/constants.py:5504`).
- The private config with one rule and no `[extend]` refuses both paths. In a scratch clone with `b.txt` and `tests/a.txt` that hold `example.com` and a config whose one rule is `regex = '''example\.com'''`, `gitleaks git --pre-commit --redact --staged --verbose --config ../domain.toml` printed `File: tests/a.txt`, `File: b.txt`, `WRN leaks found: 2` and exited 1. Each `Secret:` line printed `REDACTED`, and the output held no `example.com`.
- A config that extends `.gitleaks.toml` misses `tests/`: the same command with `[extend] path = ".gitleaks.toml"` printed `File: b.txt`, `WRN leaks found: 1`, because the allowlist of `.gitleaks.toml:6-13` holds 4 paths and one of them is `^tests/`.
- The hook definition works under pre-commit. The scratch clone held the hook `gitleaks-domain` with the entry `sh -c` and the script of the design: `pre-commit run --config ../pc.yaml gitleaks-domain` exited 1 and named `tests/a.txt` and `b.txt`, and exited 0 for a staged `c.txt` that holds `example.org`. With `GITLEAKS_DOMAIN_CONFIG` unset, and with it set to an empty file, the hook exited 0. Its warning printed only with `verbose: true` on the hook: without that key pre-commit printed `Passed` and no line of the script.
- The config source order holds: with `GITLEAKS_CONFIG_TOML` set to the private config, `gitleaks git --pre-commit --redact --staged --verbose` printed both files and exited 1; with `GITLEAKS_CONFIG` set to the path, the same. With `--config .gitleaks.toml` beside `GITLEAKS_CONFIG_TOML`, the run exited 0 with `INF no leaks found`, so the present hook and the present CI step keep their behavior.
- A missing config source passes silently: with `GITLEAKS_CONFIG_TOML` empty, and with no variable of the two, the run read `.gitleaks.toml` and printed `INF no leaks found` with exit 0. So each new run checks that its config is present.
- The CI command works over a range. In the scratch clone with two commits, `gitleaks git --log-opts="${BASE_SHA}..${HEAD_SHA}" --redact --verbose` with `GITLEAKS_CONFIG_TOML` set printed `File: tests/d.txt`, `WRN leaks found: 1` and exited 1; with the variable empty, the guard printed its warning and exited 0. The step needs `fetch-depth: 0`, which the job `static` sets (`.github/workflows/ci.yml:54-58`).
- The set of the guard is every tracked path: `git ls-files | wc -l` prints 16742, and `git ls-files | grep -c '^tests/'` prints 1941. No member is exempt, because the private config holds one rule and no `[allowlist]`.
- The private path stays out of git: `git check-ignore -v .data/gitleaks/domain.toml` exits 0 with `.gitignore:74:.data/*`, and `git ls-files .data/gitleaks/` prints no path.
- The line of ADR 0032 fits the rules of `docs/adr/README.md:53-63`: the `Status History` section is not part of the body, so `body-hash` stays valid (`docs/adr/README.md:43-51`).

## Existing Tool Considered

gitleaks 8.30.1 (MIT, `https://github.com/gitleaks/gitleaks`) covers the need, and the repository already runs it: the hook `gitleaks` (`.pre-commit-config.yaml:107-111`) and the step "Run gitleaks on pull request range" (`.github/workflows/ci.yml:94-100`). Its README and `gitleaks --help` give the custom rules, the config source order, `--redact` and the range scan that this change uses, and the alternatives check of the issue records the verdict `in-use`. It covers a custom rule that finds the configured domain in any path, `--redact` that hides the match in the log, `gitleaks git --log-opts` over the range of a pull request, and the config path from `--config` or `GITLEAKS_CONFIG` and the content from `GITLEAKS_CONFIG_TOML`. It lacks a domain rule that ships, so the project writes the private rule; a config source that falls back to `.gitleaks.toml` and passes silently, so each run checks its config first; and a repository secret for a pull request from a fork, so that run warns. Only the provisioning of the private config stays outside the tool, and it is a step of a person.

No internal code is deleted: the change adds no code. The `domain` row of `devops ci` and `tests/gate/` went with #8127 and #8042, and `src/devops_cli/` holds no part of the check.
