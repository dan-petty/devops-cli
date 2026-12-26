# roadmap-task-row Specification

## Purpose

The row `task` of the Service picks one due `type/task` item for the task job, and the job works it.

## Requirements

### Requirement: The due check takes one free ready task item
The due check SHALL take the open item with the lowest number that has the label `type/task`, has an author that the jobs trust, holds no `owner/*` claim, is no tracker and is not stopped, and SHALL take no build item. The item SHALL have the status `status/ready`, or the status `status/new` with a text that no run ended on. An item that the task job filed SHALL be due with the status `status/ready` only. The step SHALL read the same check again before it runs the agent.

#### Scenario: A task item and a build item are ready
- **WHEN** an item with `type/feat` and an item with `type/task` are both ready
- **THEN** the check takes the item with `type/task`

#### Scenario: A held item
- **WHEN** the only ready `type/task` item has the label `owner/human`
- **THEN** the check takes no item

#### Scenario: A New task item
- **WHEN** a `type/task` item of a trusted author has a Priority and the status `status/new`, and no run ended on it
- **THEN** the check takes the item

#### Scenario: An outside author
- **WHEN** an account with no write access opened the `type/task` item
- **THEN** the check takes no item

#### Scenario: A text that a run ended on
- **WHEN** a run left the item open and its text did not change
- **THEN** the check takes the item only after a person sets `status/ready`

### Requirement: The mode off makes no Job
The row SHALL create no Workflow when `roadmap.task.mode` is `off`, which is the default.

#### Scenario: The default mode
- **WHEN** the row runs with the default settings
- **THEN** no Workflow is created

### Requirement: The step ends planned unless the mode is on
The command `devops roadmap step task` SHALL end with the result `planned`, and SHALL make no model call and no write, when `roadmap.task.mode` is `off` or `plan`.

#### Scenario: A run of the step
- **WHEN** a person runs `devops roadmap step task --repo example-org/example-repo` in the mode `plan`
- **THEN** the output holds `"result": "planned"` and the store holds no job write

### Requirement: The agent has read tools only
In the mode `on`, the command SHALL run one agent whose tools are the read tools of the investigation, and SHALL give it no write tool and no shell. The agent SHALL return a result with a finding, a verdict, sources and actions, and each action SHALL be a `comment`, a `file_issue` or an `update_issue` with the fields that it needs.

#### Scenario: The tool set
- **WHEN** the agent is built
- **THEN** no tool name is a write tool

#### Scenario: An invalid action
- **WHEN** the model returns an `update_issue` action with no issue number
- **THEN** the reply is refused and the model gets one retry

### Requirement: A stop proposes no action
A stop by `roadmap.task.token_budget`, by `roadmap.task.time_limit_minutes` or by a reply that never validates SHALL end the run with the result `stopped` and no reply. The budget SHALL count the output tokens and the input tokens that no cache served. After 80% of the budget or of the time, the run SHALL offer no tool, so the model answers from what it read.

#### Scenario: The token budget is spent
- **WHEN** the run uses more new tokens than the budget
- **THEN** the result is `stopped` and no action is proposed

#### Scenario: The run is near a limit
- **WHEN** the run used 90% of its token budget or of its time
- **THEN** the next request offers no tool and the reply of the model stands

### Requirement: Code publishes the reply
In the mode `on`, code SHALL make every write of a reply, with the token of the permission set `CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS`, after it masks the finding, the sources and each action text. It SHALL write one evidence comment with the job marker, then each action up to `roadmap.task.max_actions`. It SHALL then close the item or return it to New.

#### Scenario: An answered reply
- **WHEN** the reply has the verdict `answered`
- **THEN** the item holds one evidence comment and is closed as completed

#### Scenario: A partly answered reply
- **WHEN** the reply has the verdict `partly`
- **THEN** the item holds one evidence comment, is open and has the Status New

#### Scenario: A fault between two writes
- **WHEN** a transient fault ends one write after the comment was written
- **THEN** the step tries that write again with the same reply, adds no second comment and files no second issue

#### Scenario: A large report
- **WHEN** the text is over the comment limit
- **THEN** the full text goes to `publish_artifact` and the comment holds the key, or the comment says that the text is cut while artifacts are off

### Requirement: An update_issue action keeps the old body
When the publish step applies an `update_issue` action to an open issue, it SHALL keep the existing body text and SHALL write the action text in a marked section after it, between one start marker and one end marker. The section SHALL hold one entry for each task item, and a write SHALL keep the other entries and the text above them, also after an edit that writes CRLF line ends. The step SHALL NOT write to a closed issue.

#### Scenario: An issue has a body and the action has new text
- **WHEN** the publish step applies an `update_issue` action with the body `new text` to an issue whose body is `old body`
- **THEN** the issue body holds `old body` before the start marker and the text `new text` between the start marker and the end marker

#### Scenario: Two task items update one issue
- **WHEN** the runs of two task items each apply an `update_issue` action to the same issue
- **THEN** the section holds the text of both

