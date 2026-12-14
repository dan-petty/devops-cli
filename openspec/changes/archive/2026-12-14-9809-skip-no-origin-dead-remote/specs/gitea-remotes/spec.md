## ADDED Requirements

### Requirement: Remotes and sync skip a clone with no origin
`devops repos remotes` and `devops repos sync` SHALL skip pushing to Gitea when a clone has no `origin` remote, SHALL report `no origin` for that clone, and SHALL NOT exit 1 because `origin` is absent.

#### Scenario: Remotes skips seeding a clone with no origin
- **WHEN** `devops repos remotes` runs on a clone that has no `origin` remote
- **THEN** the table shows `no origin` in the `seeded` column, no `git push` runs, and the command exits 0

#### Scenario: Sync skips pushing a clone with no origin
- **WHEN** `devops repos sync` runs on a clone that has no `origin` remote
- **THEN** the command prints `no origin`, starts no `git push`, and exits 0

## MODIFIED Requirements

### Requirement: Sync fetches both remotes
`devops repos sync` SHALL fetch every configured remote through `fetch_all_remotes`, reporting each failed remote by name without stopping the fetch of other remotes, and SHALL exit 1 when any fetch fails.

#### Scenario: Sync fetches origin and gitea
- **WHEN** `sync` runs on a clone with both remotes
- **THEN** the command fetches `origin` and `gitea`

#### Scenario: A dead secondary remote does not stop origin fetch or Gitea push
- **WHEN** `sync` runs on a clone with `advisory`, `origin`, and `gitea`, and fetching `advisory` fails while `origin` and `gitea` succeed
- **THEN** sync reports `advisory`, still fetches `origin` and `gitea`, pushes updated `origin` branches to `gitea`, and exits 1

### Requirement: Sync skips a push after a failed fetch
`devops repos sync` SHALL skip that clone's Gitea push when fetching `origin` fails (because `origin/main` is stale), while still fetching other remotes and exiting 1.

#### Scenario: A fetch fails
- **WHEN** fetching `origin` fails during `sync`
- **THEN** sync reports the failure on `origin`, still fetches remaining remotes, makes no Gitea push for that clone, and exits 1
