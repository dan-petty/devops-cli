# Design

## Decisions

- **The diff scan goes to the background.** It is the slower scan and needs nothing from the texts. The hook then waits for it, and an exit code other than 0 of one of the scans refuses the push, as before.
- **A temporary file for the diff scan.** A shell cannot take the output of a background command in a variable. The output is redacted, so the file holds no domain. A trap on `EXIT` deletes it, also when the time limit ends the hook.
- **A limit of 8 s.** The parallel scans took 1.1 to 5.9 s at a load of 13 to 15 on 16 CPUs. The other limits and the rest of a push leave 3 s of the budget that `test_the_pre_push_hooks_end_before_the_agent_shell_limit` checks.

## Rejected alternatives

- **Only a higher limit.** The sequence needs up to 8.3 s, and the budget permits 8 s.
- **One scan of one text.** Its output names the commit but not the file (see the design of #11480).

## Risks

- A push that names the domain in a merge of three parents starts gitleaks a third time, for its own output. On a busy host, this push can reach the limit. The hook refuses it in both cases.
