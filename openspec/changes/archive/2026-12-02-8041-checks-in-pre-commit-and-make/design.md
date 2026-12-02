# Design

## Decisions

- One hook for each static check, called by its tool. A hook runs in the stage that fits its cost: `pre-commit` for the files of a commit, `pre-push` for the files of a push under `timeout`, `manual` for the checks that only `make lint` and CI run. `make lint` and the job `Static Analysis` run `pre-commit run --all-files --hook-stage manual`.
- `openspec validate` is the OpenSpec check (owner decision of 2026-12-01). The hook runs `npm exec --offline -- openspec validate --all --strict`. The old extra checks of the gate (probe instructions, requirement length, overlap, scaffold markers) go with the gate.
- The Makefile holds `install`, `lint`, `test`, `test-bwrap` and `build`. `make test SHARD=<k> SHARDS=<n>` passes the test files of one shard to pytest. The shard list keeps its code (`shard_test_files`, weighted by `tests/module_durations.json`), because a splitter that runs after collection costs each xdist worker the 57 s collection of 28,900 tests.
- The job `Changed-Test Independence` runs `pytest -p randomly --randomly-seed=<first 8 hex digits of HEAD + run - 1> --dist loadfile`, which is what `devops ci test --repeat` ran.
- Two checks of the gate become tests: the committed git transcripts and the test settings. The Ruff caps keep a test of `pyproject.toml` and of the hook.
- `devops ci` keeps the rows that duplicate a hook until #8042 deletes the command, and its subcommands that read GitHub state (`job-time`, `durations`, `fail-to-pass`) and select tests (`test`). The gate replay of `fail-to-pass` goes, since no gate module exists.

## Rejected alternatives

- `pytest-split` for the shards: each worker collects the whole suite (57 s) before it drops the tests of the other shards (#2371).
- A script for each check: pre-commit already runs a command as a hook.
- Keep each rule of `tests/gate/` as a hook that calls a Python script: that keeps the brittle code that the owner decision removes.

## Dropped rules

Each rule of `tests/gate/` that no standard tool expresses stops. The rows named below are rows of `devops ci`.

| Module or rule | Replaced by, or dropped because |
| --- | --- |
| `ruff_config` (the resolved Ruff settings, the walk of Ruff over tracked files) | `tests/commands/test_ruff_complexity_cap.py` holds the caps (`max-complexity = 10`, `max-nested-blocks = 4`) and the pin of `--config pyproject.toml`. Ruff itself applies `select`, `ignore` and `TID251`. Dropped: the check of the resolved settings and of the walk |
| `ruff_selection` | Support of `ruff_config`. Dropped |
| `construct_gate` (banned hand-rolled APIs, process-safety rules) | `ast-grep scan` and `ruff` `TID251` (banned APIs in `pyproject.toml`) |
| `swallowed_failures` (a ratchet on `BLE001`, `S110`, `S112` and unread `check=False`) | Dropped. The ratchet kept a ceiling for each file of `src/`, over 323 sites that Ruff reports today (`BLE001` 277, `S110` 35, `S112` 11). Ruff has no baseline, so a standard check needs a `per-file-ignores` entry for each file with a site, which only stops a new file and not growth inside a listed file (#423, #1336). **Needs a decision of the owner**: AGENTS.md rule 2 says a swallowed error stops the work |
| `startup_imports` (budget of the modules that `--help` imports) | Dropped. No standard tool bounds the imports of a command. A person can read `python -X importtime` |
| `configured_domain` (no commit names the domain of the cluster) | Dropped. The domain is a value of the local config and not of the repository, so no hook of the repository can hold it. `gitleaks` scans each commit for secrets. **Needs a decision of the owner**: this rule guarded rule 10 of AGENTS.md |
| `roadmap_eval_commits` (the base commit of each golden eval case exists) | Dropped. No standard tool resolves a commit of each golden case |
| `rumdl_links` | The hook `rumdl-check` runs `rumdl check` with `.rumdl.toml` (`MD038`, `MD051`, `MD057`) over all Markdown that people write |
| `tree`, `tree_checks/*` (architectural invariants, assertions, config values, facades, fixture names, helper modules, image smoke, module independence, process state, source tree, support package, task prompts, telemetry instruments) | Dropped. Each one is an AST or text walk over the repository that only this repository runs. Ruff, ast-grep and pytest express part of them: `ruff` (`S101`, `PT`), `ast-grep` and the existing tests of `tests/invariants/` |
| `k8s`, `k8s_render`, `k8s_checks/kubeconform` | The hook `kubeconform` validates `kubectl kustomize k8s/devops` against the OpenAPI schemas and the CRD catalog |
| `k8s_checks/argo_workflows` (`argo lint --offline`) | Dropped. The render holds the Argo objects and `argo` reads a file of them, which no hook makes without a script |
| `k8s_checks/alert_runbooks`, `slo_rules`, `dashboards`, `llm_gateway` | Dropped. They read the content of the alerts, the SLO rules and the dashboards, which `promtool` and `kube-linter` do not express |
| `k8s_checks/network_policies`, `job_admission_policy`, `stage_job`, `roadmap_service`, `runner`, `deploy_stack`, `destination_namespace`, `devops_runtime`, `rag_ingest`, `telemetry_resource`, `product_tree` | Dropped. They test the values of committed manifests, which the owner rule "no manifest or config value tests" already bans. `kube-linter` and `kubeconform` check the manifests |
| `runner` (the harness of the modules above) | Dropped with them |

## Risks

- The pre-push stage now lists each hook, and the sum of their limits stays under the 120 s of the agent shell. `tests/invariants/test_workflow_contracts.py` holds that bound.
- The first CI run is the proof of the `Static Analysis`, `Tests & Coverage` and `Changed-Test Independence` jobs. The pull request stays a draft until each job is green and under 5 minutes.
