# Tasks

- [x] Add failing test `test_default_page_cap_covers_repositories_above_ten_thousand_items` in `tests/github/test_github_session.py`.
- [x] Raise `DEFAULT_GH_MAX_PAGINATED_PAGES` from `100` to `500` in `src/devops_cli/config/defaults.py`.
- [x] Run `tests/github/test_github_session.py` and `tests/roadmap/stores/test_roadmap_github_store_changes.py` and verify `devops docs check` passes.
