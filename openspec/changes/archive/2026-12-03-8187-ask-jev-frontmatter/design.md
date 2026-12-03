# Design

## Decisions

- **Double quotes around the value.** A double-quoted YAML scalar holds a colon and a space as text. The description holds no double quote and no backslash, so its words stay as they are.
- **The check uses the loader of the Job agent.** `Skills.load` reads a library as a run does at its start, and `SkillCatalog.skipped` names each `SKILL.md` that the run would skip. The check thus fails for the same files that a Job loses, also when a later release of the loader refuses a new form.
- **The check reads each of the three roots.** All 25 `SKILL.md` files of the repository are in `.agents/skills`, `.claude/skills` and `.kilocode/skills`, and the test file already holds these roots in `SKILL_ROOTS`.
- **A second test on a temporary skill.** It writes a skill with the line `description: one: two` and asserts that the same helper names it. It fails if a release of the loader stops the report of such a file, which would make the check blind.

## Rejected alternatives

- **A pre-commit hook that runs `yq --front-matter=extract`.** yq v4.54.3 finds the defect ("go-yaml load error in scanner at L3.C87"). But it is a second parser beside the one that the Job agent uses (`src/devops_cli/roadmap/phases/agent.py:412`), and it does not check what else the loader refuses: a file with no `description`, or a `name` that is not the folder name (module `pydantic_ai_harness.skills._loader` of release 0.77.0). One check with the loader covers both.
- **The advice lines of the load as errors.** The loader gives the advice "Ignoring unsupported Agent Skill behavioral frontmatter fields" for the field `allowed-tools` of the 4 skills that OpenSpec writes (`.agents/skills/openspec-apply-change/SKILL.md` and three more). The loader reads these skills, and the project does not edit them by hand, so a check of `advice` would fail with no defect to repair. A Python warning of the load is an error in the test (`warnings.simplefilter("error")`), and the load gives none today.
- **A parse with PyYAML in the test.** The test would need its own code to cut the frontmatter out of the Markdown file. The module `pydantic_ai_harness.skills._loader` already holds that code (`_extract_frontmatter`) behind `Skills.load`.
