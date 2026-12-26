# Spec Delta

## MODIFIED Requirements

### Requirement: A brain entry of another repository stays out of scope
A read of the brain SHALL give only the entries whose scope is the repository of the read, the owner scope or the private scope that the call names, and only those that `allowed_visibility` allows for the caller. Each hit SHALL name its scope.

#### Scenario: Search from another repository
- **WHEN** A test stores an entry under the key of a private repository and runs the brain search command with the scope of a public repository.
- **THEN** The result holds no entry of the private repository.

#### Scenario: Two scopes in one search
- **WHEN** a session of a private repository searches a text that matches one entry of its repository and one entry of the owner scope
- **THEN** the result holds both hits, and the field `scope` of each hit names its scope

### Requirement: A caller of a public repository reads public entries unless it names a private scope
A workstation session of a public repository SHALL get no private entry unless the call names a private scope. `devops brain search` and `show` SHALL take the scope with `--private-scope`: a repository or `owner`. The call SHALL then give the private entries of that one scope too, each marked private. Any other value SHALL stop the command before a request.

#### Scenario: Default call of a public session
- **WHEN** a test searches from a public session repository over a store with one private entry that matches
- **THEN** the result holds no private entry, and the same search with the private scope named holds it, marked private

#### Scenario: A value that names no scope
- **WHEN** a test runs `search` and `show` with `--private-scope acme/../secret`
- **THEN** each command exits 2, and the endpoint gets no request

### Requirement: A session of a public repository gets no private entry from the endpoint
The session repository SHALL be the origin of the working folder. A repository SHALL count as private only when GitHub, or else the RAG index, reports it as private. The client SHALL apply `allowed_visibility` to each private hit, and an entry with no visibility SHALL count as private. `show` SHALL give the text of an unknown id for a dropped entry. A session that is not private SHALL send no call for another repository that is not known as public, unless the call names it as the private scope.

#### Scenario: Private, public and unknown sessions
- **WHEN** the fake endpoint gives one private and one public entry to a session of a private repository, of a public repository, and of a repository with no known visibility
- **THEN** the first session gets both entries, and the other two get the public entry only, for `search`, `show` and `list`

#### Scenario: A public session names a private repository
- **WHEN** a session of a public repository runs `search`, `show`, `list` or `digest` with `--repo` of a private repository
- **THEN** the command exits 1 and the endpoint gets no request

#### Scenario: A private session names another private repository
- **WHEN** a session of a private repository searches with `--repo` of another private repository
- **THEN** the result holds no private entry of the other repository, and the same search with that repository as the private scope holds it

## ADDED Requirements

### Requirement: A brain digest names the visibility that decided its lines
The answer of `brain digest` SHALL name the visibility that the server used for the repository. When the server used `private` and the session may not read a private entry of the repository, the client SHALL give no line and SHALL NOT keep the digest for an outage.

#### Scenario: The server has an old visibility
- **WHEN** GitHub reports the session repository as public and the endpoint still takes it as private
- **THEN** `devops brain digest` gives no line, and the next digest in an outage gives none

### Requirement: Plain brain output marks a private entry
The plain output of `devops brain search`, `show` and `list` SHALL mark each private record, also one of the brain index.

#### Scenario: Entry and index hit
- **WHEN** a session of a private repository searches a text that matches a private entry, a public entry and an entry of the index
- **THEN** the lines of the private entry and of the index entry end with `(private)`, and the line of the public entry does not
