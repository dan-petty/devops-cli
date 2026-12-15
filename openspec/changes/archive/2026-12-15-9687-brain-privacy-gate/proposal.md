# Change: Add one privacy gate for every brain write

Issue: #9687

## Why

Brain entries come from workstation sessions, automated cluster jobs, and curator runs, and today only `mask_secrets` checks proposals. No unified gate refuses email addresses, exact process credential values, high-entropy tokens, prompt injection, or action text, nor marks private data and security-class entries consistently across origins.

## What Changes

- Add `src/devops_cli/roadmap/brain_gate.py` implementing `gate_text`, `GateOrigin`, `GateResult`, and cached gitleaks TOML rule loading (`load_gitleaks_rules`, `load_private_rules`) with zero network or subprocess calls and zero text logging.
- Add Hatch wheel `force-include` in `pyproject.toml` packaging `.gitleaks.toml` as `devops_cli/data/gitleaks.toml` (falling back to repository `.gitleaks.toml` for editable installs).
- Add `roadmap.brain.private_rules_path` and `roadmap.brain.url_hosts` to `RoadmapBrainConfig` in `src/devops_cli/config/settings.py`.
- Add `devops brain gate --stdin [--origin workstation|job|curator] [--private-source] [--json]` in `src/devops_cli/commands/brain.py`.
- Regenerate `docs/CONFIGURATION.md`, `docs/CLI_REFERENCE.md`, `docs/commands/brain.md`, and `docs/ENV_VARS.md`.
- Add comprehensive tests in `tests/roadmap/test_brain_gate.py`, `tests/roadmap/fixtures/private-rules.toml`, and `tests/commands/test_brain_commands.py`.

## Impact

- Affected specs: `project-brain/gate` (added)
- Affected files: `pyproject.toml`, `src/devops_cli/roadmap/brain_gate.py`, `src/devops_cli/commands/brain.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/lang/en/help.py`, `tests/roadmap/test_brain_gate.py`, `tests/roadmap/fixtures/private-rules.toml`, `tests/commands/test_brain_commands.py`, generated docs
