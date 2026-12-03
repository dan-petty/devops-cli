# Proposal: #8187

## Why

The frontmatter of the skill `ask-jev` is not valid YAML (#8187). The value of `description` in line 3 of `.agents/skills/ask-jev/SKILL.md` has no quotes, and it holds a colon and a space at column 87. A YAML parser reads a second mapping there and stops. The agent of a Service Job loads `.agents/skills` with `Skills` of `pydantic_ai_harness.skills` (`src/devops_cli/roadmap/phases/agent.py:412`), and that loader skips the file with a warning. The agent then has no rule for a cheap decision call, although `AGENTS.md` rule 7 sends it to this skill. No check reads the frontmatter of a skill.

## What Changes

- The value of `description` is in double quotes in the three copies of `ask-jev/SKILL.md`. Its words do not change, and the three copies stay equal.
- `tests/invariants/test_skills.py` gets one check: it loads each of the three skill roots with the loader of the Job agent and fails when the loader skips a `SKILL.md`. A second test proves the check on a temporary skill with the line `description: one: two`.
- The change alters three skill documents and one test file. It changes no command, option, message or manifest, so it has no spec delta (`skip_specs: true`).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- Skill documents: `.agents/skills/ask-jev/SKILL.md`, `.claude/skills/ask-jev/SKILL.md`, `.kilocode/skills/ask-jev/SKILL.md`.
- Tests: `tests/invariants/test_skills.py`.
- The agent of an implement Job or a fix-checks Job gets the skill `ask-jev` in its catalog. The loader reads the clone of the repository in the Job, so the first Job whose branch holds this change gets the skill. No image release is necessary.
- The change fits one pull request.

## Feasibility

- `git ls-files '*SKILL.md'` gives 25 files at `origin/main` (`cd8c5a1f5`). All 25 are in the three roots `.agents/skills`, `.claude/skills` and `.kilocode/skills`, so a check of the three roots reads each skill of the repository.
- `yq --front-matter=extract '.name'` (yq v4.54.3) fails for 3 of the 25 files, the three copies of `ask-jev`: "go-yaml load error in scanner at L3.C87: mapping values are not allowed in this context". The three copies are one blob (`9a547289`).
- `Skills(root, missing_directories="skip").load(LocalWorkspaceBackend(<checkout>))` of pydantic-ai-harness 0.77.0 gives one `skipped` entry for each root at `origin/main`: "Skipping .../ask-jev/SKILL.md: Invalid YAML frontmatter ... mapping values are not allowed here". With the value in quotes it gives none.
- No command writes the three copies from one source: `git grep -n kilocode -- src/devops_cli` finds only editor extension names in `templates/devcontainer.json.j2`. `tests/invariants/test_skills.py` holds the copies equal.
- The same load gives one `advice` line for `.agents/skills` and `.claude/skills`: "Ignoring unsupported Agent Skill behavioral frontmatter fields: openspec-apply-change: allowed-tools; ...". OpenSpec writes these four skills, and the loader reads them. So the check reads `skipped` and makes each Python warning of the load an error. It does not read `advice`.

## Existing Tool Considered

- `Skills.load` of pydantic-ai-harness, which `pyproject.toml` pins, reads a skill root outside a run and names each file that it left out in `SkillCatalog.skipped`. It parses the frontmatter with PyYAML. The check calls it and adds no parser.
- `yq --front-matter=extract` covers the parse also. `design.md` gives the reason against a hook of yq.
- The change deletes no internal code.
