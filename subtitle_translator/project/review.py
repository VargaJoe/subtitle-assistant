"""Preview context propagation and save supervised quality decisions atomically."""

import json
import uuid

from .common import _json, _now, _project
from .context import ContextOperations, _units
from .errors import ProjectError
from .grouping import validate_mapping
from .library import LANGUAGES, _LibraryEdit, _check, _label, _node_map, _path
from .quality import digest, find_open, report, search
from .review_schema import REVIEW_SCHEMA
from .story import GLOSSARY, _contains, pending_comparisons
from .translation import (_actor, _advance, _apply_translations, _entries, _require,
                          _revision, _safe_text, _stale_reasons)

__all__ = ("REVIEW_SCHEMA", "ReviewOperations", "project_quality", "project_report")


def project_quality(db, pid, cache=None):
    return report(db, {"project_id": pid, "summary_only": True}, cache=cache)["summary"]


def project_report(db, pid, limit=5, cache=None):
    """Callers reading multiple projects may share a dict within one read transaction."""
    return report(db, {"project_id": pid, "limit": limit}, cache=cache)


COMMON = ("action", "project_id", "expected_project_revision", "actor", "reason")
NOTE_CODES = ("speaker", "unknown_speaker", "relationship", "misheard", "scene_claim", "other")
EDITABLE = ("id", "kind", "key", "value", "aliases", "forms", "origin", "speaker", "addressee", "source")


def _cue(db, pid, eid):
    _check(isinstance(eid, str), "Select a cue")
    row = db.execute("SELECT * FROM entries WHERE project_id=? AND entry_id=?", (pid, eid)).fetchone()
    _check(row is not None, "Select a cue in this project", "entry_not_found")
    return dict(row)


def _check_project(db, req):
    project = _project(db, req["project_id"])
    _revision(project, req["expected_project_revision"])
    _actor(req["actor"])
    if "reason" in req:
        _label(req["reason"], 2000)
    return project


def _log(db, req, rid, eid, finding, evidence):
    db.execute("INSERT INTO review_actions VALUES (?,?,?,?,?,?,?,?,?,?)",
               (rid, req["project_id"], eid, finding, req.get("decision", req["action"]),
                req["expected_project_revision"], req["actor"], req["reason"], _json(evidence), _now()))


def _review(db, req, rid):
    if req["action"] == "note":
        _require(req, (*COMMON, "entry_id", "code", "evidence"), ("severity",))
        project = _check_project(db, req)
        entry = _cue(db, project["project_id"], req["entry_id"])
        severity = req.get("severity", "advisory")
        _check(req["code"] in NOTE_CODES and severity in ("advisory", "video"), "Invalid review note")
        evidence = dict(code=req["code"], severity=severity, description=_label(req["evidence"], 4000),
                        source_revision=entry["source_revision"], timing_revision=entry["timing_revision"])
        _log(db, req, rid, entry["entry_id"], rid, evidence)
        result = dict(note_id=rid, entry_id=entry["entry_id"])
    else:
        _require(req, (*COMMON, "finding_id", "decision"), ("thresholds",))
        project = _check_project(db, req)
        _check(req["decision"] == "accept_once", "Unknown decision")
        finding = find_open(db, req)
        _check(finding["severity"] != "blocking", "Correct this cue before continuing", "blocking_finding")
        _log(db, req, rid, finding["entry_id"], finding["finding_id"], finding)
        result = dict(finding_id=finding["finding_id"], decision=req["decision"], entry_id=finding["entry_id"])
    pid = project["project_id"]
    return dict(project_id=pid, revision=_advance(db, pid), **result)


def _form(db, req, rid):
    _require(req, (*COMMON, "finding_id", "form"), ("thresholds",))
    project = _check_project(db, req)
    finding = find_open(db, req)
    _check(finding["code"] == "glossary_review", "Select a glossary finding")
    rule = finding["evidence"]["rule"]
    form = _label(req["form"], 160)
    _check(_contains(finding["evidence"]["unit_target"], [form]), "Select a complete form from the translation")
    record = {k: v for k, v in rule.items() if k in EDITABLE}
    forms = record.get("forms", [])
    _check(not any(s.casefold() == form.casefold() for s in [record["value"], *forms]), "Duplicate glossary form")
    record["forms"] = [*forms, form]
    _log(db, req, rid, finding["entry_id"], finding["finding_id"], dict(finding, form=form))
    if "shared_from" in rule:
        library = dict(action="context", request_id=rid, actor=req["actor"], record=record,
                       node_id=rule["shared_from"]["node_id"], **{k: project[k] for k in LANGUAGES},
                       expected_revision=db.execute("SELECT revision FROM library").fetchone()[0])
        return _LibraryEdit(db, library).run()
    record.update({k: rule[k] for k in ("scope", "start", "end", "evidence_ids") if k in rule})
    return ContextOperations._context_action(db, dict(project_id=project["project_id"], request_id=rid,
                                                     expected_project_revision=project["revision"],
                                                     actor=req["actor"], record=record))


