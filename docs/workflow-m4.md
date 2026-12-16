# Season and film collection workflow · API 1.6 · workspace 5

For optional cue and scene evidence see [local video context](video-context.md). Check a saved observation before preparing a new batch. Video sampling never confirms a delivery.

The external agent supplies the language work. One run tracks a selection, analysis sections, decisions, drafts, reviewed targets and checked downloads. The editor can supervise the same run. Opening a workspace starts no translator.

All examples use the installed `subtitle-assistant` command. In the repository substitute `python -S -m subtitle_translator.tool`. Use an explicit absolute workspace for every command. See the [schema](schemas/tool-v1.schema.json) for closed argument shapes, [local HTTP contract](schemas/tool-v1.openapi.json) and [Hungarian GUI guide](gui-preview.md). Use only local, private directories for requests, answers, reports and outputs.

## Select the input

~~~powershell
$work = 'D:\work\coast'
subtitle-assistant --workspace $work doctor --json
subtitle-assistant --workspace $work capabilities --json
subtitle-assistant --workspace $work collection plan --request source.json --json
~~~

An example source.json for a synthetic season follows.

~~~json
{"folder":"D:/incoming/coast","kind":"season","title":"The Coast","season":2,"expected_count":20,"source_language":"en","target_language":"hu"}
~~~

Use exactly one of folder (direct children only), paths (ordered absolute files) or files (uploads with name and content_base64). A browser may only submit uploads. Seasons sort numerically. Films in a collection retain input order. For alternate cuts, use overrides with the zero-based file index, the same film title, action variant and a distinct variant label. An unmarked SDH value is unknown. Use an override for verified metadata. Check gaps and uncertainty even when ready is true. An expected count allows detection of missing final episodes. Resolve blockers by correction, explicit reuse of compatible identical content with project_id, variant or skip.

For a separate import, send the same configuration plus the returned plan_id to collection.apply. A pending receipt records each committed placement. After checking that receipt, repeat only the exact saved operation and UUID. Changed input or a changed library requires another preview. A combined workflow.start can take the source directly and performs its own preview and resumable application.

~~~json
{
  "source":{"folder":"D:/incoming/coast","kind":"season","title":"The Coast","season":2,"expected_count":20,"source_language":"en","target_language":"hu"},
  "parts":3,
  "rules":[{"scope":"season","record":{"kind":"tone","key":"Family","value":"Use familiar address within the family.","source":"Recurring family dialogue","origin":"inference"}}]
}
~~~

~~~powershell
subtitle-assistant --workspace $work workflow start --request start.json --json
subtitle-assistant --workspace $work workflow status --history --json
~~~

Alternatively start with project_ids in order, or omit both inputs to adopt the existing queue. Shared rules go to the common node or specified common ancestor (series, season, collection, film or episode) for the selected language pair. Use library.edit or review.impact and review.edit for subsequent changes. A single ungrouped subtitle can use local context. An active selection must be stopped before replacement.

## Analyze one active subtitle

Follow state, phase and next. Use the same run_id to guard subsequent JSON requests. The ticket ties the active project to its revision. Request parts 1 through the returned parts count, at most 16. The service partitions complete units and includes neighbors with no writable entries. A part may contain more than one 500-cue page.

~~~powershell
subtitle-assistant --workspace $work workflow packet --part 1 --plain
subtitle-assistant --workspace $work workflow analyze --ticket $ticket --part 1 --scenes part1.scenes --json
~~~

Read the episode as a whole. Each UTF-8 scene line contains the first ordinal of a whole unit, one space and an evidence-based description. Cover the episode in order from 1. Do not invent scene changes at part boundaries. A continuation can supply an empty scene file. Keep unknown speakers uncertain. Use up to 99 scenes. Once every part is analyzed, supply the episode story. Alternatively supply all scene files in order directly to resume with --scenes.

~~~text
1 The train arrives. The passengers look out at the coast.
4 A whistle interrupts the conversation.
~~~

~~~powershell
subtitle-assistant --workspace $work workflow status --json
subtitle-assistant --workspace $work workflow resume --ticket $ticket --story 'Passengers arrive by the sea.' --json
subtitle-assistant --workspace $work workflow packet --part 1 --plain
~~~

The service saves cited scene ranges, then prepares one translation batch with the applicable shared and local decisions. A long subtitle may need another batch. Call resume without an answer if next is workflow.resume and the run is waiting for preparation. Reuse an existing prepared batch. Use job.activity with the project and batch IDs for real heartbeats during long work. The queue controls the selection. Job controls apply to one project. A stale heartbeat indicates no recent signal and never grants a second batch.

