# Tasks

## 1. Mask unicode-escaped JSON keys and values

Kind: behavior. Reads: `src/devops_cli/security/sanitizer.py`, `tests/security/test_secret_redaction.py`, `tests/security/test_redaction_properties.py`, `docs/TESTING.md`. Changes: `tests/security/test_secret_redaction.py`, `src/devops_cli/security/sanitizer.py`.

- [ ] 1.1 Write the failing tests first in `tests/security/test_secret_redaction.py`, beside the JSON depth cases around `:1478` and `:1529`. Use the module value `_VALUE`, `json.dumps`, `redact_text`, and the four names `password`, `token`, `api_key` and `client_secret` with the labels `<masked-password>`, `<masked-token>`, `<masked-api-key>` and `<masked-secret>`. Build the text with a helper `dumps(item)` that returns `json.dumps(item).replace('\\"', "\\u0022")`; build the base document as `dumps({name: _VALUE, "user": "alice"})` and wrap it in `{"body": text}` with `dumps` for each further depth. Add three tests: `test_unicode_escaped_json_masks_a_value_at_each_depth` for depths 0 through 4, which asserts that `_VALUE` is absent, the label is present, and `json.loads` parses the outer text and each `body` string it holds at each depth; `test_unicode_escaped_json_stays_valid_and_a_second_mask_changes_nothing`, which asserts that `redact_text` of each masked text equals the masked text at each depth; and `test_a_log_without_unicode_escape_skips_unicode_rules`, which installs a sentinel with `monkeypatch.setattr(sanitizer, "_mask_named_values_with_unicode_quotes", sentinel, raising=False)` and masks JSON documents at depths 0 and 1 without `\u0022`, asserting that the sentinel is never called and the output holds `<masked-password>`. On the base the first two tests fail: `_VALUE` stays readable at depths 1 through 4.
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py -k unicode`

- [ ] 1.2 Add the unicode quote handling in `src/devops_cli/security/sanitizer.py`. Define a module constant for `\\{1,15}u0022` beside the quote-mark patterns. Build unicode-aware variants of `_QUOTED_REST` (`:370`), `_JSON_STRING_END` (`:417`), `_SEPARATOR` (`:436`), `_QUOTED_CHAR` (`:447`), `_NO_NAME_IN_MARKS` (`:456`), `_NAMED_VALUE_RE` (`:465`), `_INNER_VALUE_RE` (`:525`) and `_LIST_ITEM` (`:546`), and leave every existing compiled pattern unchanged. In the variants the key quote, opening mark, closing backreference, `mark` group, JSON string-end and character check accept the existing mark or the unicode token; `_QUOTED_CHAR` must not consume the unicode token as a generic backslash escape, and `(?!<masked-)` must follow the opening token. Add a private `_mask_named_values_with_unicode_quotes(text, is_code)` that runs the unicode variants with the existing `_mask_named_value` and `_mask_named_list` replacements, preserving each `open`, `key_quote` and closing token with its backslashes so the result stays valid and a second mask changes nothing. In `_mask_named_values` (`:782`) call that helper when `"u0022" in text`, and keep the present path for every other text. Keep each function under the complexity and nesting caps in `CONTRIBUTING.md` Quality limits.
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py -k unicode`
  - Verification: `$ uv run ruff check src/devops_cli/security/sanitizer.py tests/security/test_secret_redaction.py`
  - Verification: `$ uv run mypy src/devops_cli/security/sanitizer.py`

- [ ] 1.3 Keep the existing cases and properties green. If an existing case shows a change outside the `\u0022` escape, fix the cause in the rule, and do not edit `tests/security/test_redaction_properties.py`.
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py tests/security/test_redaction_properties.py`

## 2. Measure the masking time on a log without the escape

Kind: other. Reads: `src/devops_cli/security/sanitizer.py`, `docs/TESTING.md`. Changes: none.

- [ ] 2.1 Run the measurement command on `origin/main` (in a worktree or before the branch commit) and then on the branch, and record both medians in the body of the pull request. The command masks one log of 10 000 lines, half a depth-0 document and half its `body` wrapper, five times, and prints the median in seconds; the log holds no `\u0022` escape. The median on the branch must be at most 1.05 times the median on `origin/main`. Do not add a test that asserts a time: `docs/TESTING.md:176` and `.ast-grep/rules/test-elapsed-upper-bound.yml` refuse it.
  - Verification: `$ uv run python -c "import json,statistics,time;from devops_cli.security.sanitizer import redact_text;n='password';v='Winter2024value';d0=json.dumps({n:v,'user':'alice'});d1=json.dumps({'body':d0});log='\n'.join([d0,d1]*5000);times=[(time.perf_counter(),redact_text(log),time.perf_counter()) for _ in range(5)];print(round(statistics.median(b-a for a,_,b in times),3))"`

## 3. Integration checks

Kind: other. Reads: `openspec/changes/11796-mask-json-with-unicode-escaped-quote/.openspec.yaml`. Changes: none.

- [ ] 3.1 Run the targeted security tests, the lint target and the strict OpenSpec validation of this change.
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py tests/security/test_redaction_properties.py`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 11796-mask-json-with-unicode-escaped-quote --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11796-mask-json-with-unicode-escaped-quote` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/security/test_secret_redaction.py -q` on `main` and post in one comment on #11796 that the unicode-escaped cases passed with no failure.
- Pending an agent: after the merge, run `uv run python -c "import json,statistics,time;from devops_cli.security.sanitizer import redact_text;n='password';v='Winter2024value';d0=json.dumps({n:v,'user':'alice'});d1=json.dumps({'body':d0});log='\n'.join([d0,d1]*5000);times=[(time.perf_counter(),redact_text(log),time.perf_counter()) for _ in range(5)];print(round(statistics.median(b-a for a,_,b in times),3))"` on `main` and post the median in one comment on #11796.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
