## ADDED Requirements

### Requirement: A later process reads the digest that an earlier one kept
The brain search SHALL keep the project digest in the user cache folder and SHALL read it there in a later process with the same checkout, commit, changed files and `devops-cli` release. It SHALL build the digest again for a missing or damaged file. A cache folder that cannot be written MUST NOT stop the search.

#### Scenario: A second search in a new process
- **WHEN** A test counts the builds of the digest, searches for a setting, forgets the memory of the process and searches again.
- **THEN** The behavior test asserts one build, one file in the cache folder and the same digest records in both searches.

#### Scenario: A damaged file
- **WHEN** A test replaces the kept file with cut JSON, with JSON of another form or with a digest whose content hash is wrong, and searches twice as a new process.
- **THEN** The behavior test asserts that both searches give the digest records and that the digest is built once more.

#### Scenario: A folder that cannot be written
- **WHEN** A test points the user cache folder at a file and searches.
- **THEN** The behavior test asserts that the search gives the digest records.

### Requirement: A kept digest hides no change of the checkout
The brain search SHALL build the project digest again for another commit, another release and another state of a changed file. It MUST NOT keep a digest when git does not name the changed files, or when the checkout changed during the build.

#### Scenario: A new commit, a new release and a changed file
- **WHEN** A test searches, changes the commit, the release and the changed files one after the other, and searches twice after each change, each time as a new process.
- **THEN** The behavior test asserts one more build after each change.

#### Scenario: A checkout that changes during the build
- **WHEN** A test moves the checkout to another commit while the digest is built, moves it back and searches again as a new process.
- **THEN** The behavior test asserts that the first search gives the digest records and that the second one builds again.

#### Scenario: git does not name the changed files
- **WHEN** A test lets `git status` fail and searches twice.
- **THEN** The behavior test asserts that each search gives the digest records from a build of its own, and that the cache folder holds no digest.