## Translate and review

The JSON packet is authoritative for timing, IDs, context_ids, protected text and draft differences. The compact view shows context and one line per unit. The number is the first physical ordinal, independent of SRT numbering. Read every cue. In a UTF-8 reply return that number and one space, followed by exactly one text per writable timed cue, separated by a vertical bar. A tilde represents a line break within a cue. Escape literal backslash, tilde or vertical bar with a backslash. Skip neighbor lines starting with # and the contents of fixed cues. Preserve tags, speaker changes, SDH markers and music. Never split by character ratio. For a three-unit example with four writable cues the answer would be

~~~text
1 Itt a vonat!
2 Látod|a tengert?
4 [Vonatfütty]
~~~

~~~powershell
subtitle-assistant --workspace $work workflow check --part 1 --batch-id $batch --answer part1.hu --json
subtitle-assistant --workspace $work workflow draft --part 1 --batch-id $batch --answer part1.hu --json
subtitle-assistant --workspace $work workflow resume --batch-id $batch --reviewed --json
~~~

Check and draft validate the section before writing targets. Drafts are unapproved. The optional draft --reviewed flag records a section review in reviewed_parts. It does not publish targets. For a local blocking read use workflow status --brief --wait-for analyzed or drafted. The other wait options are context, translation and finished. The read returns on a hold or on timeout with the latest state. Inspect wait_timed_out before acting. Avoid duplicate IDs and use one writer per part. To submit all sections together without a separate draft, add --answers part1.hu part2.hu part3.hu to resume. Only use --reviewed after the agent checked meaning, speaker, context, timing and formatting. If uncertain, preserve the draft and use targeted review. The existing batch.submit contract remains available for mixed review states.

A changed batch is rejected. Resume, inspect each new packet and its draft state. The previous members, writable IDs, context and text are available for comparison. Only identical work can be reused. With --changed-only, return just the remaining changed or new units for that part. A protected manual correction remains fixed. Stale approved context needs an explicit comparison through a targeted proposal. Use review.report for the reason. Never clear a human edit to unblock automation.

## Supervise, correct and download

All dotted operations also map to two CLI words, for example review search --request search.json --json. Read operations accept no mutation UUID. Each of the following uses the same workspace.

| Operation | Input and use |
|---|---|
| review.search | project_id or node_id, query, optional field source, target or both. Returns surrounding dialogue, time, identity and review state. |
| review.report | Same scope. Filter by severity, code, entry_id or include_resolved. Page with limit and cursor. CLI --output new.json exports every matching timestamp and its dialogue to a new private file. Omit paging flags for export. |
| review.impact | A proposed context or library change, promote, add_form or corrections. Inspect affected projects, protected entries, batches and downloads. |
| review.edit | Repeat the inspected change with preview_token and fresh request_id. Re-preview after an intervening change. For decide with accept_once or a note use the current revision, actor and reason directly. A blocking problem cannot be dismissed. |
| delivery.status | Ordered project_ids. Full check computes target_ready. With progress_only a translated file awaiting validation may have null readiness. |
| delivery.publish | project_ids and current snapshot, kind file for one item or zip for the selection. A completed queue alone does not establish a current ZIP. |

The default thresholds are 20 and 30 visible characters per second, 42 per line and two lines. Markup has zero width, entities are decoded, line breaks do not count and spaces within rows count. The report measures saved and finally wrapped target text separately. Advisory and optional video observations do not block a structurally valid delivery. Evidence-based address rules are directional. A dated decision begins at a complete unit in its cited cut, then follows library order. A sibling cut at the anchor needs separate evidence.

After submission the service validates and publishes any missing current target. Once all targets are current it publishes a ZIP of SRTs and sidecar JSON and text reports. A blocked export preserves the completed translation. Inspect reason and delivery_request_id. Resolve the cause and resume. After the last episode verify against the exact original folder when all of it was selected.

~~~powershell
subtitle-assistant --workspace $work workflow resume --json
subtitle-assistant --workspace $work workflow verify --folder 'D:\incoming\coast' --json
~~~

Use the returned zip_path, report_path and manifest_path or authenticated GET /ui/delivery/{request_id}/{kind} with the current file or ZIP receipt. Kinds are file, zip, manifest and report. Any changed selection, revision, receipt or content requires a fresh check. The manifest contains counts and timestamps without dialogue. Reported retries and workarounds come from the agent's optional nonnegative retries and workarounds counters on resume. Semantic and video acceptance remain separate.

## Independent proofreading

