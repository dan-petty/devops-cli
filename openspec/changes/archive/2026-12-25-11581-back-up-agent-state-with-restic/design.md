# Design

## Context

See `proposal.md` for the motivation. `collect_state` reads the `keep` rows and leaves out each link and each file with a possible secret. `plan_import` refuses each member that belongs to no `keep` row.

## Goals / Non-Goals

**Goals:**

- One snapshot a day with no step of a person after the first one.
- The credentials of restic only in its environment.

**Non-Goals:**

- Remove old snapshots. The prune job of the bucket does it, as for the other restic repositories of the homelab. An S3 key that cannot delete a snapshot then protects the backups from a fault of the workstation.
- Install restic. The devtools image names the source of each tool, so restic is a change there.

## Decisions

- **The backup reads the export.** restic starts `devops devcontainer export-state -`, so a snapshot holds no file that an export leaves out. The secret check has no option that turns it off.
- **The first backup is a step of a person.** A container start makes a daily backup only after a `backup-state` or `restore-state` of the workspace. On a new workstation, a daily backup would make the newest snapshot from an empty home folder, and `restic dump latest` would then restore nothing.
- **The record is in the home folder.** A home volume can be lost while the workspace folder stays, and a record in the workspace would then start a daily backup of the empty home folder. The user data folder holds one file for each path of a workspace folder, because workspaces can share one home volume.
- **A daily backup stops at a loss.** The record names the rows of the newest snapshot. The other way round, the home folder stays and the workspace folder is lost, and a daily backup would then hold no workspace file. A copy of the record in the workspace does not show this, because its data folder can be a volume of its own. The rule also finds a lost `CLAUDE_CONFIG_DIR`, and a file that stays out because it now holds a secret.
- **A record tells the next start.** It holds the time of the last backup and the fault of the last run. A detached run has no terminal, and a start that asks the store would wait for the network. The run writes the fault "did not end" before it starts restic, so a container that stops also leaves a warning.
- **A locked keyring moves the backup.** `unlock-keyring` starts the due backup, because a new container starts with a locked keyring.
- **An existing `config.yaml` stays.** Only a person changes that file, and an agent can run an import. The import names the file, and the person moves it away to get the archived one. The other workspace files are replaced, with a copy, as `settings.json` is.
- **An import writes through no link of a workspace.** `.claude/skills/` holds links to other folders, so a write through a link leaves the workspace.
- **`.claude` has a row for each part.** The folder also holds `.credentials.json` and the transcripts when `CLAUDE_CONFIG_DIR` names it.
- **One host name for each snapshot.** A container gets a new host name with each rebuild, and `restic forget` keeps the snapshots of each host apart.
- **`ResticFake` replays a record of restic 0.20.0.** An opt-in `record` test runs the two commands with restic and a local repository, and compares each exit code, error text and argument list with the record.

## Rejected alternatives

- **Ask restic for the newest snapshot at each start.** restic tries a store that does not answer for 15 minutes (`retry.New(be, 15*time.Minute, ...)` in `internal/global/global.go` of v0.20.0), and the start would wait for it.
- **`--password-file` or `--repo` arguments.** A file holds the password on the disk, and the arguments of a process are visible in `/proc/<pid>/cmdline`.
- **Make the repository when it does not exist.** A wrong address would then give an empty repository and no error. `--init` makes the choice explicit.
- **`.claude/**` as one row.** The pattern matches `.claude/.credentials.json`.

## Risks / Trade-offs

- A container that runs for more than one day gets its next backup at the next start.
- The rule for a loss compares rows and no single files. A workspace folder with a new file for each lost one passes, and `post-start` itself makes a new `AGENTS.md`. The older snapshots still hold the lost files.
- The size grows by the size of the archive for each changed day: 350 KB on a real workstation.

## Open Questions

None.
