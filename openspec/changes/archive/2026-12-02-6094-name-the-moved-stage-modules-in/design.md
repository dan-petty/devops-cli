# Design

## Decisions

- **Name the six moved stage modules under the stage package in the static trigger set, and keep the stage prompt path.**: The set stays a constant with no read of the filesystem at import, and the census test fails on the next move.
- **Point the three stage eval tests in `tests/github/test_merge_readiness.py` at the new paths.**: They name the old paths, so they fail with the corrected set, and the change updates each one.
- **Add a test that a pull request which changes only the stage paths module gets the stage eval blocker.**: The issue asks for that test, and that module holds the check that the stale set missed.
- **Add a census test that each path of the set names a file of the checkout.**: A move then fails a check instead of going silent, which is the guard that the issue asks for.
- **Take the repository root of the census test from `REPO_ROOT` of the support package.**: A test module outside the support package that reads `__file__` fails the tree check of `devops ci`.
- **Keep the trigger set as one static constant and do not derive it from the stage package.**: A derive reads the filesystem at import and needs a mapping from the installed package path to the repository path.
- **Give each scenario of the modified requirement a path that stays in the trigger set, and keep the three scenario names of the base requirement.**: A modified requirement replaces the whole requirement, so a scenario that names a path the change removes would state a behavior that no test can assert.

## Rejected alternatives

- **Derive the set from the `devops_cli.roadmap.stage` package at import.**: `src/devops_cli/github/merge_readiness.py:548:STAGE_CHANGE_TRIGGER_PATHS: frozenset[str] = frozenset(` shows a static constant; a derive adds a read of the filesystem at import and a mapping from the installed package path to the repository path.
- **Keep each old path in the set as a compatibility trigger.**: `probes` says, word for word: The path `src/devops_cli/roadmap/stage_change.py` is no file at the root of the staging commit, so a trigger path that names no file can never match a changed file.
- **Let the census test find the repository root from the path of its own test file.**: `tests/gate/tree_checks/module_independence.py:20:_SUPPORT = _TESTS / "support"` allows a read of `__file__` only under the support package, so the tree check fails such a test module.
