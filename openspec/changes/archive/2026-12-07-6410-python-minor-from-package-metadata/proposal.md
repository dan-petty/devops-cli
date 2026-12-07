# Read the Python minor from the package metadata

## Why

Closes #6410. Python files under `src/` copy the minor `3.14`: the fallback literals of `metadata.py`, `kb.py` and `canary.py`, `DEFAULT_ANALYSIS_PYTHON_FLOOR`, and seven `python:3.14-slim` image defaults. `_parse_python_version` reads only a leading `>` or `>=`, so `~=3.13` and `<4,>=3.13` give the specifier text and `>=3.13.1` gives `3.13.1`. A new Python minor (#7291) needs a hand edit of each copy. `pyproject.toml` already owns the value (`requires-python`, `[tool.mypy] python_version`). #8578 deleted `devops ci` with `DEFAULT_PYTHON_VERSION`, so the Renovate manager pattern, two descriptions, `docs/SDLC.md` and one requirement name a constant that no longer exists.

## What Changes

- `config/metadata.py` gets `python_minor_of`, which parses a `requires-python` specifier with `packaging.specifiers.SpecifierSet` and takes the major and minor of the lowest `>=`, `~=`, `==` or `>` bound. The `_DEFAULT_METADATA` literal becomes `_default_metadata()`, which reads the running interpreter at call time. `get_project_python_version` returns the minor in this order: the `requires-python` of the project file, the `Requires-Python` of the installed distribution, the interpreter. `get_python_floor` gives the Ruff target `py<major><minor>`.
- `config/defaults.py` gets `default_python_image()`, which gives `python:<major>.<minor>-slim` from `sys.version_info`. The seven image defaults call it, and the image stays a user option. `DEFAULT_ANALYSIS_PYTHON_FLOOR` goes.
- `review/analysis.py`, `review/canary.py` and `ai/kb.py` take the floor and the pin from the helpers. `default_environment_facts` takes the `pyproject.toml` of the reviewed project, and the group analysis of a review passes it.
- The two comments of `ai/gateway_bench.py` name no minor.
- `.github/renovate.json` drops the `defaults.py` pattern and the `DEFAULT_PYTHON_VERSION` alternative of the custom manager, the matching sentences of its descriptions, and the `python:3.<minor>-slim` part of the migration note. `docs/SDLC.md` drops the `DEFAULT_PYTHON_VERSION` example.
- The requirement "Every pin of the repository has a Renovate manager" loses its exception, and the new capability `python-minor-source` states the helper rules.

## Capabilities

- `python-minor-source`: one helper and one image default give the Python minor.
- `release-concurrency-and-renovate`: no exception for `DEFAULT_PYTHON_VERSION`.

## Impact

A new Python minor needs no edit of any file under `src/`. The default floor of a review follows the reviewed project. The tool listing of `devops mcp` keeps `python:3.14-slim` as the default image, because the running interpreter is 3.14. The checks that the issue lists for `devops ci` (`TYPECHECK_OPTIONS`, `_verify_python_314_environment`, `python_version_check`) hold already: #8578 deleted that command.

## Feasibility

On `origin/main`, `git grep -nE 'DEFAULT_PYTHON_VERSION|DEFAULT_ANALYSIS_PYTHON_FLOOR|"py314"|"3\.14"|">=3\.14"|\(3, 14\)|python:3\.14-slim' -- 'src/**/*.py'` found 18 lines, and after the change it prints nothing. `packaging` is a dependency (`pyproject.toml`) and parses all four specifiers of the issue.

## Existing Tool Considered

`packaging.specifiers.SpecifierSet` and `importlib.metadata`, from the standard tooling that the project already depends on. They parse the specifier and read the installed distribution, so no parser is written. The regex `_parse_python_version` was the only code that the change replaces.
