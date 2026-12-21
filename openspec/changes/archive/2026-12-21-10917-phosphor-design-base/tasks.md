# Tasks

## 1. Phosphor tokens

Kind: behavior.

- [x] 1.1 Write failing tests for the 14 tokens of the layer in both themes, the 43 contrast rules of each theme and the changed token counts
  - Verification: `$ uv run pytest -n 0 tests/design/test_phosphor.py tests/design/test_tokens.py tests/design/test_contrast.py`
- [x] 1.2 Add the tokens to `design/tokens/base.tokens.json`, `design/tokens/light.tokens.json` and `design/tokens/dark.tokens.json`, and run `make design-tokens`
  - Verification: `$ uv run pytest -n 0 tests/design/test_phosphor.py tests/design/test_tokens.py tests/design/test_contrast.py`

## 2. Component stylesheet

Kind: behavior.

- [x] 2.1 Write failing tests for the classes, the token-only values, the media rules, the intro, the hero heading and the glow of `phosphor.css`
  - Verification: `$ uv run pytest -n 0 tests/design/test_phosphor.py`
- [x] 2.2 Add `src/devops_cli/design/css/phosphor.css`
  - Verification: `$ uv run pytest -n 0 tests/design/test_phosphor.py tests/design/test_design_spec.py`
- [x] 2.3 Scan the stylesheet with the rule `css-color-literal`
  - Verification: `$ uv run pre-commit run ast-grep-scan --hook-stage manual --all-files`

## 3. Export command

Kind: behavior.

- [x] 3.1 Write failing tests for `devops design export`, its option `--check`, its dry run and `phosphor_css()`
  - Verification: `$ uv run pytest -n 0 tests/commands/test_design_export.py tests/design/test_phosphor.py`
- [x] 3.2 Add `devops_cli.design.export`, the command group `devops design` and its language entries, and regenerate the command pages with `devops docs generate`
  - Verification: `$ uv run pytest -n 0 tests/commands/test_design_export.py tests/design/test_report_css.py`

## 4. Documents

Kind: other.

- [x] 4.1 Add the section "Phosphor layer" to `docs/DESIGN.md`, change the token counts and the rules that the layer changes, and keep the chart rules, the table rules and the Grafana rules
  - Verification: `$ uv run pytest -n 0 tests/design/test_design_spec.py`
- [x] 4.2 Check the generated documents
  - Verification: `$ uv run devops docs check`

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
