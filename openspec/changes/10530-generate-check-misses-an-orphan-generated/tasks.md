# Tasks

## 1. Return orphan generated files from the dashboard check

Kind: behavior. Reads: `src/devops_cli/grafana/service_dashboard.py`, `tests/grafana/test_service_dashboard.py`. Changes: `tests/grafana/test_service_dashboard.py`, `src/devops_cli/grafana/service_dashboard.py`.

- [ ] 1.1 Write the failing tests first in `tests/grafana/test_service_dashboard.py`. Import `check_dashboards` and `write_dashboards` from `devops_cli.grafana.service_dashboard`. Use the local `CliRunner` and `app` imports of the existing CLI test at `:1241-1274`.
  - `test_check_dashboards_returns_orphan_generated_files_of_a_removed_table`: in `tmp_path`, write `services.toml` with 2 `[[service]]` tables, `shop-cart` and `shop-orders`, each with `title`, `description`, `namespace = "shop"` and a matching `workload`. Call `write_dashboards(spec_file)`. Rewrite `services.toml` with the `shop-cart` table only. Call `check_dashboards(spec_file)` and assert the result holds exactly the 2 paths `tmp_path / "shop-orders.json"` and `tmp_path / "shop-orders-rules.yaml"`, with no `shop-cart` path.
  - `test_check_dashboards_ignores_hand_kept_dashboard_without_generated_tag`: use a 1-table spec file and `write_dashboards(spec_file)`. Write `hand-kept.json` in `tmp_path` with a JSON object whose `tags` list is `["hand"]`, a second `upstream.json` whose `tags` list is `["upstream"]`, and a `not-json.json` with invalid JSON. Assert `check_dashboards(spec_file) == []`.
  - `test_grafana_dashboards_generate_check_reports_orphan_generated_files`: build the 2-table `services.toml` as above, run `CliRunner().invoke(app, ["dashboards", "generate", str(spec_file)])` and assert exit 0. Rewrite `services.toml` with the `shop-cart` table only and add `hand-kept.json` with `tags` `["hand"]`. Run `["dashboards", "generate", "--check", str(spec_file)]` and assert exit 1, that the output holds `str(tmp_path / "shop-orders.json")` and `str(tmp_path / "shop-orders-rules.yaml")`, and that it holds no `hand-kept.json`. Remove both `shop-orders` files and run `--check` again; assert exit 0.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k "check_dashboards or orphan_generated_files"` (fails before 1.2: the check returns no orphan path and the first CLI check exits 0; passes after 1.2)
- [ ] 1.2 Change `src/devops_cli/grafana/service_dashboard.py`.
  - At `_TAGS` (line 157), add `_GENERATED_TAG: Final = "generated"` and make `_TAGS: Final[tuple[str, ...]] = ("sre", "service", _GENERATED_TAG)`.
  - Add `_has_generated_tag(path: Path) -> bool` beside the output functions. It reads `path.read_text(encoding="utf-8")`, decodes it with `json.loads`, catches `(OSError, UnicodeDecodeError, json.JSONDecodeError)` and returns `False` for those errors. It returns `True` only when the decoded value is a dict, its `tags` value is a list, and `_GENERATED_TAG` is in the list.
  - Add `_is_generated_file(path: Path) -> bool`: return `True` when `path.name.endswith(RULES_SUFFIX)`; else return `path.name.endswith(DASHBOARD_SUFFIX) and _has_generated_tag(path)`.
  - Change `check_dashboards(spec_file: Path) -> list[Path]` at line 1378 to call `outputs = expected_outputs(spec_file)` one time. Keep the loop that appends an expected path when it is not a file or its text differs from the expected text. Build `expected_paths = {path for path, _ in outputs}`. For each `path` in `sorted(spec_file.parent.iterdir())`, append it when `path.is_file()`, `path not in expected_paths`, and `_is_generated_file(path)`. Return `drifted + orphans`. Update the docstring to say that it returns drifted expected paths and orphan generated files in the spec folder; keep orphans in sorted path order.
  - Do not change `expected_outputs`, `write_dashboards`, `dashboard_text`, `service_dashboard`, `burn_rate_rules_yaml`, `DASHBOARD_SUFFIX`, `RULES_SUFFIX`, or the linter. Add no helper module, dependency, setting or state file. Keep every line at 100 characters or fewer, McCabe complexity at or under 10 and nesting at or under 4 (`CONTRIBUTING.md`, Quality limits).
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py`
  - Verification: `$ uv run ruff check --config pyproject.toml src/devops_cli/grafana/service_dashboard.py tests/grafana/test_service_dashboard.py`
  - Verification: `$ uv run mypy src/devops_cli/grafana/service_dashboard.py`

