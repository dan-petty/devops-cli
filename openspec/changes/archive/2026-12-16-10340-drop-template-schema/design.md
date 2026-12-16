## Context

The repository of this product pins `_commit: v0.19.1` of the template. That ref holds no schema file, so the baseline raises `BaselineUnreadableError`.

## Decisions

- **Validate when the schema exists.** A repository can pin an older ref that holds the schema, and the file `github/repository.yaml` of a repository can change by hand. The check stays for those refs.
- **Not chosen: remove the check and the schema read.** It is less code, but a hand edit of an older repository would then reach the ruleset write with no check.
- **Check the shape with Pydantic when there is no schema.** A hand edit of another shape raised `TypeError` in row 10. The model names only the keys that row 10 reads. Not chosen: catch each error in row 10, which also hides a fault of the code.
- **Row 6 follows the answer `release_flow`.** The OpenTofu module creates the environment `release` and no secret, so the command holds the two names. Not chosen: leave the key to a person, because `devops repos onboard` already seals it by reference.
- **Row 6 seals only into a protected environment.** GitHub creates an environment with no protection when a workflow first names it, and each branch can then deploy to it. Not chosen: seal when the environment exists, which gives the key to each branch.