def _promote(db, req, rid):
    _require(req, (*COMMON, "entry_id", "node_id", "expected_revision", "record"), ("effective_from",))
    project = _check_project(db, req)
    pid = project["project_id"]
    entry = _cue(db, pid, req["entry_id"])
    node_id = db.execute("SELECT node_id FROM placements WHERE project_id=?", (pid,)).fetchone()[0]
    nodes = _node_map(db)
    _check(any(n["id"] == req["node_id"] for n in _path(nodes, node_id)), "Choose a containing library node")
    raw = req["record"]
    _require(raw, ("kind", "key", "value"), ("aliases", "forms", "speaker", "addressee", "id"))
    _check(raw["kind"] in (*GLOSSARY, "address"), "Only terminology or a form of address can be promoted")
    if raw["kind"] == "address":
        _check(all(raw.get(k) and raw[k] != "unknown" for k in ("speaker", "addressee")),
               "Specify the direction of address")
    citation = {k: entry[k] for k in ("project_id", "entry_id", "ordinal", "source_revision", "timing_revision")}
    citation.update(node_id=node_id, reason=req["reason"], project_revision=project["revision"])
    provenance = {"citation": citation}
    _check(type(req.get("effective_from", False)) is bool, "Invalid effective_from option")
    if req.get("effective_from"):
        _check(entry["entry_id"] in {u["entry_ids"][0] for u in _units(db, pid)},
               "A change cannot split a translation unit", "invalid_context")
        _check("id" not in raw, "Create a dated rule, keeping earlier decisions intact")
        provenance["effective_from"] = {k: citation[k] for k in ("project_id", "node_id", "ordinal", "entry_id")}
    record = dict(raw, origin="observation", source=f"{pid} / {entry['entry_id']}")
    library = dict(action="context", request_id=rid, expected_revision=req["expected_revision"],
                   node_id=req["node_id"], actor=req["actor"], record=record, **{k: project[k] for k in LANGUAGES})
    return _LibraryEdit(db, library, provenance).run()


def _proposal(db, project, unit, mapped, actor, selected):
    """Use the existing comparison and explicit protected-acceptance path."""
    batch_id = "batch_" + uuid.uuid4().hex
    proposal_id = "proposal_" + uuid.uuid4().hex
    pid, version = project["project_id"], project["context_revision"]
    payload = dict(batch_id=batch_id, project_id=pid, mode="proposal", units=[unit], state="submitted",
                   source_sha256=project["source_sha256"], expected_project_revision=project["revision"],
                   context_revision=version)
    db.execute("INSERT INTO batches VALUES (?,?,?,?,?,'submitted',?)",
               (batch_id, pid, project["revision"], version, _json(payload), _now()))
    ids = {x["entry_id"]: x["correction_id"] for x in selected}
    items = [dict(item, before=row, correction_id=ids.get(row["entry_id"]))
             for item, row in zip(mapped, unit["source_entries"])]
    db.execute("INSERT INTO proposals VALUES (?,?,?,?,?,'pending',?,?,NULL,NULL)",
               (proposal_id, pid, batch_id, actor, version, _json(items), _now()))
    return proposal_id


