# Tasks: #8889

## 1. Behavior

- [x] 1.1 Add the test `test_each_program_that_a_step_requires_is_a_tool_of_the_image` to `tests/roadmap/test_roadmap_runner_tools.py`. It fails on `origin/main` and names `rumdl`, `vale` and `lychee` with the file and line of each call.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_runner_tools.py -k step_requires`
- [x] 1.2 Make `rumdl`, `vale` and `lychee` image tools of source `devtools` in `src/devops_cli/roadmap/runner_tools.py`, and remove `vale` from `NOT_IN_RUNNER`.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_runner_tools.py tests/roadmap/test_live_allowlist.py`
- [x] 1.3 Move each reference to the devtools image from 1.12.6 to 1.13.0 with the index digest of `skopeo inspect`.
  - Verification: `$ git grep -n 'dan-petty/devtools:1.12.6' -- ':!openspec/changes/archive'` prints nothing.
- [x] 1.4 Build the runner image and the stage `runner-smoke`, and run the three programs as UID 10001 with `HOME` on an empty directory.
  - Verification: `$ podman build -f smoke.Dockerfile --target runner-smoke --build-arg RUNNER_IMAGE=<runner tag> .`

## 2. Documents

- [x] 2.1 Name the step test and the three programs in `docs/CLUSTER.md` and in the module text of `runner_tools.py`.
  - Verification: `$ uv run devops docs check`
