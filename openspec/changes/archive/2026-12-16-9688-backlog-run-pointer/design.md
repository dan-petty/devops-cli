# Design

## Decisions

- **Edit the archived text, do not leave the bullets.** The inbox lists a `Pending an agent:` bullet of an archived change as due agent work. A bullet that no agent can run (it needs a person to set `roadmap.brain.private_rules_path`) would stay on the list for the whole retention window and hide real agent work.
- **Part A gets its own issue, #10270.** The issue holds the steps, the acceptance criteria and the blocker, so the work is not lost. #9688 closes with Part B, which is delivered.
- **Make the closing pull request carry its own change.** The repository needs a change folder archived for the issue that a pull request closes, so this change records the edit.

## Rejected alternatives

- **Leave the archived text as it is and close #9688.** The inbox would list the two bullets for the retention window. The same cause that the change removes would remain.
- **Post an agent result comment on #9688 to silence the inbox.** The inbox hides a bullet when the issue holds a result comment, but the comment would claim a result that did not run. That is a false record.
- **Run Part A with the gate of this workstation.** The gate refuses public promotion (`public_allowed` false), and no gate rule finds personal profile data in a note. The issue says such a note stays local.
