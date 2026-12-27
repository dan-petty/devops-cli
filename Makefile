# Build targets that call an open tool through its own command line. Each target names the files
# it writes; commit them, and never edit them by hand.

# The four targets of a developer and of CI (#8041): `install`, `lint`, `test` and `build`. Each
# calls an open tool through its own command line, so a person and a CI job run the same command.

# `install` sets up the checkout: the Python environment of uv.lock, the Node tools that
# package-lock.json pins (OpenSpec and the packages of the UI bundle, #6409) and the git hooks of
# `.pre-commit-config.yaml`.
.PHONY: install
install:
	uv sync --all-groups --all-extras
	npm ci --ignore-scripts
	uv run pre-commit install

# `lint` runs every static check, each one a hook of `.pre-commit-config.yaml`, over all files.
# The stage `manual` holds the checks that only CI and this target run.
.PHONY: lint
lint:
	uv run pre-commit run --all-files --hook-stage manual --show-diff-on-failure

# `test` runs the test suite with coverage. `SHARDS=<n> SHARD=<k>` runs the part `k` of `n` of
# the suite, which CI runs on its own runner (#3050): the part passes its own test files to
# pytest, because a plugin that splits after collection makes each xdist worker collect the whole
# suite, 57 s of 28,900 tests (#2371). A part keeps its coverage data and checks no floor: the
# CI job `Tests & Coverage` joins the parts and applies `fail_under` of pyproject.toml.
SHARD ?= 1
SHARDS ?= 1
PYTEST ?= uv run --no-sync pytest --durations=50 --cov=src
.PHONY: test
test:
ifeq ($(SHARDS),1)
	$(PYTEST) --cov-report=term-missing
else
	$(PYTEST) --cov-report= --cov-fail-under=0 --snapshot-warn-unused -rfEs --junitxml=.data/junit.xml \
		$(shell uv run --no-sync python -m devops_cli.core.test_shards $(SHARD) $(SHARDS))
endif

# `test-bwrap` runs the contract tests of the real sandbox: the cases with the mark `bwrap`, which a
# default test run deselects (#2149, #4715). Each test ends after 60 s, under the step limit of CI.
.PHONY: test-bwrap
test-bwrap:
	uv run --no-sync pytest -m bwrap -n 0 --timeout=60 tests/sandbox/test_host_sandbox.py tests/ai/test_tool_executor_contract.py

# `test-openspec` runs the contract tests of the pinned OpenSpec CLI: the cases with the mark
# `openspec_contract`, which a default test run deselects (#5250, #8639). Each test ends after 60 s,
# under the step limit of CI. The target also runs the contract test of the digest plugin with the
# pinned Kilo, the mark `kilo_contract`, because the same image and the same CI step hold both
# programs (#11861).
.PHONY: test-openspec
test-openspec:
	PATH="$(CURDIR)/node_modules/.bin:$$PATH" uv run --no-sync pytest -m "openspec_contract or kilo_contract" -n 0 --timeout=60 tests/openspec/test_openspec_contract.py tests/roadmap/stage/test_roadmap_stage_validate.py tests/github/onboard/test_onboard_openspec.py tests/commands/test_brain_hooks_kilo.py

# `test-browser` runs the Playwright layout checks on Chrome: the cases with the mark `browser`,
# which a default test run deselects (#8639). Each test ends after 60 s, under the step limit of CI.
.PHONY: test-browser
test-browser:
	uv run --no-sync pytest -m browser -n 0 --timeout=60 tests/roadmap/project_review/test_review_page_browser.py tests/design/test_hosted.py tests/design/test_report_layout.py tests/design/test_phosphor.py tests/design/test_web_theme.py tests/docs/test_vue_site_layout.py

# `mutate` runs mutmut over the functions that match `MUTANTS`, a glob over the names that mutmut
# gives a function: `make mutate MUTANTS='devops_cli.ai.personas.*'` (#853, #8042). mutmut copies the
# source and the tests into `mutants/`, and its trampolines need a git repository there.
MUTANTS ?= devops_cli.*
.PHONY: mutate
mutate:
	git init -q mutants
	uv run mutmut run $(MUTANTS)

# `build` makes the sdist and the wheel.
.PHONY: build
build:
	uv build --quiet

# Style Dictionary on PATH: the devtools image installs it in /usr/local/bin (#8137).
# docs/DESIGN.md gives the steps.
STYLE_DICTIONARY ?= style-dictionary

