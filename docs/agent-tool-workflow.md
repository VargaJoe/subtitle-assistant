# Agent tool workflow — API 1.6, workspace schema 5

For optional cue and scene evidence see [local video context](video-context.md). Check a saved observation before preparing a new batch. Video sampling never confirms a delivery.

For [independent proofreading](workflow-m4.md#independent-proofreading), use a separate
reviewer for all bilingual packets. Check the [M4.1 trial](m41-acceptance.hu.md)
for the measured effects on a full season.

The external agent supplies translations using its own model. The shared service
stores and validates them; neither CLI nor HTTP starts a translation provider.
Python 3.10+ and the standard library suffice. Run the following from the repository
root, or install with `python -m pip install --no-deps .` and replace
`python -S -m subtitle_translator.tool` with `subtitle-assistant`.

## Full seasons and film collections

Follow the [end-to-end agent guide](workflow-m4.md) for shared decisions, section analysis, keyed drafts, recovery, corrections and checked ZIP delivery. Start with an explicit workspace and use the same path for every command.

## Direct CLI

Use an explicit absolute workspace. These examples use PowerShell variables:

```powershell
$work = 'D:\path\subtitle-workspace'
python -S -m subtitle_translator.tool doctor --workspace $work --json
python -S -m subtitle_translator.tool project import --input 'D:\path\source.srt' --source en --target hu --workspace $work --json
python -S -m subtitle_translator.tool project list --workspace $work --json
python -S -m subtitle_translator.tool project status --project <project_id> --workspace $work --json
```

Every command with `--json` returns one envelope: `ok`, `api_version`,
`request_id`, `warnings`, and `data` or `error`. Errors exit 1. Mutations accept UUID
request IDs. Save exact UTF-8 JSON request files before sending; the examples below
use placeholders that must be replaced with returned values and real UUIDs.

Prepare with `batch prepare --request prepare.json --workspace $work --json`:

```json
{"request_id":"<uuid>","project_id":"<project_id>","expected_project_revision":1,"max_chars":6000,"context_before":2,"context_after":2,"actor":"Cody"}
```

The returned `data.batch` includes `batch_id`, source hash, content/context
revisions and `units`. Each unit includes stable cue IDs, source text/times,
formatting runs, surrounding source/target context and `writable_entry_ids`.
Grouping uses sentence-continuation and formatting heuristics. It is conservative
input preparation, not verified speaker or scene recognition. A unit is never cut
to meet `max_chars`; increase the budget on `unit_too_large`.

Translate units together, then assign the translated phrases to the original cue
IDs. New display rows within a cue are allowed. Return every writable cue exactly
once, without timestamps. Submit using `batch submit --request submit.json`:

```json
{
  "request_id":"<uuid>","batch_id":"<batch_id>",
  "expected_project_revision":1,"source_sha256":"<returned hash>",
  "context_revision":0,"actor":"Cody",
  "translations":[{"unit_id":"<unit_id>","entries":[
    {"entry_id":"<cue_id>","text":"A teljes csoport alapján fordított szöveg.","state":"translated","review_state":"agent_reviewed"}
  ]}]
}
```

States: `draft`, `needs_review`, `translated`, `intentionally_preserved`. Final
states require `agent_reviewed` or `human_reviewed`; unchecked work stays incomplete.
Intentional preservation must retain source wording. Markup supports `i`, `b`,
`u`, `font`; ambiguous or unsupported source markup requires source review.
Full-cue styles, partial emphasis, speaker and accessibility markers are checked;
partial emphasis and semantic placement still need linguistic review.

A successful submission is atomic and advances the project revision. Missing,
duplicate, unknown or non-writable IDs reject the whole batch. No source-text
fallback or positional padding is used. Repeating the exact UUID/payload returns
its saved result. Fetch a prepared batch with `batch get --batch <id>`.

```powershell
python -S -m subtitle_translator.tool request receipt --request-id <uuid> --workspace $work --json
python -S -m subtitle_translator.tool issue list --project <id> --workspace $work --json
python -S -m subtitle_translator.tool project validate --project <id> --workspace $work --json
python -S -m subtitle_translator.tool project export --project <id> --variant target --expected-revision <revision> --output 'D:\path\new.hu.srt' --workspace $work --json
```

Source validation can succeed while `target_ready` is false. Target export requires
all cues reviewed at current source/timing/context revisions, then rechecks markup
and exact cue index/start/stop mapping after display wrapping. `source` exports the
working source; `original` exports the archived original bytes. Outputs never
overwrite existing files or the imported source. Manual source/timing edits are
the only operations allowed to change working anchors.

## Context and proposals

Run the same CLI prefix with `--workspace $work --json` on each command.

| CLI | HTTP operation | Result |
|---|---|---|
| `context get --project <id>` | `context.get` | Candidate, saved records, scene suggestions, affected ordinals and unresolved proposals |
| `context analyze --project <id> --limit 50` | `context.analyze` | Complete units in source order, including original and working cue times, regardless of translation state |
| `context history --project <id>` | `context.history` | Ordered version deltas and affected ordinals. A null record means deletion |
| `context edit --request edit.json` | `context.edit` | New project and context revisions, record IDs and affected ordinals |
| `proposal decide --request decision.json` | `proposal.decide` | A decision on one complete proposed unit |

Use the returned `next_cursor` as `--cursor` for analysis and history. Analysis
pages count units. Restart analysis on `invalid_cursor` after source edits.
Read through the end before synthesizing a story. Keep scene summaries with
their ranges. The tool suggests boundaries using original gaps, textual cues
and local vocabulary shifts. People or agents supply the actual summaries.

```json
{
  "request_id":"<uuid>", "project_id":"<id>", "actor":"Cody",
  "expected_project_revision":2,
  "record":{"scope":"scene","kind":"address","key":"Doctor and friend",
    "value":"tegezés","start":1,"end":2,"speaker":"unknown","addressee":"unknown",
    "source":"Dialogue in the opening scene","origin":"inference","evidence_ids":["<cue_id>"]}
}
```

An edit supplies exactly one of `record`, `records` (1–100 atomic upserts),
`delete_id` or `inherit_from` (another project ID). Omit the record ID to
create. Update with its `id` and the complete writable fields defined in
[`ContextRecord`](schemas/tool-v1.schema.json). The server owns version,
actor, affected ordinals, inheritance and review metadata. Keep the original
request UUID when checking a receipt. A correction can restore old values as
a new revision. History retains prior decisions.

- Use `series`, `film`, `episode` or `scene` scope. Scene scope requires
  1-based inclusive physical ordinals `start` and `end`. Saved `scene`
  boundaries must enclose complete units and cannot overlap. Send adjacent
  boundary changes together in `records`. Narrow facts such as a speaker
  label can reference a single cue. Impact expands to the entire unit.
- Supply `key`, `value`, `kind`, `scope`, `source` and `origin` on each record.
  Use `identity` for the corrected title/year/season/episode and identification
  details. The filename candidate is an inference. Other kinds include
  `story`, `genre`, `tone`, `character`, `relationship`, `address`, `speaker`,
  `scene`, `question`, `name`, `nickname`, `term`. Distinguish `metadata`,
  `observation`, `inference` and `human` origins. Cite a URL, editorial reference
  or source location, optionally with `evidence_ids`. Keep uncertain identities
  unknown. Changing referenced evidence flags the dependent record for review.
- For a glossary item set `key` to the source spelling, `aliases` to alternative
  source forms, `value` to the approved wording and `forms` to acceptable target
  forms. Both lists are optional. A scene exception overrides the matching
  general key. Explicit inheritance copies new, current series names, nicknames
  and terms for the same language pair into an independent snapshot. It retains
  the parent project, record and version. Later parent edits do not propagate.
- Match each unit's `context_ids` to the deduplicated `batch.context.records`.
  Use the supplied context revision, including when a record has an older
  individual version. Treat `needs_review` and inferred assertions cautiously.
  `glossary_review` is a reader check for possible divergence, including
  unlisted inflections. It does not assert a mistranslation.

For targeted work add `"entry_ids":["<cue_id>"]` to the normal prepare request.
All selected units must fit the source budget. The GUI can queue this itself.
Fetch the job's batch ID instead of preparing competing work. Check `mode`.
In `proposal` mode writable slots take suggestions only, including for protected
cues. Submit using the normal unit format. Inspect `proposal_ids` and
`context.get.proposals`. Ordinary batches exclude pending comparisons and
context-stale units. A null batch can still mean human review remains.

An explicit owner decision uses the following shape.

```json
{"request_id":"<uuid>","project_id":"<id>","expected_project_revision":4,
 "proposal_id":"<proposal_id>","decision":"reject","actor":"GUI"}
```

`accept` reviews and protects the whole unit. Protected replacement additionally
requires explicit `confirm_protected:true`. A stale proposal can only be rejected.
Reject preserves the target and any remaining review requirement. Unaffected
proposals stay usable and record the context version actually supplied.

## Editing, history and supervision

`entry edit --request edit.json` accepts:

```json
{"request_id":"<uuid>","project_id":"<id>","entry_id":"<cue_id>","expected_project_revision":2,"actor":"Joe","changes":{"target_text":"Kézzel javított szöveg.","review_state":"human_reviewed"}}
```

Allowed changes: `source_text`, `start_ms`, `end_ms`, `target_text`, `protected`,
`review_state`, `clear_target`. Target edits are protected by default. Explicit
`protected:false` allows future agent writes. `clear_target:true` removes a target
and cannot accompany target/review/protection fields. Source/timing edits mark an
existing translation for review and invalidate prepared batches. Every saved cue
change has before/after history, including batch submissions.

Read `entry history --project <id> --entry <cue_id>`. Restore with
`entry restore --request restore.json`, containing UUID, project ID, change ID,
current `expected_project_revision`, optional actor. Restore writes a new revision
and history record; restoring stale work does not mark it reviewed.

Report activity using `job activity --request activity.json`:

```json
{"request_id":"<uuid>","project_id":"<id>","agent_label":"Cody","phase":"translating","batch_id":"<active_batch_id>","ttl_seconds":120}
```

Phases: `starting`, `analyzing`, `translating`, `validating`, `waiting`, `paused`,
`finished`, `failed`. Activity never increments content revision. `job status`
returns state, phase, `freshness` (`fresh`, `stale`, `unknown`) and completed counts.
An expired heartbeat does not imply completion. Actor labels are metadata.

`job control --request control.json` takes UUID, project ID and `action`:
`pause`, `resume`, `cancel`. Pause is cooperative: `pause_requested` allows the
already running batch to finish atomically, then becomes `paused`; a well-behaved
agent checks status before submitting and acknowledges pause instead. Cancellation
immediately invalidates prepared batches. Pause/cancel never resume from ordinary
activity reports. Revisions protect the agent and a later GUI from concurrent edits.

## Local HTTP API

Run `python -S -m subtitle_translator.tool api serve --workspace $work --allowed-root 'D:\path' --json`
in a dedicated process. It binds loopback and chooses a free port by default.
The first stdout line is a readiness envelope; credentials are absent from it.
The generated private `api-connection.json` stays in the workspace. Treat it as a
local credential; do not copy it into prompts, logs or source control.

Use `api call --request operation.json --workspace $work --json` from another
process. It discovers the endpoint and token automatically:

```json
{"operation":"project.status","arguments":{"project_id":"<id>"}}
```

All domain operations in `capabilities` use this envelope. For JSON-request CLI
operations, `arguments` is the same request object. Other operations use service
field names (`input_path`, `output_path`, `project_id`, `expected_revision`, etc.)
defined in [the schemas](schemas/tool-v1.schema.json).

- Public `GET /api/v1/health` checks transport only.
- Authenticated `GET /api/v1/capabilities` and schema discovery describe the tool.
- Authenticated `POST /api/v1/operations` invokes the closed operation set.
- `api stop --workspace $work --json` requests authenticated clean shutdown.

See [OpenAPI](schemas/tool-v1.openapi.json) for exact HTTP paths and responses.
Import/export paths are restricted to `--allowed-root` (default server cwd).
There is no account or client registration. No wildcard CORS is enabled. HTTP
errors retain the domain envelope (400 input, 404 absent, 409 conflict/incomplete,
422 invalid translation, 503 busy). Client proxy/redirect handling cannot forward
the local token. A stopped API returns `api_not_running`/`api_unavailable`;
direct CLI continues using the same persistent project. Do not mutate the
connection file manually to recover a domain error.

## Library and sequential translation

Run `library get --workspace $work --json` for the hierarchy, language-specific
rules and queue. A `project_id` identifies one subtitle, including when a film
has multiple releases. Follow `node_id` and parent links for membership.
Use `library edit --request <file>` with the library's `expected_revision` and
a saved UUID. Use the same arguments with `library.edit` over HTTP. See the
[library guide](project-library.hu.md) and [request schema](schemas/tool-v1.schema.json).

For a requested season, confirm the ordered project IDs from the GUI queue or
save a `queue` action with `project_ids`. Read `queue.current_project_id` again
before preparing and submitting. Retrieve an existing `job.status.batch_id`.
A pause, failure or blocked review holds the current item. The next one becomes
current when the preceding translations are reviewed and up to date. Validate
each subtitle and export it separately. The GUI does not start an agent.

Read inherited `shared_from` records via each unit's `context_ids`. Add local
exceptions with `context.edit`. Only edit the owning library node for an
explicitly shared decision. A shared change may invalidate prepared batches.

## Existing v1, v2 or v3 workspace

`doctor` reports `migration_required`. Read operations remain available for the
existing schema. Stop older clients before migration. Use the actual version
in `workspace migrate --expected-version 4 --workspace $work --json` (use 1 for v1, 2 for v2, 3 for v3).
The exclusive `before-schema-vN.sqlite3` backup for the starting version
includes WAL content and is checked before schema changes. Existing backups
are never overwritten. New workspaces start at schema 5. Migration is an
administrative operation: it returns its durable schema state rather than a
content-mutation receipt. An interrupted migration requires checking `doctor`
and the reported backup before retrying; do not delete the backup automatically.

## Partial work and draft exports

Save unfinished wording as `draft`/`unchecked` (manual edits default to this),
without claiming a review. It survives reopening the same workspace.
For video testing before review is complete, explicitly request:

```powershell
python -S -m subtitle_translator.tool project export --project <id> --variant draft --expected-revision <revision> --output 'D:\path\new.hu.draft.srt' --workspace $work --json
```

The SRT preserves every current cue index and timing anchor. Pending cues carry
visible review/stale markers; missing translations use marked working-source
text. The response and immutable export receipt contain a `draft` report with
every pending cue ID, ordinal, timestamps and reason. GUI downloads require
confirmation and offer that snapshot as a separate human-readable review list.
The export does not mark anything reviewed or change the saved project.
`target` remains the fully reviewed final export. Structural SRT corruption
still blocks either variant. Use exact request IDs/receipts for draft retries too.

The [supervised editor](gui-preview.md) shares context and proposals with the agent.
Try the [Hungarian walkthrough](gui-tutorial.hu.md) with a local demo agent.
Provider OAuth, frames and STT remain later milestones.
