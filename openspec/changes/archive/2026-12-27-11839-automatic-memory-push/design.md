# Design

## Context

A harness starts `devops mcp serve` for each session, with the checkout as the working folder. The standard output of the server is the protocol. #9696 keeps no state: each push compares the notes with the ids that the brain gives.

## Decisions

### D1. The start is a detached process of the same command

The server starts `devops brain memory push --max-seconds 50` with `spawn_detached`. The process has a session of its own and `/dev/null` for its three streams. So it cannot write into the protocol, holds no pipe of the server, and runs on after the server ends. The server does not wait for the push: a daemon thread takes its exit status, because a child that nobody waits for stays a zombie as long as the server runs. A fault of the start, also of the settings, gives one line on standard error. The harness waits for the server, so a git call of the start ends after 3 seconds, and then no push starts.

### D2. One start in 15 minutes, for each repository

The record of the last push holds the time of its start. A server reads it under a `filelock` lock that it does not wait for, and it writes the new time before it starts the process. Two servers that start together so start one push. If the time cannot be written, no push starts, because each later server would start one too. A push of a person also sets the time, and it is never refused. A record is for one repository, because two checkouts have different notes.

### D3. Only the config of the user turns the push on

A repository can commit a config file, and the settings read it. With a setting and a URL from there, the first session in a cloned repository would send the notes and the token to another host. So the start needs the setting from the config that `reading_untrusted_trees` leaves: the global file, the file of `DEVOPS_CLI_CONFIG`, and the variables. The URL and the private rule file that the push would use must be the ones of that config too. When they are not, one line on standard error names the settings.

With no `private_rules_path`, the gate reads `.data/gitleaks/domain.toml` of the checkout before the one of the user (#11732). A clone can commit that file with weak rules. So a server starts no push when git tracks the file that the gate finds, or a link on the way to it. A file that the user names by an absolute path needs no such check: the setting counts only in the config of the user, and the user can keep the file in git. The gate reads a relative path from the working folder, so there the clone chooses the text, and the check stays. A person who runs the push by hand has the output of `--dry-run` to read.

### D4. The limit is read between two records

The push reads the monotonic clock before each record. A call that started comes to its end (at most 10 seconds), so the brain and the push agree on each record. The list of the ids is one call: it comes whole, or the push fails and ends no entry. The end of a deleted note goes first, as before. The time of the local gate counts too. What is left counts as `waiting`, and the next push sends it, because the brain then knows the first part.

### D5. The record is for people, and no decision of a push reads it

The record is `memory-push-<hash of the repository>.json` in the state folder of the brain client (`~/.local/state/devops-cli/brain`), next to the quarantine, with mode 0600. It holds the time, the outcome, the cause and the counts, the checkout of D8, and no name, title or text of a note. An error in the words of the server can repeat an argument of the call, so the record keeps the class of such an error only. Two readers exist: the start (its time and its checkout) and `devops brain status`. What a push sends still comes only from the notes, the quarantine and the ids of the brain. With a lost or damaged record a server pushes nothing, and it asks for one push by hand (D8).

### D6. A push says "not finished" before it works

The server and the push write the outcome `not finished` first and the real one at the end. A process that is killed, or that ends with an error that nobody expected, leaves `not finished`. So the status never shows an older success in the place of a push that did not end.

### D7. The number of the unrecorded decisions can be unknown

A row of the own ids gets `kind` and `recorded` (`yes` or `no`). The value says whether the entry has a `recorded_in`, and not which one, because a public session gets the rows of private entries too. The status counts the active decision entries with `no`. When one row has neither value (an older endpoint), or the endpoint gives no list, the status says `unknown`. It never says 0 for a number that it does not know.

### D8. One checkout of a repository pushes by itself

Two clones of a repository on one workstation have two folders of notes and the same client, and the rows of the brain name no checkout. #9696 tells a person to push from one clone only. A server has no person who chooses. A push from a scratch clone ends each entry whose note that clone does not have, when they are at most 10 % of the entries (one entry can always end). Above 10 % the push sends nothing and fails. So a clone with most of the notes, or a repository with few entries, loses entries.

So the record also holds a checkout, and a server starts a push only from that one. Only a push by hand sets it, and only when the push does not fail: a push of a scratch clone that must end too many entries leaves the pushes of the main clone as they are. With no record, the first server could be the one in the scratch clone. So it starts nothing and asks for one push by hand. A clone that was moved or deleted starts no push until then, because another folder also has another set of notes. The line on standard error and `devops brain status` name the checkout.

## Rejected alternatives

- **A push in the process of the server.** It would share the standard output, the settings cache and the event loop with the protocol, and it would end with the server.
- **The limit as a timeout of the process.** A kill can come between the write of a record and its count, and it leaves no outcome.
- **The time of the lock file as the record.** `filelock` does not promise the modification time, and it holds no outcome.
- **One record for the workstation.** The start in one checkout would hold up the push of each other one.
- **The recorded path in the row.** The path is a link of a private entry, and `SECURITY.md` promises a row with no link.
