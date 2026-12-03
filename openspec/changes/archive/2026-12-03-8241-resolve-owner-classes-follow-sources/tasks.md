# Tasks

## 1. Behavior

- [x] 1.1 Add the failing tests that a question about an unexposed rotation, a ruleset or a homelab node is not `OWNER`, and that a secret value, hardware and an edit of `config.yaml` are
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_resolve.py`
- [x] 1.2 Make the quote test read the line that the source path names, such as `AGENTS.md:21`
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_resolve.py`
- [x] 1.3 Replace the classes `secrets`, `repository settings` and `hosts` of `OWNER_ONLY_CLASSES` with `secret values` and `config edits`, with quotes of the sources in force
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_resolve.py`

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
