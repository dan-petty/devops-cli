# Proposal: #9989

## Why
`tests/tf/test_tf_analysis.py` asserted only `terraform-provider-github#3694` in the ignored `etag` drift reason and did not check the per-token wording (`keeps a different value for each token`) required by `openspec/specs/tf-drift/spec.md`.

## What Changes
- Assert `"keeps a different value for each token"` and `"integrations/terraform-provider-github#3694"` in `test_cli_drift_json_names_attributes_and_ignored_entries_and_no_values` (`tests/tf/test_tf_analysis.py`).

## Capabilities
- `tf-drift`: verify per-token wording in the ignored `etag` drift reason test.

## Impact
- `tests/tf/test_tf_analysis.py`.

## Feasibility
Confirmed against `tests/tf/test_tf_analysis.py:1284` and `src/devops_cli/lang/en/messages.py:1812`.

## Existing Tool Considered
No external tool is needed; adding one pytest assertion takes under 1k tokens and 5 minutes.
