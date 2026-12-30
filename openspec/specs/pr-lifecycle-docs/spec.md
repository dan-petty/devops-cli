# pr-lifecycle-docs Specification

## Purpose

Keep the guide of the pull request life cycle correct about the issue references in the body of a pull request.

## Requirements

### Requirement: The body guidance keeps a reference out of a Refs footer

`CONTRIBUTING.md` SHALL tell an author to name an issue that the pull request does not deliver in a sentence of the body, and never in a `Refs #` footer line of the final paragraph, and it SHALL say that `devops pr check-readiness` refuses such a line.

#### Scenario: The guide passes the documentation check

- **WHEN** a contributor runs `uv run devops docs check` on the tree that holds the change of the guide
- **THEN** the command exits 0 and reports no documentation error
