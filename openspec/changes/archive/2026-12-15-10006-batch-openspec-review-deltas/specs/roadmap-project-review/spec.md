## MODIFIED Requirements

### Requirement: The OpenSpec reader counts the deltas of the window
The `openspec` reader SHALL copy the archived changes of the window into a temporary root, read their deltas in one `node` process via the pinned `@fission-ai/openspec` converter (falling back to `openspec show --json --deltas-only` when unavailable), and count requirements with `git grep -c`. Refused changes SHALL be listed with their reason while other changes continue. It SHALL change no file of the checkout.

#### Scenario: One archived change
- **WHEN** a fixture repository archives one change with one ADDED and one MODIFIED requirement in the window, and its specs hold 1 requirement at the base and 2 at the head
- **THEN** the reader gives 1 ADDED and 1 MODIFIED delta, and the totals 1 at the base and 2 at the head

#### Scenario: Multiple archived changes read in one Node process
- **WHEN** the pinned `openspec` on PATH resolves to a package holding `dist/core/converters/json-converter.js` and `node` is on PATH
- **THEN** the reader parses all archived changes in one `node` process, returns the deltas of valid changes and the error reasons of unread changes, and starts no per-change `openspec show` process

#### Scenario: Fallback when batch converter is unavailable or fails
- **WHEN** the package converter module is absent or the batch `node` call exits non-zero
- **THEN** the reader falls back to per-change `openspec show --json --deltas-only` calls and returns their deltas and unread reasons

#### Scenario: A change that openspec cannot show
- **WHEN** `openspec show` exits 1 for the archived change of the fixture repository with the message "Change must have a Why section"
- **THEN** the reader lists the change with that message, gives no delta for it, and still gives the totals 1 at the base and 2 at the head
