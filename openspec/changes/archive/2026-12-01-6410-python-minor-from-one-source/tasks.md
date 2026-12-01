# Tasks

## 1. The source takes the Python version from the project or the interpreter

Kind: behavior.

- [x] 1.1 Write the failing tests of the floor, the default image, the review floor and the type check
  - Verification: `$ uv run devops ci test tests/config/test_metadata.py tests/config/test_default_python_image.py tests/ci/test_typecheck.py`
- [x] 1.2 Implement them, and delete the literals, the type check option and the `python_version` row
  - Verification: `! git grep -nE 'DEFAULT_PYTHON_VERSION|DEFAULT_ANALYSIS_PYTHON_FLOOR|python_version_check' -- src tests`
- [x] 1.3 Regenerate the documentation with `devops docs generate`
  - Verification: `$ uv run devops ci docs`

## 2. Images, workflows and Renovate

Kind: other.

- [x] 2.1 Take the minor from `.python-version` in `Dockerfile` and `smoke.Dockerfile`, and remove the setup-uv inputs
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor,hadolint`
- [x] 2.2 Remove the custom managers, the Python cap and the note from `.github/renovate.json`
  - Verification: `$ npx --yes --package renovate renovate-config-validator --strict .github/renovate.json`
- [x] 2.3 Update `docs/SDLC.md` and `ARCHITECTURE.md`
  - Verification: `$ uv run devops ci docs`
- Pending a person: approve no Python 3.15 update on the Dependency Dashboard before #7291 can be built.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
