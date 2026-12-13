# Design

## Decisions

- **Delete the branch, do not keep it for a later harness release.** A branch for a leaf that `Coder` does not hold is dead code. A later release that adds the leaf shows itself: the clearing would then use the window of the model, and the test of the clearing (`test_the_context_limit_of_coder_is_a_share_of_the_window_of_the_task`) would still hold. No guess about a future release stays in the code.
- **The pull request has the type `refactor`.** The change removes code that never ran, so no behavior changes and no defect test can fail on the base. The workflow `fail-to-pass.yml` runs its job only for a fix title. The type `refactor` is a listed type, so the check `Hidden Type Ships No Runtime Code` passes.
- **The rule goes in `docs/SDLC.md`, in the bullet list of Renovate.** The list already says "do not push to `renovate/*`" for a lockfile conflict. The new bullet covers the case of a red pull request that needs product code, and it names the cause that the squash commit of #9464 shows.
- **No new check.** The check of the title against the changed paths exists, and it passed. The squash message is fixed before the merge, so no check of the final commit can run in time. An own draft pull request has the title that the agent chose, the review of a draft and its own `Closes` line.

## Rejected alternatives

- **Add a check that compares the final commit type with the changed paths.** The final commit exists only after the merge, and the existing check already tests the title that GitHub uses for an ordinary pull request.
- **Edit the body of #9464 with a release-please override.** The commit is inside the tag v0.342.3, so an override cannot change a changelog that is already released.
- **Push the follow-up commits to `renovate/pydantic-ai`.** The pull request is merged, so a push there reaches no branch of `main`.