def _corrections(db, req, rid):
    _require(req, ("action", "project_id", "expected_project_revision", "actor", "corrections"))
    project = _check_project(db, req)
    pid, actor = project["project_id"], req["actor"]
    corrections = req["corrections"]
    _check(isinstance(corrections, list) and 1 <= len(corrections) <= 500, "Provide 1 to 500 corrections")
    entries = {e["entry_id"]: e for e in _entries(db, pid)}
    units = _units(db, pid)
    pending = {e["entry_id"] for p in pending_comparisons(db, pid, units)
               if p["state"] == "pending" for e in p["entries"]}
    ids = {row[0] for row in db.execute("SELECT correction_id FROM corrections WHERE project_id=?", (pid,))}
    items = {}
    for raw in corrections:
        _require(raw, ("correction_id", "entry_id", "before", "after", "reason"), ("review_state",))
        key = _label(raw["correction_id"], 160)
        _check(key not in ids, "Correction ID already used", "correction_conflict")
        ids.add(key)
        eid = raw["entry_id"]
        _check(isinstance(eid, str) and eid in entries and eid not in items, "Select each project cue once")
        entry = entries[eid]
        if not entry["target_text"] or raw["before"] != entry["target_text"] or eid in pending:
            raise ProjectError("correction_conflict", "Target changed, is missing or has a pending proposal",
                               {"entry_id": eid, "correction_id": key})
        after = _safe_text(entry, raw["after"])
        _check(after != raw["before"], "The correction must change the text")
        review = raw.get("review_state", "unchecked")
        _check(review in ("unchecked", "agent_reviewed"), "Corrections are drafts unless explicitly reviewed")
        items[eid] = dict(raw, after=after, correction_id=key, actor=actor, review_state=review,
                          reason=_label(raw["reason"], 2000))
    direct = []
    for unit in units:
        selected = [items[i] for i in unit["entry_ids"] if i in items]
        if not selected:
            continue
        members = [entries[i] for i in unit["entry_ids"]]
        _check(all(e["target_text"] for e in members), "Complete this translation unit before correcting it")
        mapped = [dict(entry_id=e["entry_id"], text=items.get(e["entry_id"], {}).get("after", e["target_text"]))
                  for e in members]
        validate_mapping(unit, mapped)
        if any(entries[item["entry_id"]]["protected"] or
               _stale_reasons(entries[item["entry_id"]], project["context_revision"]) for item in selected):
            proposal_id = _proposal(db, project, unit, mapped, actor, selected)
            for item in selected:
                item.update(mode="proposal", proposal_id=proposal_id)
        else:
            for item in selected:
                item["mode"] = "replace"
                state = "translated" if item["review_state"] == "agent_reviewed" else "needs_review"
                direct.append((entries[item["entry_id"]], dict(text=item["after"], state=state,
                                                               review_state=item["review_state"])))
    if direct:
        _apply_translations(db, project, direct, actor)
        for entry, _ in direct:
            key = entry["entry_id"]
            items[key]["change_id"] = db.execute(
                "SELECT change_id FROM changes WHERE entry_id=? ORDER BY rowid DESC LIMIT 1", (key,)).fetchone()[0]
        if any(item["state"] != "translated" for _, item in direct):
            db.execute("UPDATE jobs SET state='pending',phase='waiting' WHERE project_id=? AND state='completed'", (pid,))
    db.executemany("INSERT INTO corrections VALUES (?,?,?,?,?,?,?,?,?,?,?)", [
        (pid, item["correction_id"], rid, item["entry_id"], item["before"], item["after"],
         item["reason"], actor, item.get("change_id"), item.get("proposal_id"), _now()) for item in items.values()])
    return dict(project_id=pid, revision=_advance(db, pid), corrections=list(items.values()))


def _apply_change(db, req, rid):
    kind = req.get("action")
    if kind in ("context", "library"):
        _require(req, ("action", "change"))
        _check(isinstance(req["change"], dict) and "request_id" not in req["change"],
               "Use a single outer request ID")
        command = dict(req["change"], request_id=rid)
        if kind == "context":
            return ContextOperations._context_action(db, command)
        _check(command.get("action") in ("context", "project", "update", "disband"),
               "Choose a shared decision or placement change")
        return _LibraryEdit(db, command).run()
    if kind == "corrections":
        return _corrections(db, req, rid)
    if kind == "add_form":
        return _form(db, req, rid)
    if kind == "promote":
        return _promote(db, req, rid)
    raise ProjectError("invalid_request", "Select an impact review action")


def _downloads(db):
    from .delivery import _metadata
    result = {}
    for row in db.execute("""SELECT f.project_id,f.revision,f.filename,f.export_id FROM delivery_files f
                           JOIN projects p USING(project_id) WHERE f.revision=p.revision"""):
        result.setdefault(row["project_id"], []).append(dict(row))
    for ids, name, snapshot in db.execute("SELECT project_ids_json,filename,snapshot FROM delivery_archives"):
        selection = json.loads(ids)
        try:
            if _metadata(db, selection)[1] == snapshot:
                for pid in selection:
                    result.setdefault(pid, []).append(dict(filename=name, snapshot=snapshot))
        except ProjectError as err:
            if err.code != "project_not_found":
                raise
    return result


