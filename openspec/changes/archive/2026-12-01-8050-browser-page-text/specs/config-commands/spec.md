## REMOVED Requirements

### Requirement: devops config set --generate stores a declared credential
**Reason**: Its scenario named the credential of Crawl4AI, which is gone.
**Migration**: The requirement "The generate flag stores a declared credential" holds the same rule.

## ADDED Requirements

### Requirement: The generate flag stores a declared credential
The generate option of the set command SHALL store a new value from the generator that the row of the cluster Secret table declares for the named credential, in the OS keyring, and SHALL print no part of the value.

#### Scenario: Generate a password
- **WHEN** the person runs devops config set for valkey.password with --generate, the keyring is unlocked and no value is stored
- **THEN** the keyring holds a new hex value of 64 characters, and the output names valkey.password and holds no part of the value

#### Scenario: The value reaches no argument, log or file
- **WHEN** the generate runs
- **THEN** no argument, log record or file of the run holds the value, and only the keyring entry does

## MODIFIED Requirements

### Requirement: A credential with no declared generator is refused
The command MUST exit non-zero for a credential whose row declares no generator, MUST write nothing to the keyring, and MUST name the options that declare one.

#### Scenario: A typed credential has no generator
- **WHEN** the person runs devops config set for gemini.api_key with --generate
- **THEN** the command exits non-zero, writes nothing to the keyring, and names mcp.token, qdrant.api_key and qdrant.read_only_api_key among the options that declare a generator

### Requirement: A stored credential is kept unless the rotate flag is given
The command MUST NOT replace a value that the keyring already holds unless `--rotate` is given, and MUST name `--rotate` in the refusal.

#### Scenario: A token is already stored
- **WHEN** the person runs devops config set for valkey.password with --generate while the keyring holds a token
- **THEN** the command exits non-zero, names --rotate, and the keyring keeps the stored token

### Requirement: The rotate flag replaces the stored credential
`--rotate` SHALL replace the stored value with a new value from the declared generator, and the command SHALL print no part of either value.

#### Scenario: Rotate the token
- **WHEN** the person runs devops config set for valkey.password with --generate and --rotate while the keyring holds a token
- **THEN** the keyring holds a different value of the declared encoding and length, and the output holds no part of either value

### Requirement: The dry run of a generate writes nothing
`--generate --dry-run` MUST make no keyring read, no keyring write and no request.

#### Scenario: Dry run of a generate
- **WHEN** the person runs devops config set for valkey.password with --generate and --dry-run
- **THEN** the command prints the generator encoding, its byte count and a masked placeholder, exits 0, and the keyring keeps its previous content

### Requirement: The generate flag refuses a value and a file
`--generate` with a VALUE or with `--from-file` MUST be a usage error that writes nothing.

#### Scenario: A typed value and the generate flag together
- **WHEN** the person runs devops config set for valkey.password with --generate and a VALUE
- **THEN** the command exits non-zero with a usage error, names the two conflicting flags, and writes nothing

#### Scenario: A file and the generate flag together
- **WHEN** the person runs devops config set for valkey.password with --generate and --from-file
- **THEN** the command exits non-zero with a usage error, names the two conflicting flags, and writes nothing

### Requirement: The rotate flag needs the generate flag
`--rotate` without `--generate` MUST be a usage error that writes nothing.

#### Scenario: Rotate without generate
- **WHEN** the person runs devops config set for valkey.password with --rotate only
- **THEN** the command exits non-zero with a usage error, names --generate, and writes nothing
