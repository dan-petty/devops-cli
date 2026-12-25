# Tasks

## 1. A component states no version

Kind: behavior.

- [x] 1.1 Add a failing test to `tests/security/test_aibom.py`: the components of a Hugging Face model and of an Ollama model have no `version` key and a package URL with no `@` part, and the metadata keeps the version of the tool. Remove the two versions from the snapshot of the document.
  Verification: `$ uv run pytest -n 4 tests/security/test_aibom.py`
- [x] 1.2 Delete the field `version` of `AIBOMComponent`, the constant `1.0.0` in the field and in the package URL, and the `version` key of a component.
  Verification: `$ uv run pytest -n 4 tests/security/test_aibom.py && ! git grep -nE '1\.0\.0|"latest"' src/devops_cli/security/aibom.py`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
