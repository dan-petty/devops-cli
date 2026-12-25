# Design

## Decisions

- **One hook with two stages.** The search for the private config is about 15 lines of shell, and a second hook would copy it. The hook scans the pushed commits when pre-commit sets `PRE_COMMIT_TO_REF` or `PRE_COMMIT_LOCAL_BRANCH` (`pre_commit/commands/run.py`), and else the staged changes.
- **The range is each pushed commit that `refs/remotes/origin/main` does not have.** `commitizen-branch` uses the same start. With no such ref, the range is each commit that no branch of the remote has, so the first push to an empty remote scans the whole history. `git rev-parse` turns both forms into commit hashes, so a remote name with a space cannot break the arguments of gitleaks.
- **`--diff-merges=remerge` for the diffs.** `git log -p` shows no diff for a merge commit. A domain only in the resolution of a conflict gave exit 0 without the option and exit 1 with it.
- **The combined diff for a merge of three or more parents.** `remerge` prints nothing for such a merge, so a domain in it gave exit 0. `git log --cc --min-parents=3` gives its text to the second scan.
- **`--no-color` for the diffs.** With `color.diff` or `color.ui` set to `always`, gitleaks reads no line of the diff, prints nothing and exits 0. The scan of a commit has the same gap, because gitleaks makes that diff itself; the scan of the push then finds the domain.
- **`gitleaks stdin` for the messages and names.** `gitleaks git` reads only added lines. The JSON report gives the line number of each match, and the hook finds the commit from that line. In a text of 3,000 commits, each of the 663 line numbers was exact.
- **Any output of the diff scan refuses the push.** gitleaks 8.30.1 exits 0 with "no leaks found" when its `git log` fails, for example for an unknown commit. With `--log-level error`, a clean scan prints nothing.
- **The output holds the rule and the place only.** `--redact` does not hide a match in a path. The hook scans its own output, and leaves out the paths when one holds the match.
- **`always_run`.** pre-commit skips a hook when the range changes no file, such as a commit and its revert, or an empty commit with the domain in its message.
- **The 5 s come from `zizmor`.** The limits and the rest of a push add up to 119 s of less than 120 s (`test_the_pre_push_hooks_end_before_the_agent_shell_limit`). On a host with 16 CPUs and a load of 19, 8 runs of `zizmor` took 0.66 s at most, and 0.53 s on one CPU. The new scan took at most 1.9 s for 20 commits and 3.6 s for 300 commits. The limit also holds at a commit, where the hook had none: a staged file of 10 MB took 3.5 s.
- **The hook is after `branch-current`.** `ci-gate-rows` says that no hook of the stage runs before `branch-current`, and that hook also fetches `origin/main`.

## Rejected alternatives

- **A temporary folder with one file for each commit and `gitleaks dir`.** It writes private text to the disk and needs a recursive delete in a hook.
- **The range from the old tip of the remote branch.** After a rebase it also holds the commits of main, as the comment of `commitizen-branch` says.
- **One scan of one text.** `git log -p` can go to `gitleaks stdin` with the messages and names. It needs one start of gitleaks in place of two, and took 0.5 s for one commit and 3.0 s for 600. The output then names the commit but not the file.
- **The limit from `actionlint`.** It took 1.18 s on one CPU with a limit of 8 s, so it has less time to give than `zizmor`.

## Risks

- pre-commit gives a hook only the first ref of a push that has new commits (`_pre_push_ns` of `pre_commit/commands/hook_impl.py`). A second ref is not scanned, and neither is the message of a tag on a commit that the remote has. `CONTRIBUTING.md` asks for one branch in each push. pre-commit reads the lines that git writes on stdin before it starts a hook, so the hook cannot read the other refs. A check of all local refs would refuse a push for a branch that the person does not push. A hook in the git config (`hook.<name>.command`) gets all refs, but a repository cannot set it for its clones.
- A push of 600 commits took 4.4 to 5.3 s, so it can reach the limit of 5 s. The hook then refuses the push and names the limit. A push in parts does not help, because each push scans from `origin/main`.
- The scan reads no file that git treats as binary, and no name or address of an author. The scans of a commit and of `ci.yml` have the same limits.
- git before 2.35 has no `remerge`. The scan then fails and the hook refuses the push.
