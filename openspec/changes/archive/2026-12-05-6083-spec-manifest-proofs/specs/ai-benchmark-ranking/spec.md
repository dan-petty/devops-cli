## MODIFIED Requirements

### Requirement: Dependencies declared
The project SHALL declare numpy and pytrec-eval-terrier as direct runtime dependencies in pyproject.toml and SHALL resolve both in uv.lock, with a linux x86_64 wheel of each.

#### Scenario: Lockfile holds the direct dependencies and their wheels
- **WHEN** `uv run pre-commit run uv-lock-check --all-files --hook-stage manual` and `uv run pre-commit run uv-check --all-files --hook-stage manual` check `pyproject.toml` and `uv.lock`
- **THEN** both hooks pass for `numpy` and `pytrec-eval-terrier` with linux `x86_64` wheels resolved in `uv.lock`

### Requirement: Type stub for pytrec_eval
The project SHALL type pytrec_eval with a stub module under typings, SHALL add no mypy override for it, and MUST NOT raise the suppression ceiling for mypy overrides.

#### Scenario: Stub holds the names and no override names the library
- **WHEN** `uv run pre-commit run mypy --all-files --hook-stage manual` type-checks `src` against `typings/`
- **THEN** mypy passes without a `pytrec_eval` override in `pyproject.toml`, keeping the override ceiling at 1 and typing `RelevanceEvaluator` and `evaluate`

### Requirement: Service image smoke test imports the libraries
The Service Image check SHALL build the image, and the smoke probe of each workflow SHALL import numpy and pytrec_eval from the installed environment.

#### Scenario: Smoke probe names both imports
- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual` and `uv run pre-commit run zizmor --all-files --hook-stage manual` validate `.github/workflows/ci.yml` and `.github/workflows/release.yml`
- **THEN** both workflows validate cleanly and run identical smoke probes that import `numpy` and `pytrec_eval`
