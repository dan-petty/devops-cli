# Design

## Decisions
- A manual names the file or the key that holds a value, and not the value. #11321 set this rule.
- The rule on `latest` is for the external base images of a `Dockerfile` only. The devcontainer image of this project has the tag `latest` on purpose (`docs/DEVCONTAINER_USAGE.md:252`).
- Each test case holds the statement that names the source and a pattern of the old copy. A short name such as `.bandit` is in a manual more than one time, so it proves nothing about one line.

## Rejected alternatives
- **Change the tag `kubelinter` to `kube-linter` (point 3 of the issue).** Rejected: the list has the tag `kube-linter` already, so the change makes a duplicate.
- **Correct `-n auto` in `ruff_mypy_pytest.md` here (point 6 of the issue).** Rejected: the pull request of #11321 changes that line, and two different edits of one line make a conflict.
- **Refuse each version number in each manual with one pattern.** Rejected: some manuals give a version on purpose, such as the measured version in `ollama.md`.
