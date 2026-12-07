# Design

## Decisions

- Build the `config edits` target pattern in `src/devops_cli/roadmap/resolve.py` from `CONST_APP_NAME` and `CONST_PROJECT_CONFIG_FILENAME` with a negative lookbehind `(?<![\w/\\.-])` so bare `config.yaml` and `~/.config/devops-cli/config.yaml` match while directory-prefixed committed paths such as `openspec/config.yaml` and `k8s/app/config.yaml` do not match.
- Standardize wording on "the devops-cli user configuration file `config.yaml`" in prompts/docs/messages and "the user `config.yaml`" in character-capped `AGENTS.md` / `AGENTS.md.j2`, adding explicit pull-request clarification with `openspec/config.yaml` in both task prompts.

## Rejected alternatives

- Removing the `config.yaml` person exception: rejected because `AGENTS.md` intentionally reserves edits to the user configuration file for a person.
- Checking git tracking at runtime: rejected because model replies name files in free text without a fixed path field.
