# Design

## Decisions

- **The diff scan goes to the background.** It is the slower scan. It runs at the same time as the scan of the texts, and the hook waits for both.
- **Both scans write to one pipe, and only one text passes.** The two scans run in one command substitution. The text of the substitution holds the output of the diff scan, then the two exit codes, then the report of the other scan. The push passes only when this text is exactly two exit codes of 0 and an empty report. So a lost output cannot look like a clean scan.
- **A limit of 8 s.** The parallel scans took 1.1 to 5.9 s at a load of 13 to 15 on 16 CPUs. The other limits and the rest of a push leave 3 s of the budget that `test_the_pre_push_hooks_end_before_the_agent_shell_limit` checks.

## Rejected alternatives

- **A temporary file for the output of the diff scan.** gitleaks exits 0 when its `git log` fails, and its output is then the only sign. On a full disk, the file stayed empty, and a push of a merge commit that named the domain passed. The file can also hold the path of a file that names the domain, and a signal can leave it behind.
- **Only a higher limit.** The sequence needs up to 8.3 s, and the budget permits 8 s.
- **One scan of one text.** Its output names the commit but not the file (see the design of #11480).

## Risks

- Each push that the hook refuses starts gitleaks a third time, for its own output. On a busy host, such a push can reach the limit, and the message then names no place. The hook refuses it in both cases.
