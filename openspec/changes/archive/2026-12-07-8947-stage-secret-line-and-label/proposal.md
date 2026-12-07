# Proposal: #8947

## Why
When `check_content` in `publish` refuses a plan file that `redact_text` modifies, `stage_secret` only reports the file path and hides both the line number and which secret pattern matched. Neither a person nor `refine` can tell a real secret from a false positive or fix the offending line.

## What Changes
- Add `SecretMatch` and `find_secret` next to `redact_text` in `src/devops_cli/security/sanitizer.py` to locate the 1-based line (counted from the common prefix before `redact_text` alters the text) and `<masked-...>` label of the first redaction.
- Add `{line}` and `{label}` placeholders to `stage_secret` in `src/devops_cli/lang/en/messages.py` without exposing the matched value or line text.
- Update `check_content` in `src/devops_cli/roadmap/stage/stage_job_phases.py` to call `find_secret` and pass `path`, `line`, and `label` to `stage_secret`.
- Add unit tests in `tests/security/test_secret_redaction.py`, a Hypothesis equivalence property test in `tests/security/test_redaction_properties.py`, and stronger `stage.failed_detail` assertions in `tests/roadmap/stage/test_roadmap_stage_publish_checks.py`.

## Capabilities
- `roadmap-stage/phases`: `publish` secret refusal names the file path, line number, and mask label without leaking the secret value.

## Impact
- `src/devops_cli/security/sanitizer.py`
- `src/devops_cli/lang/en/messages.py`
- `src/devops_cli/roadmap/stage/stage_job_phases.py`
- `tests/security/test_secret_redaction.py`
- `tests/security/test_redaction_properties.py`
- `tests/roadmap/stage/test_roadmap_stage_publish_checks.py`

## Feasibility
Confirmed in `src/devops_cli/roadmap/stage/stage_job_phases.py:1137-1143`, `src/devops_cli/lang/en/messages.py:4041`, and `src/devops_cli/security/sanitizer.py:452-466`.

## Existing Tool Considered
Python standard library (`os.path.commonprefix`, `re`) locates the line and `<masked-...>` label directly from `redact_text` output so `check_content` keeps identical rule coverage. Build cost: ~30 lines of code and 5 tests (~50k tokens, ~1 hour). Running `gitleaks` was rejected because its rule set differs from `redact_text`.
