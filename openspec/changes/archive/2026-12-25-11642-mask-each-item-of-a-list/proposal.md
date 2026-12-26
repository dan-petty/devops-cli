# Proposal: #11642

## Why

`redact_text` in `src/devops_cli/security/sanitizer.py` masks each item of a list after a password word (#11540). Three forms still show a credential (#11642): the second item of a list after `api_key`, `token` or `secret`, the second item of a list with no quote marks after `password`, and the value of `db_password` when `password:` stands before it on the line.

## What Changes

- After each credential word, the items of a list are masked, also when they are on later lines. After a word that is no password word, an item is masked only when it has the shape of a token.
- A list with no quote marks after `password`, `passwd`, `pwd` or `token` keeps its opening bracket, and each item is masked.
- In `password: db_password: value`, the value is masked.

## Capabilities

- Modified: `secret-masking` (two new requirements and two changed requirements).

## Impact

- Code: `src/devops_cli/security/sanitizer.py`
- Tests: `tests/security/test_secret_redaction.py`
- No option, setting, label or dependency changes. The change is in one pull request with #11540, because it edits the same patterns.

## Feasibility

**Premise verdict:** holds

| Text | Result of `main` |
| --- | --- |
| `{"api_key":["S3cr3tPwX","An0therPw"]}` | `{"api_key":["<masked-api-key>","An0therPw"]}` |
| `password: [S3cr3tPwX, An0therPw]` | `password=<masked-password>, An0therPw]` |
| `password: db_password: S3cr3tPwX` | `password=<masked-password> S3cr3tPwX` |

- With no check of the shape, the rule for each item changes two lines of this repository that hold no credential: a list of command arguments in `tests/github/test_github_rate_limiter.py` and a list of the names of keys in `tests/k8s/test_cluster_secret_push.py`. With the check, the two lines stay as written.
