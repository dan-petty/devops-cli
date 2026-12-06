# Design

## Decisions
- Add neutral sub-rules directly under `sources` and `suspected_block` in `src/devops_cli/ai/tasks/roadmap_refine_reply.md` naming common repository artifacts (`issue body`, `openspec/changes/archive/`, changelog entries, test fixtures) without naming cluster-specific paths so refine prompts stay project-neutral.
- Update the `search_code` docstring in `src/devops_cli/roadmap/refine/refine_investigation.py` so the model sees that `openspec/changes/archive/` holds past plans and not the current state while retaining archive access for history facts.

## Rejected alternatives
- Filtering out `openspec/changes/archive/` in Python or blocking `read_file` on archive paths: code cannot distinguish a history fact from a current value, and refine needs archive access to answer historical questions.
- Adding cluster read tools such as `kubectl` to refine: adds credentials and environment-specific tooling that does not generalize to other repositories.
