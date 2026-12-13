# Design

## Decisions
- Fix the text of RL4 and not the admission policy. The policy has a reason: a runner Job can write to GitHub, and a second pod would repeat the write.
- Keep the case of each row in `docs/CLUSTER.md` (Runner Jobs), and let RL4 link to it, so the rule stays short.
- Say that `infra-apply` gets no new attempt, because a lost run leaves its node cordoned and a person resolves it.

## Rejected alternatives
- Option 2 of the issue: a `podFailurePolicy` exception for `docs-audit` in the admission policy. It loosens a security check for at most 4 saved runs in 29 days. Raise it again if preemption of `docs-audit` grows, or before #5161 sets `roadmap.docs_audit.mode` to `on`.