def _locations(db):
    nodes = _node_map(db)
    return {pid: (position, [(n["id"], n["position"], n["name"], n["number"])
                             for n in _path(nodes, node_id)])
            for pid, node_id, position in db.execute(
                "SELECT project_id,node_id,position FROM placements WHERE project_id NOT IN hidden_projects")}


def _impact(db, req, rid):
    """Run the real edit under the caller's transaction, checking its effect before commit."""
    version = db.execute("SELECT revision FROM library").fetchone()[0]
    before = {pid: (rev, context) for pid, rev, context in db.execute(
        "SELECT project_id,revision,context_revision FROM projects")}
    batches = {}
    for pid, bid in db.execute("SELECT project_id,batch_id FROM batches WHERE state='prepared' ORDER BY batch_id"):
        batches.setdefault(pid, []).append(bid)
    downloads = _downloads(db)
    locations = _locations(db)
    result = _apply_change(db, req, rid)
    after = _locations(db)
    changes = []
    corrections = [{k: v for k, v in item.items() if k not in ("change_id", "proposal_id")}
                   for item in result.get("corrections", [])]
    for pid, name, rev, context in db.execute(
            "SELECT project_id,name,revision,context_revision FROM projects ORDER BY project_id"):
        old, previous = before[pid]
        moved = locations.get(pid) != after.get(pid)
        if rev == old and not moved:
            continue
        ordinals = set()
        for row in db.execute("SELECT affected_json FROM context_changes WHERE project_id=? AND version>?",
                              (pid, previous)):
            ordinals.update(json.loads(row[0]))
        if corrections:
            ids = {c["entry_id"] for c in corrections}
            ordinals.update(e["ordinal"] for e in _entries(db, pid) if e["entry_id"] in ids)
        units = []
        if ordinals:
            units = [u for u in _units(db, pid) if any(e["ordinal"] in ordinals for e in u["source_entries"])]
        protected = [e["entry_id"] for u in units for e in u["source_entries"] if e["protected"]]
        stale = [d for d in downloads.get(pid, []) if rev != old or "snapshot" in d]
        changes.append(dict(project_id=pid, name=name, revision=old, next_revision=rev, ordinals=sorted(ordinals),
                            unit_ids=[u["unit_id"] for u in units], protected_ids=protected,
                            moved=moved, batch_ids=batches.get(pid, []) if rev != old else [], downloads=stale,
                            context_revision=previous, next_context_revision=context))
    impact = dict(projects=changes, corrections=corrections, library_revision=version)
    inherited = req.get("change", {}).get("inherit_from")
    token = digest([req, impact, before.get(inherited)])
    return dict(impact, preview_token=token), result


class ReviewOperations:
    def search_work(self, request):
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN")
            return search(db, request)

    def quality_report(self, request):
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN")
            return report(db, request)

    def export_review(self, request, output):
        from pathlib import Path
        from ..srt_format import format_timestamp
        from .common import _atomic_create, _hash
        _check(not set(request).intersection(("summary_only", "limit", "cursor")),
               "The export covers all matching findings. Omit paging options.")
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN")
            result = report(db, request, export=True)
        for item in result["items"]:
            item["start"] = format_timestamp(item["start_ms"])
            item["end"] = format_timestamp(item["end_ms"])
        result["next_cursor"] = None
        raw = json.dumps(result, ensure_ascii=False, indent=2).encode()
        path = Path(output).expanduser().resolve()
        _atomic_create(path, raw)
        return dict(path=str(path), sha256=_hash(raw), total=result["total"], summary=result["summary"])

    def preview_impact(self, request):
        _check(isinstance(request, dict), "Expected an impact request")
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                impact, _ = _impact(db, request, str(uuid.uuid4()))
                return impact
            finally:
                db.rollback()

    def review_edit(self, request):
        def action(db, payload):
            req = dict(payload)
            rid = req.pop("request_id")
            if req.get("action") in ("decide", "note"):
                return _review(db, req, rid)
            token = req.pop("preview_token", None)
            _check(isinstance(token, str) and len(token) == 64, "Preview this change first", "preview_required")
            impact, result = _impact(db, req, rid)
            _check(token == impact["preview_token"], "Data or the requested edit changed. Preview again.",
                   "preview_stale")
            return dict(impact, result=result)
        return self._mutate("review.edit", request, action)
