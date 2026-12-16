## Context

The repository of this product pins `_commit: v0.19.1` of the template. That ref holds no schema file, so the baseline raises `BaselineUnreadableError`.

## Decisions

- **Validate when the schema exists.** A repository can pin an older ref that holds the schema, and the file `github/repository.yaml` of a repository can change by hand. The check stays for those refs.
- **Not chosen: remove the check and the schema read.** It is less code, but a hand edit of an older repository would then reach the ruleset write with no check.
