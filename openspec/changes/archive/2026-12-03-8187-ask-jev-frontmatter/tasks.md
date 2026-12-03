# Tasks

## 1. The frontmatter of ask-jev parses

Kind: other. Reads: `src/devops_cli/roadmap/phases/agent.py`. Changes: `tests/invariants/test_skills.py`, `.agents/skills/ask-jev/SKILL.md`, `.claude/skills/ask-jev/SKILL.md`, `.kilocode/skills/ask-jev/SKILL.md`.

- [x] 1.1 In `tests/invariants/test_skills.py`, add a helper that loads one skill root with `Skills(root, missing_directories="skip").load(LocalWorkspaceBackend(<folder>))` and gives the messages of `SkillCatalog.skipped`. Add a test for each root of `SKILL_ROOTS` that asserts an empty list for the repository, and a test that writes a temporary skill with the line `description: one: two` and asserts that the helper names its `SKILL.md`. The tests of the roots fail before task 1.2.
  - Verification: `$ uv run devops ci test tests/invariants/test_skills.py` passes
- [x] 1.2 Put the value of `description` in double quotes in the three copies of `ask-jev/SKILL.md`, with no other change.
  - Verification: `$ sh -c 'for f in $(git ls-files "*SKILL.md"); do yq --front-matter=extract .name "$f" >/dev/null 2>&1 || exit 1; done'`
