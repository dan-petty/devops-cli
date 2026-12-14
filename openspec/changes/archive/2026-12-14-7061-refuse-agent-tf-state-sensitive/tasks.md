## 1. Shared guard and output redaction
- [x] 1.1 Extend `src/devops_cli/tf/access.py` with `tf_guard_action`, `refuse_agent_sensitive_read`, plan-level allowlist, and sensitive-read refusals.
- [x] 1.2 Add `src/devops_cli/tf/output.py` for sensitive output redaction and detection.
- [x] 1.3 Wire `_prepare_tf_stack_run` and agent output redaction in `src/devops_cli/commands/tf.py`.

## 2. Tests, docs, and verification
- [x] 2.1 Add tests in `tests/tf/test_access.py`, `tests/tf/test_output.py`, and `tests/commands/test_tf.py`.
- [x] 2.2 Update `SECURITY.md` and archive the OpenSpec delta.
- [x] 2.3 Run pytest, ruff, mypy, rumdl, and openspec validate.
