"""Transactional subtitle organization, trash and versioned shared context."""

import json
import uuid

from .common import _json, _project
from .context import _units
from .errors import ProjectError
from .queue import progress, queue_edit, queue_status, queue_trash_guard
from .story import changed_coverage, load_records, rule_key, save_delta, validate_record
from .translation import _actor, _advance, _require, _revision


PARENTS = {
    "collection": (None,),
    "film": (None, "collection"),
    "series": (None, "collection"),
    "season": ("series",),
    "episode": ("series", "season"),
}
BASE = ("action", "request_id", "expected_revision")
LANGUAGES = ("source_language", "target_language")


def _check(condition, message, code="invalid_request"):
    if not condition:
        raise ProjectError(code, message)


def _label(value, limit=240):
    _check(isinstance(value, str) and value.strip() and len(value) <= limit and "\x00" not in value,
           f"Expected a non-empty label of up to {limit} characters")
    return value.strip()


def _pair(item):
    return tuple(item[k].strip().casefold() for k in LANGUAGES)


def _ordered_position(requested, count):
    _check(type(requested) is int and requested > 0, "Position must be a positive integer")
    return min(requested, count + 1)


def _node_map(connection):
    nodes = {}
    for row in connection.execute("SELECT * FROM library_nodes ORDER BY position, rowid"):
        node = dict(row)
        node["records"] = json.loads(node.pop("records_json"))
        node["trashed"] = bool(node["trashed"])
        nodes[node["id"]] = node
    for node in nodes.values():
        node["deleted"] = any(n["trashed"] for n in _path(nodes, node["id"]))
    return nodes


def _path(nodes, node_id):
    """Walk leaf first. The permitted parent types enforce a finite tree."""
    while node_id is not None:
        node = nodes[node_id]
        yield node
        node_id = node["parent_id"]


def _order(nodes, node_id):
    return tuple(reversed([n["position"] for n in _path(nodes, node_id)]))


def _effective(nodes, node_id, project):
    """Resolve nearest rules, splitting a cue range only at an explicit change.

    An ordinal belongs to one subtitle variant. A parallel cut in the same
    episode has no proven alignment, so do not project its sibling's ordinal.
    """
    winners, limits = {}, {}
    for node in _path(nodes, node_id):
        applicable = []
        for record in node["records"]:
            if _pair(record) != _pair(project):
                continue
            start, order = 1, ()
            origin = record.get("effective_from")
            if origin:
                anchor = origin["node_id"]
                if not any(n["id"] == node["id"] for n in _path(nodes, anchor)):
                    continue
                order = _order(nodes, anchor)
                if order > _order(nodes, node_id):
                    continue
                if node_id == anchor:
                    if project["project_id"] != origin["project_id"]:
                        continue
                    start = origin["ordinal"]
            applicable.append((order, (origin or {}).get("ordinal", 0), start, record))
        for _, _, start, record in sorted(applicable, key=lambda a: a[:2], reverse=True):
            key = rule_key(record)
            if start > limits.get(key, project["entry_count"]):
                continue
            source = dict(node_id=node["id"], kind=node["kind"], name=node["name"], version=record["version"])
            value = {k: v for k, v in record.items() if k not in LANGUAGES}
            if start > 1:
                value["start"] = start
            if key in limits:
                value["end"] = limits[key]
            winners[record["id"]] = dict(value, shared_from=source, version=project["context_revision"] + 1)
            limits[key] = start - 1
    return winners


def _sync(connection, nodes, pid, node_id, actor):
    """Materialize effective records as history deltas in the same writer transaction.

    The node owns the record. Per-subtitle versions let prepared batches and
    protected targets use the existing stale checks, even after a later move.
    """
    project = _project(connection, pid)
    expected = _effective(nodes, node_id, project)
    records = load_records(connection, pid)
    shared = {k: r for k, r in records.items() if "shared_from" in r}
    delta = {key: None for key in shared.keys() - expected.keys()}
    for key, record in expected.items():
        if (key not in shared or shared[key]["shared_from"]["version"] != record["shared_from"]["version"]
                or any(shared[key].get(bound) != record.get(bound) for bound in ("start", "end"))):
            delta[key] = record
    if not delta:
        return None
    updated = {k: v for k, v in {**records, **delta}.items() if v}
    affected = changed_coverage(records, updated, delta, _units(connection, pid))
    save_delta(connection, project, actor, delta, affected)
    return _advance(connection, pid)


