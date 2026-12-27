# Tasks

## 1. Check the unpacked size

Kind: behavior. Changes: `.github/scripts/image-smoke.sh`, `tests/invariants/test_image_smoke.py`.

- [x] 1.1 Add the test, which runs the script with a program in place of `docker`. Each case fails on the script before the change
  - Verification: `$ uv run pytest -n 0 --no-cov tests/invariants/test_image_smoke.py`
- [x] 1.2 Add the sizes of `docker history` in one function, and call it for both images with their limits. Delete the two checks that read the size of `docker image inspect`
  - Verification: `$ uv run pytest -n 0 --no-cov tests/invariants/test_image_smoke.py`
  - Verification: `$ shellcheck .github/scripts/image-smoke.sh`

## 2. Name the unpacked size

Kind: documents. Changes: `docs/CLUSTER.md`.

- [x] 2.1 Name the unpacked layers, the new limit and the sizes with devtools 1.19.5 in `docs/CLUSTER.md`
  - Verification: `$ uv run devops docs check`
  - Verification: `$ ! git grep -n -e 7000000000 -- .github docs openspec/specs`

## Workflow follow-up

- Pending an agent: after the first release with this change, run `uv run devops gh run view <run_id> --log` for its run of `release.yml`. The jobs `Publish / Runner Image / Verify` and `Publish / MCP Server Image / Verify` each print one line with the unpacked size and the limit. Post the two lines in one comment on #11927.
