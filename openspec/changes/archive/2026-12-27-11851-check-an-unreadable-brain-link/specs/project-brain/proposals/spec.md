## MODIFIED Requirements

### Requirement: A url link of a job entry is stored unchecked, and other url links get a HEAD to an allowed host
A `url:` link of a job entry SHALL get `checked: false` and no request. A `url:` link of another origin to a host of `roadmap.brain.url_hosts` SHALL get one `HEAD` through `devops_cli.http.entry` at the level `public` with no redirect to another host, and a link to another host SHALL get no request. A link that cannot be read and a request that fails SHALL give `checked: false`, and the check SHALL go on with the next link. A read SHALL stop after 10 seconds.

#### Scenario: Link checks
- **WHEN** a test checks a job link and a workstation link on a fake HTTP edge, and a link whose host answers with a redirect to another host
- **THEN** the job link has `checked: false` and no request, the workstation link gets one `HEAD` to the allowed host and `checked: true`, and the redirect is refused with `checked: false`

#### Scenario: Links that cannot be checked
- **WHEN** a test checks a link with a host in brackets that is no address, a link with a port that is no number, a redirect to an address that cannot be read, a host that refuses the connection, a host that is silent, a private address, a link with a control character and then a good link
- **THEN** only the last link has `checked: true`, and the log has the type of each failure and no address

#### Scenario: One accept run decides the proposals after a bad link
- **WHEN** the pending hash holds three proposals and the source of one is `url:https://[your-host`
- **THEN** one run of the accept step decides all three, and the entry of that proposal holds its link with `checked: false`

## ADDED Requirements

### Requirement: A proposal with a source that cannot be read is refused
`propose` SHALL refuse a proposal with the rule `source` when the URL parser refuses one of its `url:`, `http` or `https` sources, and SHALL write nothing. The rule SHALL NOT be `schema`, because a client keeps a record that got `refused:schema` and sends it again.

#### Scenario: Sources with a wrong host or port
- **WHEN** a test sends a proposal with the sources `gh:acme/widgets#7` and `url:https://[your-host`, one with `https://[your-host` and one with `https://docs.example.com:port/x`
- **THEN** each answer is the refusal `source`, and no pending hash holds a record
