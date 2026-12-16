"""Local context editing, analysis and supervised proposal decisions."""

import json
import uuid

from .common import _hash, _now, _page, _project
from .errors import ProjectError
from .grouping import translation_units, validate_mapping
from .story import (GLOSSARY, candidate, changed_coverage, coverage, glossary_questions, load_records, pending_comparisons, save_delta,
                    suggest_scenes, validate_record)
from .translation import (_actor, _advance, _apply_translations, _entries, _public_entry,
                          _require, _revision)


def _units(connection, project_id):
    return translation_units(project_id, [_public_entry(e) for e in _entries(connection, project_id)])


def _inherit(connection, parent_id, project, records, actor):
    parent = _project(connection, parent_id)
    if parent_id == project["project_id"] or any(
            parent[k] != project[k] for k in ("source_language", "target_language")):
        raise ProjectError("invalid_context", "Choose another project with the same language pair")
    existing = {r["key"].casefold() for r in records.values() if r["kind"] in GLOSSARY and r["scope"] != "scene"}
    delta = {}
    for item in load_records(connection, parent_id).values():
        if "shared_from" in item or item["scope"] != "series" or item["kind"] not in GLOSSARY:
            continue
        if item["key"].casefold() in existing or item.get("needs_review"):
            continue
        key = "ctx_" + uuid.uuid4().hex
        inherited = dict(item)
        inherited["inherited_from"] = {"project_id": parent_id, "id": item["id"],
                                       "version": item["version"], "actor": item["actor"],
                                       "evidence_ids": inherited.pop("evidence_ids", [])}
        inherited.update(id=key, actor=actor, version=project["context_revision"] + 1)
        delta[key] = inherited
    if not delta:
        raise ProjectError("invalid_context", "No new series glossary records to inherit")
    return delta


def _check_scenes(records, units, delta):
    starts = {u["source_entries"][0]["ordinal"] for u in units}
    ends = {u["source_entries"][-1]["ordinal"] for u in units}
    previous = 0
    for scene in sorted((r for r in records.values() if r["kind"] == "scene"), key=lambda r: r["start"]):
        if scene["start"] <= previous:
            raise ProjectError("invalid_context", "Scene ranges must not overlap")
        if scene["id"] in delta and (scene["start"] not in starts or scene["end"] not in ends):
            raise ProjectError("invalid_context", "A scene boundary cannot split a translation unit")
        previous = scene["end"]


