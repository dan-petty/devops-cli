# Proposal: #11673

## Why

A log can cut the closing quote mark of a value. The rule for credential names then takes the next quote mark as the end of the value. That mark opens the value of the next credential, so the mask hides the next name and its value stays visible (#11673).

## What Changes

- After each credential name, a mark that opens the value of the next credential does not close the value. Before, this held only for `passwords`, `pw` and the older rules for `password` and `token`.
- The mask of a cut value covers all of its words up to the next name.

## Capabilities

- Modified: `secret-masking` (two changed requirements).

## Impact

- Code: `src/devops_cli/security/sanitizer.py`
- Tests: `tests/security/test_secret_redaction.py`
- No option, setting, label or dependency changes. The change is in one pull request with #11540, because it uses the check that #11540 adds.

## Feasibility

**Premise verdict:** holds

| Text | Result of `main` |
| --- | --- |
| `api_key='Kx83Jd52Qv cut, my_secret='Rt64Lm09Zp'` | `api_key='<masked-api-key>'Rt64Lm09Zp'` |
| `my_secret='Kx83Jd52Qv cut, signing_key='Rt64Lm09Zp'` | `my_secret='<masked-secret>'Rt64Lm09Zp'` |
| `DB_PASSWORD='Kx83Jd52Qv cut, my_secret='Rt64Lm09Zp'` | `DB_PASSWORD='<masked-password>'Rt64Lm09Zp'` |
| `password='Kx83Jd52Qv cut, my_secret='Rt64Lm09Zp'` | `password=<masked-password> cut, my_secret='<masked-secret>'` |

- A run over the 22,787 tracked text files changes no line except in the tests and in the change folders and the spec of this pull request. No line loses a mask, and the time stays the same (83.5 seconds, and 83.9 seconds before).

## Existing Tool Considered

None. The rule is a pattern of the masker of this project.
