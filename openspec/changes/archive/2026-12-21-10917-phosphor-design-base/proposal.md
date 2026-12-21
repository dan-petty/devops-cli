# Proposal: #10917

## Why
The owner set one look for each page of the project and of its sites: the concept "phosphor session" (#10917). The light theme is a paper teletype printout, and the dark theme is a phosphor CRT. The design base cannot give that look. `design/tokens/` holds none of the variables of the concept, each site copies the base variables by hand and adds a layer of its own, and `docs/DESIGN.md` names no page component. The items that change the docs site, the reports and the sites wait for the design base.

## What Changes
- Add 13 tokens to `design/tokens/light.tokens.json` and `design/tokens/dark.tokens.json` with the same names: the colors `color.phosphor`, `color.amber`, `color.screen`, `color.band`, `color.strip` and `color.hole`, the glow colors `color.glow.text`, `color.glow.art` and `color.glow.screen` (each with an `alpha`), the sizes `size.band` and `size.band-period`, and the blur radii `glow.blur.text` and `glow.blur.art`. Add the size `size.feed` to `design/tokens/base.tokens.json`. `color.phosphor` and `color.amber` hold a contrast rule of 4.5:1 on `color.bg`, `color.surface` and `color.screen`.
- Add the stylesheet `src/devops_cli/design/css/phosphor.css` with one class for each of the 11 components and the hero frame. It reads only token variables.
- Add `devops_cli.design.export` and the command `devops design export --out <dir>` with the option `--check`. The command is new behavior that a user sees, so the change has a spec delta.
- Add `devops_cli.design.phosphor_css()`, which gives the token CSS layers and the stylesheet as one text.
- Change `docs/DESIGN.md`: the section "Phosphor layer" with the tokens, the rules and the components, and the token counts. The chart rules C1 to C15, the table rules T1 to T10 and the Grafana rules do not change.
- Delete `_TOKEN_CSS_FILES` of `src/devops_cli/design/report.py`: the report bundle reads `TOKEN_CSS_FILES` of `devops_cli.design.export`.

## Capabilities
- `design-tokens`: change the token count and the count of the contrast rules, and add the requirements of the phosphor tokens, the feed strips, the component stylesheet, the design spec and the export command.

## Impact
- `design/tokens/base.tokens.json`, `design/tokens/light.tokens.json`, `design/tokens/dark.tokens.json` and each output of `make design-tokens` under `docs/assets/css/` and `src/devops_cli/design/`. The hosted bundles of Argo CD, Gitea and the start page get the 14 new variables and use none of them.
- `src/devops_cli/design/css/phosphor.css`, `src/devops_cli/design/export.py`, `src/devops_cli/design/__init__.py`, `src/devops_cli/design/report.py`.
- `src/devops_cli/commands/design.py`, `src/devops_cli/main.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`.
- `tests/design/`, `tests/commands/test_design_export.py`, `tests/support/design_tokens.py`.
- `docs/DESIGN.md`, `docs/commands/design.md`, `docs/CLI_REFERENCE.md`, `docs/index.md`.
- The change fits one pull request.

## Feasibility
- **The token build.** `make design-tokens` with Style Dictionary 5.8.1 (`style-dictionary --version`) builds a DTCG color that has an `alpha` as `rgba()`: `grep color-glow-text src/devops_cli/design/tokens-dark.css` gives `--color-glow-text: rgba(126, 217, 155, 0.35);`. The build gives no warning with `log.warnings` set to `"error"`.
- **The contrast rules.** `uv run pytest tests/design/test_contrast.py` computes 43 rules for each theme, and each rule holds. The lowest ratios of the new text colors are 5.94:1 (light amber on surface) and 8.63:1 (dark amber on surface).
- **The ast-grep rule.** `.ast-grep/rules/css-color-literal.yml` scans `src/devops_cli/design/css/**`, so it scans `phosphor.css` with no change of the rule. The rule permits `transparent`, `inherit` and `currentColor`.
- **The command group.** `grep -n '"design"' src/devops_cli/main.py` found no `devops design` group before this change, so the change adds the group.
- **One premise of the issue holds for one size of three.** The section "Proposed design" of #10917 puts the three sizes in `design/tokens/base.tokens.json`, because "Sizes do not change with the theme". The concept gives the feed width one value, `1.5rem`, so `size.feed` is in the base file. The concept gives two values to each band size: the band is `2.4rem` on paper and `1px` on glass, and the period is `4.8rem` and `3px`. The body of #10917 asks for "variables with a value for each theme". Thus `size.band` and `size.band-period` are in the two theme files. The concept hides the feed strips of the dark theme with a clear color and an opacity of zero, so the colors `color.strip` and `color.hole` hold an `alpha` of zero in the dark theme.

## Existing Tool Considered
Style Dictionary (Apache-2.0, pinned in `package-lock.json`) builds the new tokens with its built-in formats `css/variables` and `json/flat` (ADR 0024). The alternatives check of 2026-12-21 in #10917 found no open tool that gives the 11 components of the concept on these tokens. The report bundle keeps Hummingbird (ADR 0075). The project builds the component stylesheet and the export command: about 12,000 tokens and 3 hours to write, test and document them, and about 2,000 tokens for each later fix. The change deletes `_TOKEN_CSS_FILES` of `src/devops_cli/design/report.py`.