### Requirement: A rerun adds no second section
When the publish step applies the same `update_issue` action again, it SHALL replace the text between the start marker and the end marker in place and SHALL NOT add a second section.

#### Scenario: The same action runs two times
- **WHEN** the publish step applies the same `update_issue` action two times to the same issue
- **THEN** the issue body holds one start marker and one end marker, and the body after the second run equals the body after the first run

### Requirement: Changed text replaces only the marked section
When an `update_issue` action writes new text to an issue that already holds a marked section, the publish step SHALL replace only the entry of its own task item in that section.

#### Scenario: A rerun has different action text
- **WHEN** the publish step applies an `update_issue` action with new text to an issue that already holds a marked section
- **THEN** the old body and the text outside the markers stay the same, and the entry of the task item holds only the new text

### Requirement: A run that leaves the item open goes on record
When a run returns the item to New, code SHALL record the hash of the text that the run read. A stop SHALL write one comment with its reason and return the item, and SHALL write no finding and no action. A publish that GitHub refuses, and a model request that the provider refuses with HTTP 400, 413 or 422, SHALL do the same as a stop. A refused key or a spent budget of the gateway SHALL leave the item due, whatever its HTTP status.

#### Scenario: A stop
- **WHEN** the run ends with the result `stopped`
- **THEN** the item holds one comment with the reason, has the Status New and is not due on the same text

#### Scenario: A refused write
- **WHEN** GitHub refuses the issue of an action with a fault that is not transient
- **THEN** the item holds one comment with the reason, has the Status New and is not due on the same text

### Requirement: A later run writes its own comment and issues
Each run SHALL have an id of its own in its comments and issues. A later run SHALL write its own comment and issues after a return, after a run that failed between two writes, after a person replaced the text, and after a person reopened the item.

#### Scenario: A second run after a return
- **WHEN** a run ends on an item that an earlier run returned
- **THEN** it writes its own evidence comment and its own issues

#### Scenario: A run after a partial write
- **WHEN** an earlier run failed after its evidence comment, and the next run has the verdict `answered`
- **THEN** the item holds the evidence comment of the next run and is closed

#### Scenario: A reopened item
- **WHEN** a person reopens an item that a run closed
- **THEN** the item is due, and the next run writes its own evidence comment and its own issues

### Requirement: A run keeps the change of a person
When a person took the item or changed its Status during the run, code SHALL write the comment and the actions, and SHALL NOT close or return the item (ADR 0042). When a person changed its text during the run, code SHALL return the item, and the item SHALL be due again.

#### Scenario: A person takes the item during the run
- **WHEN** a person sets the label `owner/human` while the agent runs
- **THEN** the item holds the evidence comment, stays open and keeps the Status that it has

### Requirement: The step works in a clone of the repository
In the mode `on`, the command `devops roadmap step task` SHALL give the agent a clone of the repository of the item, and SHALL NOT read the current folder. A rate limit, a failed call of the model, a fault of the network or of a server, or a coordination store that does not answer SHALL end the command with exit code 75, and another fault with exit code 1.

#### Scenario: A pod with no checkout
- **WHEN** the command runs in a folder that is no git repository
- **THEN** the agent reads the files of the clone

#### Scenario: The gateway does not answer
- **WHEN** the model gateway does not answer
- **THEN** the command ends with exit code 75

### Requirement: A reply holds a finding and its sources
The step SHALL refuse a reply whose finding has less than 30 characters, and a reply with the verdict `answered` or `partly` and no source. It SHALL refuse a `file_issue` action whose title has no Conventional Commit type, a summary of more than 60 characters or more than 256 characters. The model SHALL then answer again.

#### Scenario: A title with no type
- **WHEN** the model proposes a `file_issue` action with the title `Correct the manual`
- **THEN** the reply is refused, and the model gets one more turn

#### Scenario: A placeholder
- **WHEN** the model returns the finding `placeholder`
- **THEN** the reply is refused, no write follows it, and the model gets one more turn

### Requirement: A failed Workflow holds only its own item
The row SHALL create the Workflow of the first due item that no Workflow failed for in the last 24 hours. It SHALL delete an ended Workflow of the same name first, and SHALL create none while a task Workflow of the repository runs.

#### Scenario: The lowest item failed an hour ago
- **WHEN** two items are due and the Workflow of the lower number failed one hour ago
- **THEN** the row creates the Workflow of the other item

#### Scenario: The wait is over
- **WHEN** the Workflow of the item failed 25 hours ago
- **THEN** the row deletes it and creates it again

### Requirement: A task waits for the issue that it depends on
The due check SHALL leave out an item that depends on an open issue, also when intake did not place that issue yet. A quoted title SHALL name no issue of an outside account, placed by intake or not, because any account can copy a title (`roadmap-author-trust`).

#### Scenario: A task that waits for another issue
- **WHEN** the Dependencies section of a New `type/task` item names an open issue
- **THEN** the check takes the item only after that issue closed

