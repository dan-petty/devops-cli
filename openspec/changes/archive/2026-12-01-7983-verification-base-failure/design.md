# Design

## Decisions

- The preset table decides which commands the job proves: the documents check of each preset, minus the one of the preset of the repository. The code names no command text.
- The job runs the command on the base commit before the first step, so the result is about the repository and not about the work of a model. It checks out the base in the same checkout, which keeps the environment of the run, and goes back to the branch. The proof costs one run of the command and no token.
- A branch that holds work of an earlier Job gets the same proof, because the base holds none of that work.
- Only exit 1 gives `plan_defect`. A signal or a time limit keeps its own class, as a step reads exit 1 as the failure that a repair turn can fix.
- A command that passes changes nothing: its step runs it again, so a change that breaks it still fails and still gets repair rounds.
- A plan request in a turn of a group step that left a verification command failing ends the rounds. A request with no changed file already ends the first turn, so the agent gains no way past a check: the same rules judge the request. A fix step keeps its rounds, because the job judges no request there.

## Rejected alternatives

- Stop each verification command that also fails on the base commit. A verification command fails on the base by design: each `behavior` group names the same command as `fails on the base` and as `passes`, and 51 of 58 `grep` commands of the homelab plans fail on the unchanged branch. The rule removes the repair rounds from correct plans.
- Compare the output of the failed command with its output on the base. A negative search or a quiet `grep` gives equal output when a repair can still pass it, and a documents check shifts its line numbers after an edit.
- Accept the claim of the agent that a command fails on the base and replace the command. An amendment then removes a check that the change must pass.
- Allow an amendment to name any command of the repository. The command that the agent proposed in homelab#361 prints a help text, so it proves less than the check that it replaces.
- Refuse the command by the preset with no run. The check can pass in a repository, and the refusal then removes a check that works.
- Change only the stage job. The plans that exist keep the command.
