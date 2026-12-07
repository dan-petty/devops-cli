# Design

## Decisions

- **Delete the rule in every repository**: the owner direction of 2026-12-01 in #8045 says to match commitizen and the industry defaults. Commitizen accepts the mark, and `CONTRIBUTING.md` and `commit-message-form` allow it. A rule of devops-cli that disagrees with its own documents has no owner, so no repository keeps it.
- **No profile fact**: the first plan added `pull_request.refuse_breaking` to keep the rule where a repository asks for it. No repository asks for it, and the fact would be a custom rule that #8045 replaces. A fact that nobody sets is code to keep for nothing (AGENTS.md rule 3).
- **Delete the message too**: `form_body_breaking` has no other reader, so a message with no use would only stay.
- **The test names the project rule**: the new case builds a plan body with a `BREAKING CHANGE:` footer in its text and asserts that the builder returns it and the check finds no problem. This holds the rule for the builder and for the check with one case, because the builder calls the check.

## Rejected alternatives

- **The profile fact `pull_request.refuse_breaking` of the first plan (#8329)**: it keeps a custom rule that #8045 replaces, and it adds a table, two keyword arguments through four functions, a read in `devops pr create` and in the stage job, and a line in `.devops/project.toml`.
- **A list of repository names in the code**: a name list needs a code change for each repository.
- **Default refuse, with an option to accept**: it keeps the rule in every repository, which the issue asks to end.