#### Scenario: An outside account copies the title of the blocker
- **WHEN** a task names an issue by its quoted title, and an outside account opens an issue with that title
- **THEN** the check takes the task only when the first issue is closed, also when intake placed the copy

### Requirement: An answer closes only a finished item
Code SHALL close the item when the verdict is `answered`, each action was made and the item has no open sub-issue, and SHALL else return it to New. The evidence comment SHALL hold the text of each action that code does not make, with the reason.

#### Scenario: An answered reply with an action over the cap
- **WHEN** the reply has the verdict `answered` and one action more than `roadmap.task.max_actions`
- **THEN** the evidence comment holds the text of that action, and the item is open and has the Status New

### Requirement: The row runs before the rows that read much
In a sweep, the row `task` SHALL run directly after the row `recover`, so a sweep that ends at its deadline still submits the Workflow of a due task.

#### Scenario: A sweep that ends early
- **WHEN** the deadline ends a sweep in the row `watch`
- **THEN** the row `task` ran before it

### Requirement: The model reads text of trusted accounts only
The GitHub read tools SHALL give the title, the body and the comments of accounts that the jobs trust, and SHALL say what they leave out. For a pull request of another account they SHALL give the count of files and checks, and no name. A text of the model SHALL hold no HTML comment when code writes it.

#### Scenario: A comment of an outside account
- **WHEN** the agent reads an issue with a comment of an account with no write access
- **THEN** the answer holds no text of that comment and says that one comment is left out

### Requirement: The run knows the issues of earlier runs
The input of the model SHALL hold the number and the title of each open issue that an earlier run of the item filed, placed by intake or not, and the cap of actions.

#### Scenario: A second run
- **WHEN** a run starts on an item whose earlier run filed an issue that is open
- **THEN** the input names that issue

### Requirement: The step counts its GitHub requests in the shared windows
The command `devops roadmap step task` SHALL install the shared request windows of its installation with `install_shared_windows` before it sends its first GitHub request, SHALL admit each GitHub request of the step through the installed gate, and SHALL keep no quota ledger file in the pod. A run on a workstation with no `roadmap.state.url` SHALL install no gate.

#### Scenario: A read of the step takes a place in the window
- **WHEN** the step runs with a fake GitHub API and a `valkey-roadmap` fake that holds the sentinel, and the run sends one GitHub read of the resource `core`
- **THEN** the observer `RequestWindows` of the same store shows one spent read, equal to the number of requests that the fake GitHub API received

#### Scenario: The gate is installed before the first request
- **WHEN** a test reads the process GitHub request gate at the moment the step sends its first GitHub request
- **THEN** a gate is installed, and the step keeps no quota ledger file

### Requirement: The step fails closed when the store holds no sentinel
When the process acts as the GitHub App and `valkey-roadmap` holds no `roadmap:v1:sentinel`, the command `devops roadmap step task` SHALL end with exit status 75 and SHALL send no GitHub request.

#### Scenario: A store with no sentinel
- **WHEN** the step runs in a process that acts as the GitHub App and `valkey-roadmap` holds no sentinel
- **THEN** the command ends with exit status 75 and the fake GitHub API received no request

### Requirement: A roadmap step module that sends GitHub requests installs the shared windows or names its reason
Each module of `src/devops_cli/commands/roadmap_step_*.py` and `src/devops_cli/roadmap/steps/*.py` that creates a GitHub session SHALL call `install_shared_windows` or SHALL be an entry of the allowlist of the guard test, with a reason.

#### Scenario: A step module that creates a session and installs no window
- **WHEN** the guard reads a step module that calls `get_github_session` with no call to `install_shared_windows` and with no allowlist entry
- **THEN** the guard test fails and names the module path

#### Scenario: An allowlist entry that is no longer needed
- **WHEN** an allowlist entry names a module that calls `install_shared_windows`, or a module that creates no GitHub session, or a module that is no longer a roadmap step module
- **THEN** the guard test fails and names the entry

#### Scenario: An allowlist entry with no reason
- **WHEN** an allowlist entry has an empty reason
- **THEN** the guard test fails and names the entry

### Requirement: A wait for a full window takes no time from the agent
The time limit of the agent SHALL NOT count the time in which a GitHub request of the step waits for a full shared request window. When a request meets a full window later than `CONST_ROADMAP_TASK_WINDOW_WAIT_END_SECONDS` after the start, the command `devops roadmap step task` SHALL end with exit status 75 and SHALL NOT stop the item. That time SHALL be before the deadline of the Workflow.

#### Scenario: A wait that is longer than the time limit
- **WHEN** the first read of the agent waits 75 seconds for a full window, the time limit is 1 minute, and the work needs less than 1 minute
- **THEN** the run gives an answer

#### Scenario: A window that stays full
- **WHEN** the hourly window stays full for the whole time of the step
- **THEN** the command ends with exit status 75, the store holds no job write, and the item is due

#### Scenario: A limit that work uses
- **WHEN** a request waits 75 seconds, and the agent then works longer than its time limit
- **THEN** the result is `stopped` and the item is not due on the same text