class ContextOperations:
    def get_context(self, project_id):
        with self.store.connect(require_version=3) as connection:
            connection.execute("BEGIN")
            project = _project(connection, project_id)
            records = load_records(connection, project_id)
            units = _units(connection, project_id)
            affected = coverage(records, units)
            last = connection.execute(
                "SELECT affected_json FROM context_changes WHERE project_id=? ORDER BY version DESC LIMIT 1",
                (project_id,)).fetchone()
            proposals = list(pending_comparisons(connection, project_id, units))
            accepted = set()
            if connection.execute("PRAGMA user_version").fetchone()[0] >= 5:
                accepted = {r[0] for r in connection.execute(
                    "SELECT finding_id FROM review_actions WHERE project_id=? AND action='accept_once'", (project_id,))}
            return {"project_id": project_id, "revision": project["revision"],
                    "context_revision": project["context_revision"], "candidate": candidate(project["source_path"]),
                    "suggestions": suggest_scenes(units), "proposals": proposals,
                    "glossary_reviews": list(glossary_questions(records, units, accepted, project["target_language"])),
                    "records": [dict(r, affected=affected[key]) for key, r in records.items()],
                    "last_affected": json.loads(last[0]) if last else []}

    def analyze_context(self, project_id, limit=50, cursor=None):
        """Read a whole-source pass in complete units, independent of translation progress."""
        with self.store.connect(require_version=3) as connection:
            connection.execute("BEGIN")
            project = _project(connection, project_id)
            units = _units(connection, project_id)
            # Context edits can run between pages, but regrouping must not skip cues.
            signature = _hash("".join(u["unit_id"] for u in units).encode())[:24]
            if cursor is not None and (not isinstance(cursor, str) or not cursor.startswith(signature + ".")
                                       or cursor.split(".", 1)[1] in ("", "0")):
                raise ProjectError("invalid_cursor", "Restart analysis after a source or timing change")
            offset = _page(limit, cursor.split(".", 1)[1] if cursor else None)
            page = units[offset:offset+limit]
            starts = {u["source_entries"][0]["ordinal"] for u in page}
            return {"project_id": project_id, "revision": project["revision"],
                    "context_revision": project["context_revision"], "total": len(units),
                    "items": [{"unit_id": u["unit_id"], "entries": [
                        {k: e[k] for k in ("entry_id", "ordinal", "original_start_ms", "original_end_ms",
                                           "start_ms", "end_ms", "source_text", "source_revision", "timing_revision")}
                        for e in u["source_entries"]]} for u in page],
                    "suggestions": [s for s in suggest_scenes(units) if s["start"] in starts],
                    "next_cursor": f"{signature}.{offset+limit}" if offset+limit < len(units) else None}

    def context_history(self, project_id, limit=50, cursor=None):
        offset = _page(limit, cursor)
        with self.store.connect(require_version=3) as connection:
            connection.execute("BEGIN")
            project = _project(connection, project_id)
            rows = connection.execute(
                "SELECT * FROM context_changes WHERE project_id=? ORDER BY version LIMIT ? OFFSET ?",
                (project_id, limit, offset))
            total = project["context_revision"]
            return {"total": total, "next_cursor": str(offset+limit) if offset+limit < total else None,
                    "items": [{"version": r["version"], "actor": r["actor"], "created_at": r["created_at"],
                               "changes": json.loads(r["delta_json"]), "affected": json.loads(r["affected_json"])}
                              for r in rows]}

    def edit_context(self, request):
        return self._mutate("context.edit", request, self._context_action)

    @staticmethod
    def _context_action(connection, req):
        choices = ("record", "records", "delete_id", "inherit_from")
        _require(req, ("project_id", "request_id", "expected_project_revision"), (*choices, "actor"))
        if sum(k in req for k in choices) != 1:
            raise ProjectError("invalid_request", "Select one context edit operation")
        pid = req["project_id"]
        project = _project(connection, pid)
        _revision(project, req["expected_project_revision"])
        actor = _actor(req.get("actor", "human"))
        records = load_records(connection, pid)
        units = _units(connection, pid)
        ids = {i for u in units for i in u["entry_ids"]}
        if "delete_id" in req:
            key = req["delete_id"]
            if not isinstance(key, str) or key not in records:
                raise ProjectError("context_not_found", "Context record does not exist")
            delta = {key: None}
        elif "inherit_from" in req:
            delta = _inherit(connection, req["inherit_from"], project, records, actor)
        else:
            items = req.get("records", [req.get("record")])
            if not isinstance(items, list) or not 1 <= len(items) <= 100:
                raise ProjectError("invalid_context", "Provide 1 to 100 records")
            delta = {}
            for raw in items:
                record = validate_record(raw, project, ids, records, actor)
                if "frame" in records.get(record["id"], {}):
                    raise ProjectError("invalid_context", "Remove this observation and cite a new frame instead")
                if record["id"] in delta:
                    raise ProjectError("invalid_context", "Duplicate edit")
                delta[record["id"]] = record
        if any("shared_from" in records.get(key, {}) for key in delta):
            raise ProjectError("shared_context_protected", "Edit this record on its library node or add a local exception")
        for key, record in records.items():
            if key not in delta and record.get("frame", {}).get("scene_id") in delta:
                delta[key] = dict(record, needs_review=True, version=project["context_revision"] + 1)
        updated = {k: v for k, v in {**records, **delta}.items() if v}
        _check_scenes(updated, units, delta)
        affected = changed_coverage(records, updated, delta, units)
        save_delta(connection, project, actor, delta, affected)
        return {"project_id": pid, "revision": _advance(connection, pid),
                "context_revision": project["context_revision"] + 1, "affected": sorted(affected),
                "record_ids": list(delta)}

    def decide_proposal(self, request):
        def action(connection, req):
            _require(req, ("project_id", "request_id", "expected_project_revision", "proposal_id", "decision"),
                     ("actor", "confirm_protected"))
            pid = req["project_id"]
            project = _project(connection, pid)
            _revision(project, req["expected_project_revision"])
            actor = _actor(req.get("actor", "human"))
            if (not isinstance(req["proposal_id"], str) or req["decision"] not in ("accept", "reject")
                    or not isinstance(req.get("confirm_protected", False), bool)):
                raise ProjectError("invalid_request", "Invalid proposal decision")
            row = connection.execute(
                "SELECT * FROM proposals WHERE project_id=? AND proposal_id=? AND state='pending'",
                (pid, req["proposal_id"])).fetchone()
            if row is None:
                raise ProjectError("proposal_not_found", "Unknown or already decided proposal")
            if req["decision"] == "accept":
                entries = _entries(connection, pid)
                lookup = {e["entry_id"]: e for e in entries}
                units = translation_units(pid, [_public_entry(e) for e in entries])
                starts = {u["entry_ids"][0]: u for u in units}
                candidates = pending_comparisons(connection, pid, units)
                proposal = next(p for p in candidates if p["proposal_id"] == row["proposal_id"])
                if proposal["state"] != "pending":
                    raise ProjectError("proposal_stale", "Source, context or current translation changed")
                items = json.loads(row["entries_json"])
                validate_mapping(starts[items[0]["entry_id"]], items)
                # A bulk suggestion carries unchanged neighbors as evidence.
                # Accept only explicitly proposed corrections, leaving the
                # neighbors' review, protection and translation history intact.
                if "correction_id" in items[0]:
                    items = [item for item in items if item["correction_id"] is not None]
                if any(lookup[i["entry_id"]]["protected"] for i in items) and not req.get("confirm_protected"):
                    raise ProjectError("manual_edit_protected", "Confirm protected entries before acceptance")
                changes = [(lookup[i["entry_id"]], {**i, "state": "translated", "review_state": "human_reviewed"})
                           for i in items]
                # Other scenes may have changed since submission. Record the version actually used.
                snapshot = {**project, "context_revision": row["context_revision"]}
                _apply_translations(connection, snapshot, changes, actor, accepting=True)
                for item in items:
                    if "correction_id" in item:
                        connection.execute(
                            """UPDATE corrections SET change_id=(SELECT change_id FROM changes
                               WHERE entry_id=? ORDER BY rowid DESC LIMIT 1)
                               WHERE project_id=? AND correction_id=? AND proposal_id=?""",
                            (item["entry_id"], pid, item["correction_id"], row["proposal_id"]))
            state = "accepted" if req["decision"] == "accept" else "rejected"
            connection.execute("UPDATE proposals SET state=?, decided_by=?, decided_at=? WHERE proposal_id=?",
                               (state, actor, _now(), row["proposal_id"]))
            return {"project_id": pid, "revision": _advance(connection, pid),
                    "proposal_id": row["proposal_id"], "state": state}
        return self._mutate("proposal.decide", request, action)
