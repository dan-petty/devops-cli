# Design

## Decisions
- Extract `_OWNER_PATTERNS`, `OWNER_ONLY_CLASSES`, `ALLOWED_OWNER_CLASS_SOURCES`, `OwnerOnlyClass`, and `owner_class_of` into `src/devops_cli/roadmap/owner_steps.py` with no `devops_cli.roadmap` imports so `post_merge_step.py` avoids the `resolve` -> `refine` -> `post_merge_step` circular import.
- Check `owner_class_of(question)` and `owner_class_of(answer)` only inside the `(is_live_proof or has_command) and (_POST_RELEASE_TIMING.search(combined) or is_resolved_step)` branch of `post_merge_step_kind` so pre-build owner questions continue returning `None`.
- Keep new `releases`, `risk acceptance`, and `config edits` (`devops infra onboard ... --confirm`) patterns narrow so non-action questions such as `"Which GitHub release of trivy do we pin?"` and post-release proofs such as `"Run devops k8s logs after the release."` continue returning `None` from `owner_class_of`.

## Rejected alternatives
- Running `owner_class_of` at the start of `post_merge_step_kind`: rejected because pre-build owner questions like coverage threshold changes would turn into post-merge steps instead of staying open.
- Allowlisting read-only `devops` subcommands for `AGENT`: rejected because `AGENTS.md:21` assigns all non-owner command steps to agents.
