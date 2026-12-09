# Design

## Decisions
- `.python-version` names the minor, `3.15`. uv then picks any Python 3.15 patch that the image has, so the pin follows the devtools image with no edit.
- The minor stays the same as `requires-python` and the CI workflows. The helper `get_project_python_version` already reads only the minor.

## Rejected alternatives
- Keep the patch and let Renovate move it with the devtools image. The two updates are separate pull requests, so main stays red between them.
- Delete `.python-version`. uv then reads only `requires-python`, but the local tools and the editor lose the pin of the minor.
- Allow a Python download in the runner image. This breaks the rule of no download at build time and adds a network need.
