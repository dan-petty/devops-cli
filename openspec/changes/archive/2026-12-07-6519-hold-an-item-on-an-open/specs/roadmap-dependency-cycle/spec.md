# Spec Delta: roadmap-dependency-cycle

## ADDED Requirements

### Requirement: The store keeps a blocker of another service repository
`GitHubRoadmapStore.blocked_by` SHALL return each blocker of a `service.repos` repository as `owner/name#<n>`, in the spelling of that repository that `service.repos` gives. It SHALL keep a blocker of this repository as its number, and SHALL keep the drop of a blocker of a repository outside `service.repos`.

#### Scenario: A blocker of another service repository
- **WHEN** a unit test gives `blocked_by` a listing whose blocker holds the `repository_url` of `dan-petty/infra`, and `dan-petty/infra` is in `service.repos`
- **THEN** the result holds `dan-petty/infra#<n>` and no bare number for that blocker

#### Scenario: A blocker of a repository outside service.repos
- **WHEN** the listing holds a blocker of `example/other`, and `service.repos` does not name `example/other`
- **THEN** the result leaves that blocker out

### Requirement: An open blocker of another service repository holds the item back
`open_blockers` and `open_dependency` SHALL read the state of a blocker of another `service.repos` repository from the store of that repository, SHALL count the blocker while its issue is open, and SHALL count it not while it is closed. The stage job and the implement job SHALL leave out an item whose blocker of another repository is open, with the reason that names the reference, and SHALL take the item in the round after it closes.

#### Scenario: An open and then a closed blocker
- **WHEN** a unit test calls `open_dependency` with a fake store where `dan-petty/infra#7` is open, and then calls it after that issue closes
- **THEN** the first call gives a reason that names `dan-petty/infra#7`, and the second call gives no reason

#### Scenario: The stage job and the implement job hold the item
- **WHEN** a unit test runs the stage job and the implement job with a fake store where `dan-petty/infra#7` is open, and then runs them after that issue closes
- **THEN** each job leaves the item out with a reason that names `dan-petty/infra#7` while it is open, and takes the item after it closes

#### Scenario: A reference to a repository outside service.repos
- **WHEN** the Dependencies section names `acme/other#9`, and `service.repos` does not name `acme/other`
- **THEN** the rule gives no blocker, and the fake store records no call for `acme/other`

### Requirement: A selection reads each cross-repository blocker one time
A selection of refine, stage or implement SHALL read the state of each blocker of another `service.repos` repository at most one time, through one cache for the selection, also when the Dependencies section and the job record name it more than once.

#### Scenario: A blocker that the body names twice
- **WHEN** a unit test runs a round over an item whose Dependencies section names `dan-petty/infra#7` on two lines, against a fake store that counts its reads
- **THEN** the fake store records one read of `dan-petty/infra#7`

### Requirement: A cross-repository blocker gives no edge to the dependency graph
`DependencyGraph` SHALL keep the blockers of this repository as its edges and SHALL give no edge for a blocker of another repository, so a cycle stays a cycle of this repository and a round that builds the graph sends no request.

#### Scenario: A graph over an item with a cross-repository blocker
- **WHEN** a unit test builds `DependencyGraph.of` from an item whose Dependencies section names the open `dan-petty/infra#7`, and `dan-petty/infra` is in `service.repos`
- **THEN** the graph holds no edge of that item, the item gets no path, and the fake store records no call for `dan-petty/infra`
