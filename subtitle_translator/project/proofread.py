"""Independent, revision-bound bilingual review of translated workflow selections."""

from collections import Counter
import json
import unicodedata

from . import packets
from .common import _hash, _json, _page, _project
from .errors import ProjectError
from .grouping import translation_units, validate_mapping
from .library import _check
from .quality import DEFAULTS, _metrics, _render
from .queue import _selection
from .review import _corrections
from .story import load_records, relevant
from .translation import _actor, _advance, _entries, _final, _public_entry, _require, _safe_text

REASONS = {
    "speed": "Olvasási sebesség",
    "lines": "Tördelés",
    "sense": "Jelentés és pontosság",
    "voice": "Beszélő és megszólítás",
    "term": "Következetes szóhasználat",
    "style": "Természetes megfogalmazás",
    "sdh": "Hangjelzés és kiemelés",
    "typo": "Helyesírás",
}


def _key(label):
    return " ".join(unicodedata.normalize("NFKC", label).casefold().split())


def configured(db):
    row = db.execute("SELECT run_id,selected_json,options_json FROM workflows WHERE active=1").fetchone()
    if row:
        options = json.loads(row[2])
        if options.get("proofread"):
            return row[0], json.loads(row[1]), options.get("proof_parts", options["parts"])
    return None


def _steps(db, run, pid, revision):
    pages, completed = {}, []
    for row in db.execute("""SELECT id,stats_json FROM workflow_steps WHERE run_id=? AND project_id=?
            AND operation='proofread' ORDER BY rowid""", (run, pid)):
        info = json.loads(row[1])
        if "verified_revision" in info:
            completed.append(info)
        if info["base_revision"] == revision:
            pages[info["part"]] = row[0]
    if not completed or completed[-1]["verified_revision"] != revision:
        return pages, []
    return pages, completed


def proof_state(db, project, config):
    """None when not requested, pending until a full current revision was checked."""
    pid = project["project_id"]
    if not config or pid not in config[1]:
        return None
    pages, passes = _steps(db, config[0], pid, project["revision"])
    if passes:
        # A later owner edit invalidates the gate until a fresh, complete pass.
        # Keep the first comparison baseline and count earlier applied edits once.
        reasons = Counter()
        for item in passes:
            reasons.update(item["reasons"])
        return dict(complete=True, parts=passes[-1]["parts"], entries=passes[-1]["proofread_entries"],
                    passes=len(passes), checked_entries=sum(i["proofread_entries"] for i in passes),
                    reviewed_sections=sum(i["parts"] for i in passes),
                    changes=sum(reasons.values()), reasons=dict(reasons),
                    before=passes[0]["before"], after=passes[-1]["after"])
    return dict(complete=False, reviewed_parts=sorted(pages))


def _selected(db, request, *, working=False):
    config = configured(db)
    _check(config and request.get("run_id", config[0]) == config[0],
           "Enable proofreading on the selected workflow first", "workflow_changed")
    selection = _selection(db)
    _check(selection.get("project_ids") == config[1], "Selection changed", "workflow_changed")
    if working:
        _check(not selection.get("paused"), "The queue is paused", "queue_not_running")
    return config


