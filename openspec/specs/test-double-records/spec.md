# test-double-records Specification

## Purpose

The record that a fake keeps of the requests it answers, and what a test may read from it: a test reads the requests of the endpoints that it routes, so a request that another test's thread sends on the same xdist worker cannot reach its assertion.

## Requirements

### Requirement: A test reads the requests of the endpoints it routes
A test that reads the record of requests of a fake SHALL read the requests for the endpoints that the test routes, and SHALL NOT treat every request in the record as its own. The record SHALL hold each request that the installed transport receives, so a request of another thread reaches it while the test runs.

#### Scenario: A body that is not UTF-8 from another thread
- **WHEN** A thread of another test sends a body that is not UTF-8 through the HTTP entry point while a test runs with the fake's transport installed
- **THEN** the fake records the request, and the test reads only the requests of its own endpoints, so the body that is not UTF-8 reaches no `json.loads` of the test

#### Scenario: A record that holds only the requests of the test
- **WHEN** The record of the fake holds only the requests of the test's own call
- **THEN** the test reads the same requests, in the order in which it made them

### Requirement: The register tests of the ssh keys read only their key requests
The five readings of the record in `tests/crypto/test_ssh.py` SHALL read the requests for `/user/keys` and `/user/ssh_signing_keys` only, through one helper and one module-level tuple of those endpoints that `_accept_keys` also uses. The register test of the titles SHALL compare the exit code and the titles of its own call as one whole value.

#### Scenario: A body that is not UTF-8 in the record of a register test
- **WHEN** A test posts `b"\x0a\x8f\x01"` to a collector path through the HTTP entry point and then runs `ssh register` in the key directory of three projects
- **THEN** the test asserts `(0, ["devops_cli-id_ed25519-20260831", "devops_cli-id_ed25519-20260831"])` and passes

#### Scenario: A tree that reads the whole record
- **WHEN** A test reads every request of the record and decodes its body
- **THEN** the body that is not UTF-8 raises `UnicodeDecodeError`, so the regression test fails on such a tree and passes on the tree of this change