def _change_record(node, request, version, provenance=None):
    pair = {k: _label(request[k], 32) for k in LANGUAGES}
    records = {r["id"]: r for r in node["records"]}
    actor = _actor(request.get("actor", "human"))
    _check(("record" in request) != ("delete_id" in request), "Choose a shared record or delete_id")
    if "delete_id" in request:
        key = request["delete_id"]
        _check(isinstance(key, str) and key in records and _pair(records[key]) == _pair(pair),
               "Select a record for this node and language pair", "context_not_found")
        del records[key]
    else:
        raw = request["record"]
        _check(isinstance(raw, dict) and not set(raw).intersection(("scope", "start", "end", "evidence_ids")),
               "A shared rule cannot refer to local cue ranges or evidence", "invalid_context")
        scope = node["kind"] if node["kind"] in ("film", "episode") else "series"
        value = validate_record(dict(raw, scope=scope), {"context_revision": version - 1}, set(), records, actor)
        key = value["id"]
        _check(key not in records or _pair(records[key]) == _pair(pair),
               "Cannot reassign another language pair's record", "invalid_context")
        # Only the service can attach a validated cross-project citation.
        value.update({k: v for k, v in records.get(key, {}).items() if k in ("citation", "effective_from")})
        value.update(provenance or {})
        _check(not any(_pair(r) == _pair(pair) and rule_key(r) == rule_key(value)
                       and r.get("effective_from") == value.get("effective_from")
                       for k, r in records.items() if k != key),
               "Edit the existing rule with this key", "invalid_context")
        records[key] = {**value, **pair}
    node["records"] = list(records.values())
    return key, actor