def _prepare(db, req):
    run, ids, count = _selected(db, req, working=True)
    index, part = req["index"], req["part"]
    _check(type(index) is int and 1 <= index <= len(ids), "Choose a project by its one-based selection index")
    pid = ids[index - 1]
    project = _project(db, pid)
    actor = _actor(req["actor"]).strip()
    authors = {r[0] for r in db.execute("""SELECT DISTINCT t.actor FROM translations t
               JOIN entries e USING(entry_id) WHERE e.project_id=?
               UNION SELECT DISTINCT actor FROM workflow_drafts WHERE project_id=?
               UNION SELECT DISTINCT actor FROM changes WHERE project_id=?""", (pid, pid, pid))}
    _check(_key(actor) not in {_key(label) for label in authors},
           "Use a different agent from the translators and editors", "independent_reviewer_required")
    job = db.execute("SELECT state,batch_id FROM jobs WHERE project_id=?", (pid,)).fetchone()
    _check(not job or (not job[1] and job[0] not in ("paused", "pause_requested", "cancelled", "failed")),
           "Resolve the current job before proofreading", "queue_not_running")
    pages, complete = _steps(db, run, pid, project["revision"])
    _check(not complete, "This revision is already proofread", "proofread_complete")
    entries = _entries(db, pid)
    _check(entries and all(_final(e, project["context_revision"]) for e in entries),
           "Complete the current translation first", "translation_incomplete")
    _check(not db.execute("SELECT 1 FROM proposals WHERE project_id=? AND state='pending' LIMIT 1", (pid,)).fetchone(),
           "Resolve pending proposals before independent review", "proposal_pending")
    units = translation_units(pid, [_public_entry(e) for e in entries])
    selected, before, after = packets.partition(units, count, part)
    _check(part not in pages, "Part already reviewed. Inspect status or the original receipt", "part_reviewed")
    parts = min(count, len(units))
    records = load_records(db, pid)
    sources = {}
    for unit in selected:
        unit["context_ids"] = [r["id"] for r in relevant(records, unit)]
        sources.update({e["ordinal"]: e for e in unit["source_entries"]})
    rendered = _render(entries)
    for n, e in sources.items():
        e["export_text"] = rendered[n-1]
        duration = e["end_ms"] - e["start_ms"]
        e["metrics"] = _metrics(e["export_text"], duration)
        e["budget"] = min(DEFAULTS["line_length"] * DEFAULTS["lines"], duration * DEFAULTS["cps"] // 1000)
    # Bind the ticket to this reader, selection, part, actual text, timings, rules and layout.
    ticket = _hash(_json([run, pid, project["revision"], project["context_revision"], part, parts,
                          _key(actor), sources, records]).encode())[:32]
    packet = dict(run_id=run, project_id=pid, index=index, name=project["name"], revision=project["revision"],
                  part=part, parts=parts, ticket=ticket, records=list(records.values()),
                  units=selected, before=before, after=after, reviewed_parts=sorted(pages))
    return packet, pages, sources, entries


def compact(packet):
    lines = [f"{packet['ticket']} {packet['name']} {packet['index']} "
             f"{packet['part']}/{packet['parts']} rev {packet['revision']}",
             "# ordinal[!cps/budget or +lines or *fixed] source => target, ~ = line break"]
    used = {key for u in packet["units"] for key in u["context_ids"]}
    for r in packet["records"]:
        if r["id"] not in used and r["kind"] not in ("story", "scene") and "shared_from" not in r:
            continue
        scope = f" {r['start']}-{r.get('end', '')}" if "start" in r else ""
        if "frame" in r:
            if r["id"] in used:
                lines.append(packets.frame_line(r, scope))
            continue
        who = " ".join(r[k] for k in ("speaker", "addressee") if r.get(k) and r[k] != "unknown")
        lines.append(f"# {r['kind']}{scope} {who} {r['key']} = {packets._encode(r['value'])}")
    for label in ("before", "units", "after"):
        for u in packet[label]:
            for e in u["source_entries"]:
                flag = "*" if e["protected"] or e["review_state"] == "human_reviewed" else ""
                m = e.get("metrics")
                if m:
                    if m["cps"] > DEFAULTS["cps"]:
                        flag += f"!{m['cps']:.0f}/{e['budget']}"
                    if m["lines"] > 2:
                        flag += "+lines"
                else:
                    flag = "*neighbor"
                lines.append(f"{e['ordinal']}{flag} {packets._encode(e['source_text'])} => "
                             + packets._encode(e["target_text"]))
    return "\n".join(lines)


def _edits(packet, sources, answer):
    _check(isinstance(answer, str), "Provide a text answer, empty if unchanged")
    items = {}
    for line in answer.splitlines():
        if not line.strip():
            continue
        fields = line.split(maxsplit=2)
        _check(len(fields) == 3 and fields[0].isascii() and fields[0].isdigit() and len(fields[0]) <= 9
               and fields[1] in REASONS, "Expected ordinal, reason code and target text")
        number, reason = int(fields[0]), fields[1]
        if number not in sources or number in items:
            raise ProjectError("invalid_request", "Select each cue in this part at most once", {"ordinal": number})
        entry = sources[number]
        _check(not entry["protected"] and entry["review_state"] != "human_reviewed",
               "Leave human and protected text intact", "protected_target")
        decoded = packets._decode(fields[2])
        _check(len(decoded) == 1, "Use a separate line per correction and escape literal pipes")
        after = _safe_text(entry, decoded[0])
        if after == entry["target_text"]:
            raise ProjectError("invalid_request", "Remove unchanged corrections", {"ordinal": number})
        items[number] = dict(entry_id=entry["entry_id"], before=entry["target_text"], after=after,
                             reason=reason, review_state="agent_reviewed",
                             correction_id=f"proof-{packet['ticket']}-{number}")
    for unit in packet["units"]:
        if any(e["ordinal"] in items for e in unit["source_entries"]):
            mapped = [dict(entry_id=e["entry_id"], text=items.get(e["ordinal"], {}).get("after", e["target_text"]))
                      for e in unit["source_entries"]]
            validate_mapping(unit, mapped)
    return list(items.values())


def _review(db, req, write):
    required = ("actor", "index", "part", "ticket", "answer")
    _require(req, required + (("reviewed", "request_id") if write else ()), ("run_id",))
    packet, pages, sources, entries = _prepare(db, req)
    _check(req["ticket"] == packet["ticket"], "Read the current bilingual packet again", "revision_conflict")
    edits = _edits(packet, sources, req["answer"])
    pid, revision, part = packet["project_id"], packet["revision"], packet["part"]
    result = dict(project_id=pid, revision=revision, part=part, parts=packet["parts"], entries=len(sources),
                  changes=len(edits), corrections=edits, reviewer=req["actor"].strip(), complete=False)
    if not write:
        return result
    _check(req["reviewed"] is True, "Confirm review of every cue in this part", "review_required")
    from .workflow import _step
    stats = dict(base_revision=revision, part=part, parts=packet["parts"], reviewer=result["reviewer"],
                 checked_entries=len(sources), suggestions=len(edits))
    if len(pages) + 1 == packet["parts"]:
        from .delivery import _readability
        before = _readability(entries, _render(entries), DEFAULTS)["exported"]
        decisions = {part: result}
        for key, rid in pages.items():
            decisions[key] = json.loads(db.execute("SELECT result_json FROM requests WHERE request_id=?",
                                                   (rid,)).fetchone()[0])
        reasons = Counter()
        for key, decision in sorted(decisions.items()):
            changes = decision["corrections"]
            reasons.update(item["reason"] for item in changes)
            for start in range(0, len(changes), 500):
                batch = [dict(item, reason=REASONS[item["reason"]]) for item in changes[start:start + 500]]
                corrected = _corrections(db, dict(action="corrections", project_id=pid,
                                         expected_project_revision=revision, actor=decision["reviewer"],
                                         corrections=batch), req["request_id"])
                revision = corrected["revision"]
                _check(all(c["mode"] == "replace" for c in corrected["corrections"]),
                       "Resolve pending changes before review", "correction_conflict")
        if not reasons:
            revision = _advance(db, pid)
        current = _entries(db, pid)
        after = _readability(current, _render(current), DEFAULTS)["exported"]
        stats.update(verified_revision=revision, proofread_entries=len(entries), proofread_changes=sum(reasons.values()),
                     before=before, after=after, reasons=dict(reasons))
        result.update(complete=True, revision=revision, total_changes=sum(reasons.values()), before=before, after=after)
    _step(db, req, packet["run_id"], pid, "proofread", **stats)
    return result


class ProofreadOperations:
    def start_proofread(self, request):
        def activate(db, req):
            _require(req, ("run_id", "request_id"), ("parts",))
            run = db.execute("SELECT run_id,selected_json,options_json FROM workflows WHERE active=1").fetchone()
            _check(run and run[0] == req["run_id"] and json.loads(run[1]) == _selection(db).get("project_ids"),
                   "Check the selected run", "workflow_changed")
            options = json.loads(run[2])
            _check(not options.get("proofread"), "Proofreading is already enabled", "workflow_active")
            parts = req.get("parts", options["parts"])
            _check(type(parts) is int and 1 <= parts <= 16, "Choose between 1 and 16 parts")
            options.update(proofread=True, proof_parts=parts)
            db.execute("UPDATE workflows SET options_json=? WHERE active=1", (_json(options),))
            return dict(run_id=run[0], parts=parts, projects=len(json.loads(run[1])))
        return self._mutate("proofread.start", request, activate)

    def proofread_status(self, request):
        _require(request, (), ("run_id",))
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN")
            run, ids, parts = _selected(db, request)
            items = []
            for index, pid in enumerate(ids, 1):
                p = _project(db, pid)
                status = proof_state(db, p, (run, ids, parts))
                items.append(dict(index=index, project_id=pid, name=p["name"], revision=p["revision"], **status))
            return dict(run_id=run, parts=parts, items=items, total=len(items),
                        completed=sum(i["complete"] for i in items))

    def proofread_changes(self, request):
        """Page the currently applied revisions. A partial response is never an edit."""
        _require(request, (), ("run_id", "project_id", "reason", "limit", "cursor"))
        limit = request.get("limit", 50)
        cursor = request.get("cursor")
        _check(cursor is None or isinstance(cursor, str), "Use the cursor from the previous page")
        offset = _page(limit, cursor)
        reason = request.get("reason")
        _check("reason" not in request or isinstance(reason, str) and reason in REASONS, "Unknown reason code")
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN")
            run, ids, _ = _selected(db, request)
            _check("project_id" not in request or request["project_id"] in ids, "Choose a selected project")
            rows = []
            for index, pid in enumerate(ids, 1):
                if request.get("project_id", pid) != pid:
                    continue
                _, passes = _steps(db, run, pid, _project(db, pid)["revision"])
                if not passes:
                    continue
                rows.extend(dict(r, index=index) for r in db.execute("""
                    SELECT c.project_id,c.entry_id,c.actor,c.reason,c.before_text,c.after_text,c.change_id,
                           e.ordinal,e.start_ms,e.end_ms,e.source_text,p.revision,p.name,
                           json_extract(w.stats_json,'$.verified_revision') AS reviewed_revision
                      FROM workflow_steps w JOIN corrections c ON w.id=c.request_id
                      JOIN projects p ON p.project_id=c.project_id JOIN entries e ON e.entry_id=c.entry_id
                     WHERE w.run_id=? AND w.project_id=? AND w.operation='proofread'
                       AND json_extract(w.stats_json,'$.verified_revision') IS NOT NULL
                       AND (? IS NULL OR c.reason=?) ORDER BY e.ordinal,w.rowid""",
                    (run, pid, reason, REASONS.get(reason))))
            return dict(run_id=run, items=rows[offset:offset+limit], total=len(rows),
                        next_cursor=str(offset+limit) if offset+limit < len(rows) else None)

    def proofread_packet(self, request):
        _require(request, ("actor", "index", "part"), ("run_id",))
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN")
            return _prepare(db, request)[0]

    def proofread_check(self, request):
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN")
            return _review(db, request, False)

    def proofread_submit(self, request):
        return self._mutate("proofread.submit", request, lambda db, req: _review(db, req, True))
