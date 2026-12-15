# Design

## Decisions
- Assert the exact per-token wording `"keeps a different value for each token"` alongside `"integrations/terraform-provider-github#3694"` directly on the JSON drift report in `tests/tf/test_tf_analysis.py`.

## Rejected alternatives
- Comparing against `MESSAGES.tf.drift_ignored_etag_reason`: rejected because mutating the message template would also mutate the expected value and let regressions pass.
