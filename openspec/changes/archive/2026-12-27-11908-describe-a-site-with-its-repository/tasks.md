# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: the text of the event, the setting first, a null description and an event with no repository
  - Verification: `$ uv run pytest -n 0 tests/docs/test_vue_pages.py -k repository_description`
- [x] 1.2 Read the description of the event file when `site_description` is absent
  - Verification: `$ uv run pytest -n 0 tests/docs/test_vue_pages.py`

## 2. Documents

- [x] 2.1 Name the event file in the list of inputs in `docs/SDLC.md`
  - Verification: `$ uv run devops docs check`

## After the merge

An agent starts the Pages workflow of `infra` and reads the `description` tag of its site.