## 2. State the generated-file rule in the command help

Kind: behavior. Reads: `src/devops_cli/commands/grafana.py`, `src/devops_cli/lang/en/help.py`, `tests/grafana/test_service_dashboard.py`. Changes: `tests/grafana/test_service_dashboard.py`, `src/devops_cli/commands/grafana.py`, `src/devops_cli/lang/en/help.py`.

- [ ] 2.1 Write the failing help test first in `tests/grafana/test_service_dashboard.py`: `test_grafana_dashboards_generate_help_states_generated_file_rule` invokes `CliRunner().invoke(app, ["dashboards", "generate", "--help"])`, asserts exit 0, joins the output words with `" ".join(result.output.split())`, and asserts the text holds ``A dashboard JSON file is generated when its `tags` include `generated` `` and ``a rule file is generated when its name ends with `-rules.yaml` ``.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k help_states_generated_file_rule` (fails before 2.2: the current help holds neither rule sentence; passes after 2.2)
- [ ] 2.2 Change the help text. In the docstring of `dashboards_generate` (`src/devops_cli/commands/grafana.py:528-533`), add after the current `--check` sentence: ``With `--check`, an orphan generated file in the folder of `spec_file` also exits 1: a dashboard JSON file is generated when its `tags` include `generated`, and a rule file is generated when its name ends with `-rules.yaml`.`` In `HELP.grafana.generate_check` (`src/devops_cli/lang/en/help.py:1207-1209`), replace the text with: ``Verify committed dashboards and rules match generated output without writing files. Also fails on a generated file in the spec folder that no table produces: a dashboard JSON file is generated when its `tags` include `generated`, and a rule file when its name ends with `-rules.yaml`.`` Keep the source lines at 100 characters or fewer with implicit string concatenation. Do not change `ERRORS.grafana.generate_drift` or `MESSAGES.grafana.generate_check_passed`.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py`
  - Verification: `$ uv run ruff check --config pyproject.toml src/devops_cli/commands/grafana.py src/devops_cli/lang/en/help.py tests/grafana/test_service_dashboard.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/grafana.py src/devops_cli/lang/en/help.py`

## 3. Update the design record and regenerate the command document

Kind: documents. Reads: `docs/DESIGN.md`, `docs/commands/grafana.md`. Changes: `docs/DESIGN.md`, `docs/commands/grafana.md`.

- [ ] 3.1 In the `Grafana` row of `docs/DESIGN.md:282`, after the sentence ``... and `--check` detects drift (#9141).``, add: ``The check also fails and names a generated file in the spec folder that no `[[service]]` table produces: a dashboard JSON file with `generated` in its `tags`, or a rule file whose name ends with `-rules.yaml` (#10530).`` Add `#10530` to the issue list of that row. Write the prose in ASD-STE100.
  - Verification: `$ uv run devops docs check`
- [ ] 3.2 Run `uv run devops docs generate` after 2.2 to write the new docstring and `--check` help into `docs/commands/grafana.md`. Commit the regenerated file and change no other generated document.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## 4. Integration checks

Kind: other. Reads: `Makefile`, `pyproject.toml`. Changes: none.

- [ ] 4.1 Run the dashboard tests together.
  - Verification: `$ uv run pytest -n 4 tests/grafana/test_service_dashboard.py tests/commands/test_grafana.py`
- [ ] 4.2 Run the repository lint target, which runs the manual hooks including `openspec-validate` and the documentation checks.
  - Verification: `$ make lint`
- [ ] 4.3 Run the test suite with the coverage floor.
  - Verification: `$ make test`
- [ ] 4.4 Prove that the change folder is valid.
  - Verification: `$ uv run devops openspec validate 10530-generate-check-misses-an-orphan-generated --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10530-generate-check-misses-an-orphan-generated` as the last commit of the pull request, after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change is deployed, in the folder of the environment repository that holds `services.toml`, run `uv run devops grafana dashboards generate --check services.toml`, and post in one comment on #10530 the exit status and whether the output names an orphan generated file. The result to post is exit 0 with no orphan path; when the command exits 1 and names an orphan path, post that path and file a follow-up issue for the folder.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