# The token build: design/tokens/*.tokens.json to docs/assets/css/tokens-*.css,
# src/devops_cli/design/tokens-*.{css,json}, and src/devops_cli/design/hosted/*.css
# (docs/DESIGN.md, "Token pipeline"). The first line deletes each output, so an output that no config
# and no `cat` line writes shows as deleted in git (#11055). `style-dictionary clean` deletes only the
# files that a config names. When the build stops part-way, `git restore` gives the outputs back.
.PHONY: design-tokens
design-tokens:
	rm -f docs/assets/css/tokens-*.css src/devops_cli/design/tokens-*.css src/devops_cli/design/tokens-*.json src/devops_cli/design/hosted/*.css
	$(STYLE_DICTIONARY) build -c design/sd/base.json
	$(STYLE_DICTIONARY) build -c design/sd/light.json
	$(STYLE_DICTIONARY) build -c design/sd/dark.json
	$(STYLE_DICTIONARY) build -c design/sd/dark-explicit.json
	$(STYLE_DICTIONARY) build -c design/sd/dark-docs.json
	$(STYLE_DICTIONARY) build -c design/sd/hosted/argocd-light.json
	$(STYLE_DICTIONARY) build -c design/sd/hosted/argocd-dark.json
	$(STYLE_DICTIONARY) build -c design/sd/hosted/gitea-light.json
	$(STYLE_DICTIONARY) build -c design/sd/hosted/gitea-dark.json
	cat src/devops_cli/design/tokens-base.css src/devops_cli/design/hosted/tokens-argocd-light.css src/devops_cli/design/css/hosted/argocd.css > src/devops_cli/design/hosted/argocd-light.css
	cat src/devops_cli/design/tokens-base.css src/devops_cli/design/hosted/tokens-argocd-dark-explicit.css src/devops_cli/design/css/hosted/argocd.css > src/devops_cli/design/hosted/argocd-dark.css
	cat src/devops_cli/design/tokens-base.css src/devops_cli/design/hosted/tokens-argocd-light.css src/devops_cli/design/hosted/tokens-argocd-dark.css src/devops_cli/design/css/hosted/argocd.css > src/devops_cli/design/hosted/argocd.css
	cat src/devops_cli/design/tokens-base.css src/devops_cli/design/hosted/tokens-gitea-light.css src/devops_cli/design/hosted/tokens-gitea-dark.css src/devops_cli/design/hosted/tokens-gitea-dark-explicit.css src/devops_cli/design/css/hosted/gitea.css > src/devops_cli/design/hosted/gitea.css

# `web-ui` writes the packaged web assets (ADR 0075): Vite builds the shared Vue 3 + Hummingbird +
# OpenUI bundle into `ui/`, and `vendor/` gets the Chart.js file of the installed package. The
# version of that package goes into `vendor/chart.js.version`. The published path of Chart.js
# holds it, so a new file never gets an old path (#11061).
WEB_UI_ASSETS := src/devops_cli/roadmap/project_review/assets
.PHONY: web-ui
web-ui:
	./node_modules/.bin/vite build --config web/vite.config.mjs
	cp node_modules/chart.js/dist/chart.umd.min.js $(WEB_UI_ASSETS)/vendor/chart.umd.min.js
	node -p 'require("./node_modules/chart.js/package.json").version' > $(WEB_UI_ASSETS)/vendor/chart.js.version
	@python3 -c 'from pathlib import Path; [p.write_bytes(b if b.endswith(b"\n") else b + b"\n") for p in Path("$(WEB_UI_ASSETS)").glob("*/*") if p.is_file() and (b := p.read_bytes())]'

# `web-ui-check` runs `web-ui` and fails when the assets of git are not its output (#10939).
# `git add --intent-to-add` makes a new file of the build show in the diff, and `--ignore-removal`
# keeps a file that the build deletes in the index, so the diff shows it as deleted. Run
# `npm ci --ignore-scripts` first, so the build reads the packages of package-lock.json.
.PHONY: web-ui-check
web-ui-check: web-ui
	git add --intent-to-add --ignore-removal -- $(WEB_UI_ASSETS)
	@git diff --exit-code --stat -- $(WEB_UI_ASSETS) || { \
		echo "The packaged UI bundle or Chart.js copy of git is not the build of its sources." >&2; \
		echo "Run 'npm ci --ignore-scripts' and 'make web-ui', then commit $(WEB_UI_ASSETS)." >&2; \
		exit 1; }
