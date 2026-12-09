# Tasks

## 1. Name the retitle step as it runs

Kind: behavior. Reads: `src/devops_cli/core/command_resolver.py`, `src/devops_cli/docs/markdown_argv_collector.py`. Changes: `tests/lang/test_message_commands.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/refine/test_roadmap_refine_title_type.py`, `tests/roadmap/implement/test_roadmap_implement_planned.py`.

- [x] 1.1 A test that resolves each command of each message fails first.
  - Verification: `$ uv run pytest tests/lang/test_message_commands.py -q`
- [x] 1.2 The three messages name `devops roadmap step retitle` and say that it marks the title as a fault, and the tests that quote them follow.
  - Verification: `$ uv run pytest tests/lang tests/roadmap -q -n 4`

## 2. Documents

- [x] 2.1 The spec of `roadmap-retitle` names the step command and holds no mark at the scenario of the message.
  - Verification: `$ uv run devops docs check`
