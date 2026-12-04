# Design

## Decisions

- Modify only the requirement "One build per image", and name `service`, `runner`, `mcp-server` and `uv-seed` in it. The matrix of the job `image` of `.github/workflows/publish.yml` names those four (lines 276 to 299), and the requirement "Each image promotes on its own" already names them (`openspec/specs/release-images/spec.md:16`).
- Keep the revision-label sentence of the requirement. The release sets `org.opencontainers.image.revision=${{ inputs.sha }}` for every image of the matrix in one build step (`.github/workflows/release-image.yml:106`), so the sentence holds for `uv-seed` too.
- Keep the scenario "The release run builds each image once". It proves the one-build rule for each image of the matrix, and its command `uv run devops gh run view <run_id> --log` reads the same jobs after the change.
- Add the finding to `devops openspec check` as a new `GateCheck` member and a `_release_image_findings` function in `src/devops_cli/openspec/gate.py`. The gate is the command that the issue's second criterion runs, it already reads the living specs through the overlap check, and it reports a finding with the check that found it.
- Read the matrix from the `- image: <name>` lines under the job `image` of `.github/workflows/publish.yml`, and read the statement of the requirement `One build per image` from `openspec/specs/release-images/spec.md` up to its first `####`. A tree without either file passes the check, so the dry run and the test trees of the gate keep their behavior.
- Name the missing image in the finding, and name the requirement and the workflow, so a person who reads the failed `openspec` row needs no second lookup.
- Leave the Purpose of the capability as it is, and record the decision on how a Purpose changes in #8025. `CONTEXT.md` gives the writing of a living spec to `openspec archive` alone, and the project records no rule for a Purpose change, so the change names the images in the requirement.

## Rejected alternatives

- Deliver the text delta with no code change: `devops roadmap plan-recheck` refuses it with "skip_specs is false, and every path in `changes` is under tests/, .github/workflows/, docs/, openspec/ or src/devops_cli/ai/knowledge_base/. These paths need no spec delta." A plan of this repository carries a spec delta only with a change outside those paths.
- Write the living spec from a task group: the plan reader refuses it with "`openspec/specs/release-images/spec.md` is under openspec/specs/, and only openspec archive writes living specs", and `_no_living_spec` of `src/devops_cli/roadmap/stage/stage_change.py:577-581` holds the rule.
- Write the Purpose in this change: `openspec/specs/container-image-layers/spec.md` shows why this is undecided. Its Purpose names two images (line 4), while its requirements cover four (lines 90 to 113). The project records no rule for a Purpose change, and #8025 holds that decision, so this change leaves the Purpose to it.
- Name `uv-seed` in "Each image promotes on its own" as well: that requirement already names it (`openspec/specs/release-images/spec.md:16`), so a `MODIFIED` block of it would rewrite one requirement of the capability for no text change.
- Add a sentence about the label of the `uv-seed` image: the `uv-seed` stage is `FROM scratch` and holds `/cache` and `/seed.json` (`Dockerfile:188-190`). The build sets the revision label for every target of the matrix, so a separate sentence claims a rule that the spec already states.
- Change `.github/workflows/release.yml`: it renders the library template and calls `publish.yml`; the matrix sits in `.github/workflows/publish.yml:268-303`. The issue asks for no workflow change.