class _LibraryEdit:
    """One validated library command inside the service receipt transaction."""

    def __init__(self, connection, request, provenance=None):
        self.db = connection
        self.req = request
        self.provenance = provenance
        self.version = connection.execute("SELECT revision FROM library").fetchone()[0]
        _check(type(request.get("expected_revision")) is int, "An integer library revision is required")
        _check(request["expected_revision"] == self.version, "Library revision does not match", "revision_conflict")
        self.nodes = _node_map(connection)

    def run(self):
        action = self.req.get("action")
        result = {}
        if action in ("create", "update"):
            result = self.node_edit()
        elif action == "project":
            result = self.project_edit()
        elif action in ("trash", "restore", "disband"):
            self.trash()
        elif action == "context":
            result = self.context()
        elif action in ("queue", "pause", "resume", "stop"):
            queue_edit(self.db, self.req)
        else:
            raise ProjectError("invalid_request", "Unknown library action")
        self.db.execute("UPDATE library SET revision=revision+1")
        return {"revision": self.version + 1, **result}

    def node(self, node_id, *, allow_deleted=False):
        _check(isinstance(node_id, str) and node_id in self.nodes, "Unknown library item", "node_not_found")
        node = self.nodes[node_id]
        _check(allow_deleted or not node["deleted"], "Restore the parent first", "library_conflict")
        return node

    def files(self, node_id):
        covered = {key for key in self.nodes if any(n["id"] == node_id for n in _path(self.nodes, key))}
        return [r["project_id"] for r in self.db.execute("SELECT project_id, node_id FROM placements")
                if r["node_id"] in covered]

    def sync_files(self, ids, actor="human"):
        for pid in ids:
            row = self.db.execute("SELECT node_id, trashed FROM placements WHERE project_id=?", (pid,)).fetchone()
            if not row["trashed"] and not any(n["trashed"] for n in _path(self.nodes, row["node_id"])):
                _sync(self.db, self.nodes, pid, row["node_id"], actor)

    def position(self, item, parent, *, project=False):
        if project:
            select = "SELECT project_id FROM placements WHERE node_id IS ? AND project_id IS NOT ? ORDER BY position, rowid"
            update = "UPDATE placements SET position=? WHERE project_id=?"
        else:
            select = "SELECT id FROM library_nodes WHERE parent_id IS ? AND id IS NOT ? ORDER BY position, rowid"
            update = "UPDATE library_nodes SET position=? WHERE id=?"
        siblings = [r[0] for r in self.db.execute(select, (parent, item))]
        if item is not None:
            pos = _ordered_position(self.req.get("position", len(siblings) + 1), len(siblings))
            siblings.insert(pos - 1, item)
        self.db.executemany(update, enumerate(siblings, 1))

    def node_edit(self):
        req = self.req
        create = req["action"] == "create"
        _require(req, (*BASE, "kind", "name") if create else (*BASE, "node_id"),
                 ("parent_id", "name", "number", "position"))
        if create:
            _check(isinstance(req["kind"], str) and req["kind"] in PARENTS, "Unknown library item type")
            node = dict(id="node_" + uuid.uuid4().hex, kind=req["kind"], parent_id=None, number=None, name="")
        else:
            node = self.node(req["node_id"])
            _check(len(req) > len(BASE) + 1, "Specify a change")
        key, kind = node["id"], node["kind"]
        parent = req.get("parent_id", node["parent_id"])
        parent_kind = None if parent is None else self.node(parent)["kind"]
        _check(parent_kind in PARENTS[kind], "This type is not supported under the selected parent")
        number = req.get("number", node["number"])
        _check(number is None or (kind in ("season", "episode") and type(number) is int and 0 <= number <= 999999),
               "Only seasons and episodes accept a number between 0 and 999999")
        name = _label(req.get("name", node["name"]))
        moved = node["parent_id"] != parent
        if create:
            self.db.execute("""INSERT INTO library_nodes(id, parent_id, kind, name, number, position)
                               VALUES (?,?,?,?,?,1)""", (key, parent, kind, name, number))
        else:
            self.db.execute("UPDATE library_nodes SET parent_id=?, name=?, number=? WHERE id=?",
                            (parent, name, number, key))
        if create or moved or "position" in req:
            self.position(key, parent)
        if moved and not create:
            self.position(None, node["parent_id"])
            node["parent_id"] = parent
            node["name"] = name
        if not create and (moved or "position" in req):
            # Reordering one episode can move *other* episodes across a
            # change of register. Refresh the actual stored sibling order.
            self.nodes = _node_map(self.db)
            affected = set(self.files(key))
            for item in self.nodes.values():
                if any("effective_from" in r for r in item["records"]):
                    affected.update(self.files(item["id"]))
            self.sync_files(sorted(affected))
        return {"node_id": key}

    def project_edit(self):
        req = self.req
        _require(req, (*BASE, "project_id", "expected_project_revision"),
                 ("node_id", "name", "position", *LANGUAGES))
        _check(len(req) > len(BASE) + 2, "Specify a change")
        pid = req["project_id"]
        project = _project(self.db, pid)
        _revision(project, req["expected_project_revision"])
        old = self.db.execute("SELECT node_id FROM placements WHERE project_id=?", (pid,)).fetchone()[0]
        dest = req.get("node_id", old)
        if dest is not None:
            _check(self.node(dest)["kind"] in ("film", "episode"), "Select a film or episode for the subtitle")
        name = _label(req["name"]) if "name" in req else project["name"]
        pair = {k: _label(req[k], 32) if k in req else project[k] for k in LANGUAGES}
        language_change = _pair(pair) != _pair(project)
        if language_change:
            has_work = self.db.execute(
                """SELECT 1 FROM entries JOIN translations USING(entry_id) WHERE project_id=?
                   UNION ALL SELECT 1 FROM proposals WHERE project_id=? LIMIT 1""", (pid, pid)).fetchone()
            local = any("shared_from" not in r for r in load_records(self.db, pid).values())
            _check(not has_work and not local, "Import a separate variant to keep existing translations and decisions",
                   "language_change_conflict")
        self.db.execute("UPDATE projects SET name=?, source_language=?, target_language=? WHERE project_id=?",
                        (name, pair["source_language"], pair["target_language"], pid))
        if old != dest or "position" in req:
            self.db.execute("UPDATE placements SET node_id=? WHERE project_id=?", (dest, pid))
            self.position(pid, dest, project=True)
            if old != dest:
                self.position(None, old, project=True)
        changed = _sync(self.db, self.nodes, pid, dest, "human") if old != dest or language_change else None
        return {"project_id": pid, "project_revision": changed or _advance(self.db, pid)}

    def context(self):
        req = self.req
        _require(req, (*BASE, "node_id", *LANGUAGES), ("record", "delete_id", "actor"))
        node = self.node(req["node_id"])
        key, actor = _change_record(node, req, self.version + 1, self.provenance)
        self.db.execute("UPDATE library_nodes SET records_json=? WHERE id=?", (_json(node["records"]), node["id"]))
        self.sync_files(self.files(node["id"]), actor)
        return {"node_id": node["id"], "record_id": key}

    def trash(self):
        req = self.req
        restore, disband = req["action"] == "restore", req["action"] == "disband"
        grouped = "node_id" in req or disband
        _require(req, (*BASE, "node_id" if grouped else "project_id"))
        if grouped:
            node = self.node(req["node_id"], allow_deleted=restore)
            ids = self.files(node["id"])
            trashed, parent = node["trashed"], node["parent_id"]
        else:
            pid = req["project_id"]
            _project(self.db, pid, include_deleted=restore)
            ids = [pid]
            trashed, parent = self.db.execute(
                "SELECT trashed, node_id FROM placements WHERE project_id=?", (pid,)).fetchone()
        _check(bool(trashed) == restore, "Item is not in the expected trash state", "library_conflict")
        if parent is not None:
            self.node(parent)
        if disband:
            # Keep separately trashed descendants out of the active list.
            offset = self.db.execute("SELECT COALESCE(MAX(position),0) FROM placements WHERE node_id IS NULL").fetchone()[0]
            self.db.executemany("""UPDATE placements SET node_id=NULL, position=?,
                                  trashed=CASE WHEN project_id IN hidden_projects THEN 1 ELSE 0 END
                                  WHERE project_id=?""", enumerate(ids, offset + 1))
            self.sync_files(ids)
        elif not restore:
            queue_trash_guard(self.db, ids)
            for pid in ids:
                if not self.db.execute("SELECT 1 FROM hidden_projects WHERE project_id=?", (pid,)).fetchone():
                    _advance(self.db, pid)
        if grouped:
            self.db.execute("UPDATE library_nodes SET trashed=? WHERE id=?", (not restore, node["id"]))
            node["trashed"] = not restore
        else:
            self.db.execute("UPDATE placements SET trashed=? WHERE project_id=?", (not restore, pid))
        if restore:
            self.sync_files(ids)


