# Tasks

## 1. Mask a credential inside two or more strings

Kind: behavior. Reads: `src/devops_cli/security/sanitizer.py`, `tests/security/test_secret_redaction.py`, `tests/security/test_redaction_properties.py`. Changes: `tests/security/test_secret_redaction.py`, `src/devops_cli/security/sanitizer.py`.

- [ ] 1.1 Write the failing tests first in `tests/security/test_secret_redaction.py`, beside the other cases of a JSON document inside a string. Use the module value `_VALUE`, `json.dumps`, `redact_text` and the four names `password`, `token`, `api_key` and `client_secret` with the labels `<masked-password>`, `<masked-token>`, `<masked-api-key>` and `<masked-client-secret>`. Build each document with the loop of the issue: `json.dumps({name: _VALUE, "user": "alice"})`, then `json.dumps({"body": text})` for each further depth. Add three tests: `test_nested_json_masks_a_value_at_each_depth` for depths 0 through 4, which asserts that `_VALUE` is not in the result, that the result holds the label, that `json.loads` parses the outer text and each `body` string it holds, and that `user` is `alice` at each level; `test_nested_json_a_second_mask_changes_nothing`, which asserts that `redact_text` of the masked text equals the masked text at each depth; and `test_nested_json_a_log_with_no_deep_escape_parses_no_json`, which masks a log of depth 0 and depth 1 lines while `monkeypatch.setattr(json, "loads", spy)` wraps `json.loads` (the spy calls the saved real function and counts its calls), and asserts a count of zero. On the base the first two fail: `_VALUE` stays readable at depths 2, 3 and 4.
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py -k nested_json`

- [ ] 1.2 Add the pass in `src/devops_cli/security/sanitizer.py`. Move the body of `redact_text` into a private `_redact_flat(text, is_code)`, and make `redact_text` call `_redact_flat` and then `_mask_nested_json_strings(result, is_code)` when `_NESTED_JSON_TRIGGER_RE.search(result)` matches. `_NESTED_JSON_TRIGGER_RE` is `re.compile(r'\\{3,}"')`. `_mask_nested_json_strings(text, is_code, depth=0)` returns the text unchanged at `_NESTED_JSON_MAX_DEPTH = 8`; else it walks the string literals of the text with a JSON-aware scan of the escape pairs, and for each literal it calls `json.loads`, skips a literal that raises `json.JSONDecodeError` or whose text does not match `_CREDENTIAL_WORDS`, runs `_redact_flat` on the decoded text, recurses on the decoded text with `depth + 1`, and replaces the literal with `json.dumps(masked)[1:-1]` between its quotes only when the mask changed the decoded text. Add `import json`. Keep `redact_text`, `mask_secrets` and every other public signature unchanged, and keep the helpers under the complexity and nesting caps of `CONTRIBUTING.md` Quality limits.
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py tests/security/test_redaction_properties.py`
  - Verification: `$ uv run ruff check src/devops_cli/security/sanitizer.py tests/security/test_secret_redaction.py`
  - Verification: `$ uv run mypy src/devops_cli/security/sanitizer.py`

- [ ] 1.3 Keep the existing cases of the module and the properties green. Where an existing case at depth 2, 3 or 4 now loses a mask or gains a second mask, fix the cause in the rule or in the scan, never in the case. Do not change `tests/security/test_redaction_properties.py`.
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py tests/security/test_redaction_properties.py`

## 2. Measure the masking time on the same log

Kind: other. Reads: `src/devops_cli/security/sanitizer.py`, `docs/TESTING.md`. Changes: none.

- [ ] 2.1 Run the measurement command on `origin/main` (in a worktree or before the branch commit) and then on the branch, and record both medians in one comment or in the body of the pull request. The command masks one log of 10 000 lines, half of a `password` document and half of its `body` wrapper, five times, and prints the median in seconds. The median on the branch must be at most 1.05 times the median on `main`. Do not add a test that asserts a time: `docs/TESTING.md:176` and `.ast-grep/rules/test-elapsed-upper-bound.yml` refuse it.
  - Verification: `$ uv run python -c "import json,statistics,time;from devops_cli.security.sanitizer import redact_text;v='hunter2hunter2';d0=json.dumps({'password':v,'user':'alice'});d1=json.dumps({'body':d0});log='\n'.join([d0,d1]*5000);times=[(lambda: (time.perf_counter(), redact_text(log), time.perf_counter())[::2])() for _ in range(5)];print(round(statistics.median(b-a for a,b in times),3))"`

## 3. Integration checks

Kind: other. Reads: `openspec/changes/11776-mask-a-json-value-inside-two/.openspec.yaml`. Changes: none.

- [ ] 3.1 Run the tests of the security modules that call the masker.
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py tests/security/test_redaction_properties.py tests/security/test_private_host_masking.py`

- [ ] 3.2 Prove that the change folder and its delta are valid with the check hook. The check passes on the base too.
  - Verification (regression guard): `$ uv run pre-commit run openspec-validate --all-files`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11776-mask-a-json-value-inside-two` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run python -c "import functools,json;from devops_cli.security.sanitizer import redact_text;value='hunter2hunter2';doc=lambda n:json.dumps({n:value,'user':'alice'});wrap=lambda t:json.dumps({'body':t});[print(n,d,'readable' if value in redact_text(t) else 'masked') for n in ('password','token','api_key','client_secret') for d in range(5) for t in [functools.reduce(lambda a,_:wrap(a), range(d), doc(n))]]"` on `main` after the merge and post in one comment on #11776 that each of the 20 lines prints `masked`.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
