## 1. Privacy Gate Module, Packaging, and Settings

Kind: behavior.

- [x] 1.1 Add Hatch `force-include` in `pyproject.toml` for `.gitleaks.toml` -> `devops_cli/data/gitleaks.toml`.
- [x] 1.2 Add `roadmap.brain.private_rules_path` and `roadmap.brain.url_hosts` to `RoadmapBrainConfig` in `src/devops_cli/config/settings.py`.
- [x] 1.3 Implement `src/devops_cli/roadmap/brain_gate.py` with all refusal rules, injection/action origin rules, private rules, security class, and cached gitleaks TOML compilation.
- [x] 1.4 Add `devops brain gate --stdin` command to `src/devops_cli/commands/brain.py` and help strings to `src/devops_cli/lang/en/help.py`.

## 2. Tests, Wheel Verification, and Docs

Kind: behavior.

- [x] 2.1 Add `tests/roadmap/fixtures/private-rules.toml`, `tests/roadmap/test_brain_gate.py`, and CLI gate tests in `tests/commands/test_brain_commands.py`.
- [x] 2.2 Verify `uv build --wheel` includes `devops_cli/data/gitleaks.toml`.
- [x] 2.3 Run `uv run devops docs generate` and `uv run devops docs check`.