class LibraryOperations:
    def get_library(self):
        if not self.store.database.exists():
            return {"revision": 0, "nodes": [], "projects": [],
                    "queue": {"state": "idle", "project_ids": [], "current_project_id": None, "completed": 0}}
        with self.store.connect(require_version=4) as connection:
            connection.execute("BEGIN")
            version = connection.execute("SELECT revision FROM library").fetchone()[0]
            nodes = _node_map(connection)
            counts = progress(connection)
            projects = []
            for row in connection.execute(
                    """SELECT p.*, COALESCE(j.state,'pending') job_state
                       FROM placements p LEFT JOIN jobs j USING(project_id) ORDER BY p.position, p.rowid"""):
                pid, parent = row["project_id"], row["node_id"]
                project = _project(connection, pid, include_deleted=True)
                projects.append(dict(project, node_id=parent, position=row["position"], trashed=bool(row["trashed"]),
                                     deleted=bool(row["trashed"] or (parent and nodes[parent]["deleted"])),
                                     job_state=row["job_state"], completed_entries=counts.get(pid, 0)))
            return {"revision": version, "nodes": list(nodes.values()), "projects": projects,
                    "queue": queue_status(connection, counts)}

    def edit_library(self, request):
        return self._mutate("library.edit", request, lambda db, req: _LibraryEdit(db, req).run())
