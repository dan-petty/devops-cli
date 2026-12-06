# Design

## Decisions

- **The rule goes in every repository**: the owner direction of 2026-12-01 in #8045 is "match commitizen and the industry defaults, and use best practice where there is a gap", and its rules replace each stricter or different rule. commitizen allows a `!` and a `BREAKING CHANGE` footer (`openspec/specs/commit-message-form/spec.md:10`), and release-please raises the minor version for them before `1.0.0` (`release-please-config.json:6`). So the plan form holds no rule of a breaking change, in devops-cli too. Evidence: `CONTRIBUTING.md:207`.
- **No project profile fact**: a fact that each repository must set false is a custom rule that #8045 replaces, and the refusal is 2 lines of one module (`src/devops_cli/roadmap/pull_form.py:232-233`). A profile table, a field, a keyword argument of two functions and a reader in `devops pr create` would be larger than the rule that they guard.
- **The message goes with the rule**: `form_body_breaking` has no other reader (`git grep -n form_body_breaking -- src tests .devops` printed the rule and the message only), so it leaves `src/devops_cli/lang/en/messages.py` in the same pull request (Zero Zombie Code, `CONTRIBUTING.md:43`).
- **No new check and no option**: the title check is commitizen's work (#8045, #8301), and a body has no breaking-change rule in an open tool. An option of `devops pr create` would be a custom rule with one more switch.
- **The plan body of the stage job follows with no code**: `pull_request_body` of `src/devops_cli/roadmap/stage/stage_change.py` and `devops pr create` both call the one check, so a body with a breaking change passes in both places when the rule goes. Evidence: `grep -rn "build_plan_body(" src/` printed `src/devops_cli/roadmap/pull_form.py:334` and `src/devops_cli/roadmap/stage/stage_change.py`.

## Rejected alternatives

- **The profile fact `pull_request.refuse_breaking` of the plan #8329**: it keeps a custom rule that #8045 replaces, and the issue body rejects it. Its tasks added a profile table, a field and a `refuse_breaking` argument to three functions (task 1.2, 2.2 and 3.2 of that plan) for a rule of 2 lines (`src/devops_cli/roadmap/pull_form.py:232-233`).
- **A list of repository names in the code**: a name list needs a code change for each repository, and it refuses the text where an open tool allows it.
- **Read `release-please-config.json`**: it couples the plan form to one release tool, and `devops pr create` reads no release file today (`grep -n "release" src/devops_cli/commands/pr.py` printed nothing).
- **An option of `devops pr create`**: an option is not the repository asking for the rule, and each run of the job would pass it.
- **commitlint**: it reads one config per repository and allows the mark by default, but it implements no pre-1.0.0 policy, refuses no body, and runs outside `devops pr create` and `devops pr edit` (the alternatives block of the issue).