Use a different agent from the original translator. The tool has no model account and cannot authenticate the person or model behind a label. It checks normalized labels against the translation, saved draft and edit authors. Relabeling the translator defeats the purpose of this check. A human can supervise through the same editor.

For a new run, add `"proofread":true` alongside `source` or `project_ids` in the workflow start request. For an existing run, use the following command once. The existing selection and its translations stay in place. Old downloads no longer count as current. A separate restored workspace keeps an earlier delivery available during comparisons.

~~~powershell
subtitle-assistant --workspace $work proofread start --run-id $run --parts 3 --json
subtitle-assistant --workspace $work proofread status --json
~~~

The workflow enters `proofreading` after translation. Each project has one-based selection and part numbers. Independent agents may read different completed subtitles concurrently. Read all parts reported by the packet. A short subtitle may have fewer parts than requested. Each packet includes whole units, scene and story context, shared rules, bilingual neighbors, timings and rendered metrics. Use JSON for timestamps and exact formatting. The compact view gives a ticket on the first line. A flag such as `!34/20` means about 34 visible characters per second and a suggested budget of 20 characters for that cue. `+lines` marks more than two display lines. The asterisk marks fixed or neighboring text.

~~~powershell
subtitle-assistant --workspace $work proofread packet --index 1 --part 1 --actor Reader --plain
subtitle-assistant --workspace $work proofread check --index 1 --part 1 --actor Reader --ticket $ticket --answer fixes.txt --json
subtitle-assistant --workspace $work proofread submit --index 1 --part 1 --actor Reader --ticket $ticket --answer fixes.txt --reviewed --json
~~~

Use one UTF-8 line per change with the ordinal, a reason code and the entire corrected text. Use `~` for line breaks and escape literal `~`, `|` and backslash with a backslash. Codes are `speed`, `lines`, `sense`, `voice`, `term`, `style`, `sdh` and `typo`. An empty file explicitly leaves all cues as they are. The answer can also come from standard input with `--answer -`. For example, an invented two-line correction would look like this.

~~~text
23 speed MIRA: Itt vagyok!~[csengő]
~~~

Check and submit both validate the same ticket, part, ownership, speaker markers, markup and target structure. Only submit after reviewing the entire part. The last part applies all corrections for that subtitle atomically. Previously submitted parts stay in their receipts after a restart. An intervening project edit invalidates the old assessment and tickets. Obtain new packets and recheck all parts of that subtitle. A later complete pass retains the first measurement and counts both passes in the summary.

~~~powershell
subtitle-assistant --workspace $work proofread changes --reason sense --limit 50 --json
subtitle-assistant --workspace $work workflow resume --json
subtitle-assistant --workspace $work workflow verify --folder $source --json
~~~

The changes list shows the source, before and after text, reviewer, revision and timestamp for each applied correction. For a repeated pass it includes prior accepted changes once the current revision is fully reviewed. Use `--project` to narrow the list and `--cursor` to page it. The ZIP manifest and verify response include proofreading coverage, edit counts and readability before and after using the same display formatter. Historical 1.4 exports retain their original rendering for byte verification. The formatters never change cue timings. A video check remains separate.

## Recovery

The CLI journals mutation arguments and UUIDs under requests before sending. API responses carry request_id at the top level, including failures for recognized writes. Never log the connection token. api probe checks registration, unauthenticated health and authenticated doctor for the same workspace and instance. The server limits collection.plan, collection.apply and workflow.start to 16 MiB and other operations to 1 MiB. A failed cross-process probe can indicate process or network isolation. Check the phase and elapsed time. The CLI works directly on the same local store.

~~~powershell
subtitle-assistant --workspace $work request receipt --request-id $id --json
subtitle-assistant --workspace $work request reconcile --request-id $id --json
subtitle-assistant --workspace $work workspace backup --output 'D:\backup\coast.sqlite3' --json
subtitle-assistant --workspace 'D:\work\restored' workspace restore --input 'D:\backup\coast.sqlite3' --sha256 $hash --json
~~~

Check a pending or unknown result before retrying. Reuse the saved UUID and exact payload only. The resume receipt acknowledges the linguistic transaction. Look at workflow.status for publication progress. Backup and restore use local CLI paths only. Verified database backups include archived sources, drafts, manual history, decisions, job state and receipts. Connection files, loose request journals and exports stay outside the snapshot. Restore requires a new or empty destination. Rebuild missing deliveries with resume. For an older workspace close all clients and run workspace migrate --expected-version 4 using the actual version reported by doctor. Existing backups are never overwritten.
