# Tasks

## 1. Redact failed task text in the benchmark runner (behavior)

- [ ] Add a test to `tests/ai/benchmark/test_ai_benchmark.py` that makes the client of the runner raise an exception whose text holds a synthetic GitHub token, runs the task path of `_generate_single_task_response`, and asserts that the log record and the `response` of the returned `TaskResponse` hold the masked token and no part of its value.
  Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_ai_benchmark.py -k redact`
- [ ] Import `redact_text` from `devops_cli.security.sanitizer` in `src/devops_cli/ai/benchmark/runner.py` and pass `redact_text(str(exc))` to the `logger.warning` call and to `response=f"Error generating response: {text}"` of the `except Exception as exc` handler in `_generate_single_task_response`.
  Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_ai_benchmark.py`

## 2. Allowlist bytecode caches and three narrow identifiers in gitleaks (config)

- [ ] Add `'''__pycache__/'''` and `'''\.pyc$'''` to the `paths` of the global `[allowlist]` of `.gitleaks.toml`. Prove it in a scratch folder that holds `.gitleaks.toml` and files under `__pycache__/` and ending in `.pyc` whose bytes hold a synthetic GitHub token: the scan reports no finding.
  Verification: `$ gitleaks dir . --config .gitleaks.toml --redact --report-format json --report-path /tmp/gitleaks-cache.json --exit-code 0; python3 -c "import json,sys; bad=[f for f in json.load(open('/tmp/gitleaks-cache.json')) if f['File'].endswith('.pyc') or '__pycache__/' in f['File']]; sys.exit(len(bad))"`
- [ ] Add three `[[rules.allowlists]]` entries to `.gitleaks.toml`: under `local-network-name` one anchored regex for the example URL path identifier of `openspec/specs/web-search/spec.md`, and under `local-network-name-python` one for the image source key of `src/devops_cli/config/constants.py` and one for the attribute reference of `src/devops_cli/k8s/app_sources.py`. Name no file path in an entry, and add those three files to no path allowlist.
  Verification: `$ gitleaks dir . --config .gitleaks.toml --redact --report-format json --report-path /tmp/gitleaks-id.json --exit-code 0; python3 -c "import json,sys; bad=[f for f in json.load(open('/tmp/gitleaks-id.json')) if f['File'] in ('openspec/specs/web-search/spec.md','src/devops_cli/config/constants.py','src/devops_cli/k8s/app_sources.py')]; sys.exit(len(bad))"`
- [ ] Prove that another name ending in the same dotted suffix stays refused: in a scratch folder with the updated `.gitleaks.toml`, stage and scan a file that names such a name, and confirm the scan exits 1 with the rule of its file type.
  Verification: `$ gitleaks dir <scratch folder> --config .gitleaks.toml --redact --exit-code 1`

## 3. Replace the device path in the calibration record (document)

- [ ] Replace the literal GPU device path in the table row of `docs/agent/archive/calibration-records.md` (line 194) with `<gpu-device>`.
  Verification: `$ gitleaks dir docs/agent/archive --config .gitleaks.toml --redact --exit-code 0`

## Workflow follow-up

- Pending an agent: after the merge, run `gitleaks dir . --config .gitleaks.toml --redact --report-format json --report-path .data/agent/gitleaks-after-merge.json` and post one comment on #12147 with the count of findings that remain at a path under `__pycache__/` or ending in `.pyc`, in `openspec/specs/web-search/spec.md`, in `src/devops_cli/config/constants.py`, in `src/devops_cli/k8s/app_sources.py` and in `docs/agent/archive/calibration-records.md`; the count is 0 when the fix holds.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
