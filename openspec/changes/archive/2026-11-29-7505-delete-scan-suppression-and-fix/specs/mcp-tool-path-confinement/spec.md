## MODIFIED Requirements

### Requirement: The audit finds a path option by its type
The path-parameter audit SHALL find a published parameter that holds a path by its type and by its name. A command option that Typer reads from a `Path` annotation, or from a file annotation such as `FileText`, SHALL need an entry in `PATH_CONFINEMENTS` or `NOT_A_FILE_PATH` under any name. A parameter of a hand-written tool that carries a `Path` annotation SHALL need one too.

#### Scenario: A path option under a name with no keyword
- **WHEN** The audit reads a tool whose command has a `Path` option named `thing`, and neither table names it.
- **THEN** The audit reports `probe.thing` as a parameter with no decision.

#### Scenario: A file option under a name with no keyword
- **WHEN** The audit reads a tool whose command has a `FileText` option named `thing`, and neither table names it.
- **THEN** The audit reports `probe.thing` as a parameter with no decision.

#### Scenario: A path annotation of a tool that no command backs
- **WHEN** The audit reads a hand-written tool with a `Path` parameter named `thing`, and neither table names it.
- **THEN** The audit reports `probe.thing` as a parameter with no decision.

#### Scenario: A text option with no keyword
- **WHEN** The audit reads a tool whose command has a `str` option named `thing`.
- **THEN** The audit reports nothing, because a type check cannot find a string that holds a path.

#### Scenario: The published catalogue
- **WHEN** The audit reads every tool that the server publishes.
- **THEN** Every published path parameter has an entry in `PATH_CONFINEMENTS` or `NOT_A_FILE_PATH`, among them `ai_harness_offload.repo`, `ai_read.repo`, `docker_sandbox.workspace`, `sandbox_deploy.workspace`, `k8s_diff_helm.values`, and `roadmap_refine.source`.

### Requirement: A kept path option refuses a value outside the work tree
The tools `ai_harness_offload`, `ai_read`, `docker_sandbox`, `sandbox_deploy`, `k8s_diff_helm`, `roadmap_refine` and `scan_sast` SHALL confine the options `repo`, `repo`, `workspace`, `workspace`, `values`, `source` and `config` respectively under the work tree of the server process. Each tool SHALL refuse a value that escapes the tree with a validation error that names the option, before any command starts.

#### Scenario: A traversal value
- **WHEN** A caller gives `../../etc/passwd` to one of these options.
- **THEN** The tool raises a validation error that names the option, and no command starts.

### Requirement: The runtime path check keeps its keywords
`validate_path_parameter` SHALL refuse a `..` value for each parameter whose name holds a word of `_PATH_PARAM_KEYWORDS`. It SHALL read none of the names `repo`, `workspace`, `values`, `source` and `config` as a path name.

#### Scenario: A keyword name
- **WHEN** `validate_path_parameter` gets the value `../x` for a parameter named `my_` and one of the keywords.
- **THEN** It raises a security error.

#### Scenario: A name with no keyword
- **WHEN** `validate_path_parameter` gets the value `../x` for `repo`, `workspace`, `values`, `source` or `config`.
- **THEN** It raises nothing.
