"""Read-only collection planning and resumable, per-file atomic placement."""

import base64
import binascii
import json
from pathlib import Path
import re

from .common import _hash, _json, _now, _path, _read_source, _receipt, _request_id
from .errors import ProjectError
from .grouping import speaker_labels, SOUND
from .library import _LibraryEdit, _check, _label, _node_map, _pair, _path as _ancestors
from .queue import queue_status
from .srt import parse_source
from .translation import _require


_FIELDS = ("folder", "paths", "files", "kind", "title", "season", "source_language", "target_language",
           "encoding", "expected_count", "destination_node_id", "overrides", "queue")
_OVERRIDE = ("action", "project_id", "node_id", "title", "season", "episode", "variant", "sdh",
             "encoding", "source_language", "target_language")
_EPISODE = re.compile(r"(?i)(?:s(\d{1,4})[ ._-]*e|(?<!\d)(\d{1,4})x|(?<!\w)e(?:p)?[ ._-]*)(\d{1,5})(?!\d)")
_CODES = {"en": "en", "eng": "en", "english": "en", "hu": "hu", "hun": "hu", "magyar": "hu",
          "de": "de", "deu": "de", "ger": "de", "fr": "fr", "fra": "fr", "es": "es", "spa": "es",
          "it": "it", "ita": "it", "ja": "ja", "jpn": "ja", "pt": "pt", "por": "pt"}
_SUFFIX = re.compile(r"(?:[. _-](?:sdh|" + "|".join(_CODES) + r"))+$", re.IGNORECASE)


def _digest(value):
    return _hash(_json(value).encode("utf-8"))


def _inputs(req):
    _check(sum(key in req for key in ("folder", "paths", "files")) == 1, "Choose folder, paths or files")
    if "files" in req:
        _check(isinstance(req["files"], list), "Expected an array of uploaded files")
        for upload in req["files"]:
            _require(upload, ("name", "content_base64"))
            name = _label(upload["name"], 255)
            _check(name.lower().endswith(".srt") and not re.search(r'[\\/:*?"<>|\x00-\x1f]', name),
                   "Upload names must be SRT basenames")
            try:
                raw = base64.b64decode(upload["content_base64"], validate=True)
            except (TypeError, ValueError, binascii.Error) as exc:
                raise ProjectError("invalid_request", "Expected base64-encoded SRT bytes") from exc
            yield Path(name), raw
        return
    if "folder" in req:
        folder = _path(req["folder"])
        _check(folder.is_dir(), "Subtitle directory does not exist", "source_not_found")
        try:
            paths = sorted((p for p in folder.iterdir() if p.suffix.lower() == ".srt" and p.is_file()
                            and not p.is_symlink() and p.resolve().parent == folder),
                           key=lambda path: (path.name.casefold(), path.name))
        except OSError as exc:
            raise ProjectError("source_read_error", "Cannot list subtitle directory") from exc
    else:
        _check(isinstance(req["paths"], list), "Expected an array of subtitle paths")
        paths = [_path(path) for path in req["paths"]]
    for path in paths:
        _check(path.suffix.lower() == ".srt", "Only SRT subtitles can be imported")
        yield path, _read_source(path)


def _number(value):
    _check(value is None or (type(value) is int and 0 <= value <= 99999), "Invalid season or episode number")
    return value


def _language(value):
    name = _label(value, 32).casefold()
    return _CODES.get(name, name)


def _metadata(path, raw, index, override, req):
    stem = path.stem
    match = _EPISODE.search(stem)
    number = re.match(r"^(\d{1,5})(?:[ ._-]|$)", stem)
    detected_season = int(match[1] or match[2]) if match and (match[1] or match[2]) else None
    episode = int(match[3]) if match else int(number[1]) if number else None
    tokens = re.split(r"[\W_]+", stem.casefold())
    detected = next((_CODES[t] for t in reversed(tokens[-3:]) if t in _CODES), None)
    sdh = override.get("sdh", True if "sdh" in tokens else None)
    _check(sdh is None or type(sdh) is bool, "sdh must be a boolean")
    clean = _SUFFIX.sub("", stem)
    title = req.get("title") if req["kind"] == "film" else None
    title = _label(override.get("title", title or clean or stem))
    variant = override.get("variant", "")
    _check(isinstance(variant, str) and len(variant) <= 120 and "\x00" not in variant, "Invalid variant label")
    encoding = override.get("encoding", req.get("encoding"))
    if encoding is not None:
        encoding = _label(encoding, 64)
    action = override.get("action", "import")
    _check(action in ("import", "variant", "reuse", "skip"), "Unknown import action")
    source = _language(override.get("source_language", req.get("source_language", detected or "en")))
    target = _language(override.get("target_language", req.get("target_language", "hu")))
    season = _number(override.get("season", req.get("season", detected_season if detected_season is not None else 1)))
    _check(season is not None, "A season number is required")
    item = dict(index=index, name=path.name, title=title, season=season,
        project_name=title if "title" in override else stem, episode=_number(override.get("episode", episode)),
        source_language=source, target_language=target, detected_source_language=detected, variant=variant.strip(),
        sdh=sdh, encoding=encoding, entry_count=0, sha256=_hash(raw), action=action,
        issues=[], blockers=[], matches=[], destination=[])
    if sdh is None:
        item["issues"].append("unknown_sdh")
    if (detected and detected != source) or ("target_language" in req and _language(req["target_language"]) != target):
        item["issues"].append("language_mismatch")
        if "source_language" not in override and "target_language" not in override:
            item["blockers"].append("language_mismatch")
    if action == "variant" and not item["variant"]:
        item["blockers"].append("missing_variant")
    parsed = None
    try:
        parsed = parse_source(raw, encoding)
        item.update(encoding=parsed.encoding, entry_count=len(parsed.entries))
        # Give the reviewer evidence without silently classifying an unmarked release.
        texts = [re.sub(r"<[^>]*>", "", e.text) for e in parsed.entries]
        item["sdh_evidence"] = {
            "bracketed": sum(bool(re.search(r"\[[^\]]+\]", t)) for t in texts),
            "parenthetical": sum(any(SOUND.search(v) or v.isupper() for v in re.findall(r"\(([^()]+)\)", t)) for t in texts),
            "speakers": sum(bool(speaker_labels(t)) for t in texts),
            "music": sum("♪" in t or "♫" in t for t in texts),
        }
        if parsed.errors:
            item["blockers"].append("invalid_subtitle")
            item["diagnostics"] = parsed.report()["diagnostics"][:5]
    except ProjectError:
        item["blockers"].append("invalid_encoding")
    return item, parsed


def _destination(item, req, override, nodes):
    """Build an explicit path. Only an unambiguous active node may be reused."""
    kind = req["kind"]
    parent = override.get("node_id", req.get("destination_node_id"))
    if parent is not None:
        _check(isinstance(parent, str) and parent in nodes and not nodes[parent]["deleted"],
               "Choose an active library destination", "node_not_found")
        node = nodes[parent]
        item["destination"].append({k: node[k] for k in ("kind", "name", "number", "id")})
        if node["kind"] in ("film", "episode"):
            if node["kind"] == "episode":
                item["episode"] = node["number"]
            return parent
        if node["kind"] == "season":
            item["season"] = node["number"]
        if node["kind"] in ("series", "season"):
            kind = "season"
        elif kind == "single":
            kind = "film"
    elif "node_id" in override or "destination_node_id" in req or kind == "single":
        return None

    scope = nodes[parent]["kind"] if parent else None
    steps = []
    if kind == "season":
        if scope not in ("series", "season"):
            steps.append(("series", req["title"], None))
        if scope != "season":
            steps.append(("season", f"{item['season']}. évad", item["season"]))
        if item["episode"] is None:
            item["blockers"].append("missing_episode")
            return None
        steps.append(("episode", item["title"], item["episode"]))
    else:
        if kind == "collection" and not parent:
            steps.append(("collection", req["title"], None))
        steps.append(("film", item["title"], None))
    existing = True
    for kind, name, number in steps:
        matches = [node for node in nodes.values() if existing and not node["deleted"]
                   and node["kind"] == kind and node["parent_id"] == parent
                   and (node["number"] == number if number is not None else node["name"].casefold() == name.casefold())]
        if len(matches) > 1:
            item["blockers"].append("ambiguous_destination")
            return None
        existing = bool(matches)
        parent = matches[0]["id"] if existing else None
        item["destination"].append(dict(id=parent, kind=kind, name=matches[0]["name"] if existing else name,
                                        number=number))
    return parent


def _state(db):
    if db is None:
        return 0, {}, [], False
    revision = db.execute("SELECT revision FROM library").fetchone()[0]
    projects = [dict(row) for row in db.execute("""SELECT p.project_id, p.name, p.source_sha256, p.source_language,
        p.target_language, l.node_id FROM projects p JOIN placements l USING(project_id)
        WHERE p.project_id NOT IN (SELECT project_id FROM hidden_projects) ORDER BY p.project_id""")]
    return revision, _node_map(db), projects, queue_status(db)["current_project_id"] is not None


def _plan(req, inputs, db):
    _require(req, (), _FIELDS)
    _check(inputs, "No SRT files were selected")
    req = dict(req, kind=req.get("kind", "single"))
    _check(req["kind"] in ("season", "collection", "film", "single"), "Unknown collection kind")
    if req["kind"] in ("season", "collection") or "title" in req:
        req["title"] = _label(req.get("title", "Évad" if req["kind"] == "season" else "Gyűjtemény"))
    _check(type(req.get("queue", True)) is bool, "queue must be a boolean")
    expected = _number(req.get("expected_count"))
    _check(isinstance(req.get("overrides", []), list), "Expected an array of overrides")
    overrides = {}
    for value in req.get("overrides", []):
        _require(value, ("index",), _OVERRIDE)
        idx = value["index"]
        _check(type(idx) is int and 0 <= idx < len(inputs) and idx not in overrides, "Invalid override index")
        overrides[idx] = value
    revision, nodes, projects, active_queue = _state(db)
    items, parsed = [], {}
    for idx, (path, raw) in enumerate(inputs):
        override = overrides.get(idx, {})
        item, parsed[idx] = _metadata(path, raw, idx, override, req)
        dest = _destination(item, req, override, nodes)
        item["node_id"] = dest
        for row in projects:
            same = row["source_sha256"] == item["sha256"]
            placed = dest and row["node_id"] == dest
            if same or placed:
                item["matches"].append(dict(project_id=row["project_id"], name=row["name"], identical=same,
                                            same_pair=_pair(row) == _pair(item)))
                item["issues"].extend(code for code, flag in (("duplicate_content", same),
                                      ("existing_placement", placed), ("language_mismatch", _pair(row) != _pair(item))) if flag)
        if item["action"] == "reuse":
            pid = override.get("project_id")
            _check(pid is None or isinstance(pid, str), "Expected a project ID")
            if not any(m["project_id"] == pid and m["identical"] and m["same_pair"] for m in item["matches"]):
                item["blockers"].append("invalid_reuse")
            else:
                # Browser re-selection may return a different filename. The
                # confirmed project's identity and placement win over guesses.
                existing = next(p for p in projects if p["project_id"] == pid)
                item.update(project_name=existing["name"], node_id=existing["node_id"])
                item["destination"] = [{k: group[k] for k in ("kind", "name", "number", "id")}
                                       for group in reversed(list(_ancestors(nodes, existing["node_id"])))]
                for group in item["destination"]:
                    if group["kind"] in ("season", "episode"):
                        item[group["kind"]] = group["number"]
                item["blockers"] = [c for c in item["blockers"] if c not in ("missing_episode", "ambiguous_destination")]
            item["project_id"] = pid
        elif item["action"] == "import":
            item["blockers"].extend(code for code in ("duplicate_content", "existing_placement") if code in item["issues"])
        items.append(item)
    if req["kind"] == "season":
        items.sort(key=lambda i: (i["season"] or 0, i["episode"] is None, i["episode"] or 0))
    seen_sha, destinations, selected = set(), set(), set()
    for item in items:
        if item["action"] != "skip":
            key = tuple((n["id"], n["kind"], n["number"] if n["number"] is not None else n["name"].casefold())
                        for n in item["destination"])
            if item["sha256"] in seen_sha:
                item["issues"].append("duplicate_content")
                if item["action"] == "import":
                    item["blockers"].append("duplicate_content")
            if key and key in destinations:
                code = "duplicate_number" if key[-1][1] == "episode" else "existing_placement"
                item["issues"].append(code)
                if item["action"] == "import":
                    item["blockers"].append(code)
            seen_sha.add(item["sha256"])
            destinations.add(key)
            if item.get("project_id"):
                if item["project_id"] in selected:
                    item["blockers"].append("duplicate_selection")
                selected.add(item["project_id"])
            if active_queue and req.get("queue", True):
                item["blockers"].append("queue_active")
        item["issues"] = sorted(set(item["issues"] + item["blockers"]))
        item["blockers"] = sorted(set(item["blockers"])) if item["action"] != "skip" else []
    included = [i for i in items if i["action"] != "skip"]
    numbers = {i["episode"] for i in included if i["episode"] is not None}
    gaps = sorted(set(range(1, max(expected or 0, max(numbers, default=0)) + 1)) - numbers)
    plan = dict(revision=revision, items=items, gaps=gaps if req["kind"] == "season" else [],
                ready=bool(included) and not any(i["blockers"] for i in items))
    plan["plan_id"] = _digest([plan, req.get("queue", True), [str(path) for path, _ in inputs]])
    return plan, parsed


class ImportOperations:
    def plan_import(self, request):
        _require(request, (), _FIELDS)
        inputs = list(_inputs(request))
        if not self.store.database.exists():
            return _plan(request, inputs, None)[0]
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN")
            return _plan(request, inputs, db)[0]

    def apply_import(self, request):
        _require(request, ("plan_id",), (*_FIELDS, "request_id"))
        rid = _request_id(request.get("request_id"))
        payload = _digest({**request, "request_id": rid})
        config = {k: v for k, v in request.items() if k in _FIELDS}
        operation = "collection.apply"
        with self.store.connect(create=True) as db:
            prior = _receipt(db, rid, operation, payload)
            if prior and prior["state"] == "completed":
                return {**json.loads(prior["result_json"]), "request_id": rid, "replayed": True}
            inputs = list(_inputs(config))
            sources = _digest([(str(path), _hash(raw)) for path, raw in inputs])
            with db:
                db.execute("BEGIN IMMEDIATE")
                prior = _receipt(db, rid, operation, payload)
                parsed = {}
                if not prior:
                    plan, parsed = _plan(config, inputs, db)
                    _check(plan["plan_id"] == request["plan_id"], "Refresh the changed import preview", "revision_conflict")
                    _check(plan["ready"], "Resolve the preview conflicts before importing", "import_conflict")
                    pending = dict(plan_id=plan["plan_id"], sources=sources, planned=plan["items"], items=[],
                                   project_ids=[], revision=plan["revision"], nodes={},
                                   project_count=db.execute("SELECT COUNT(*) FROM projects").fetchone()[0])
                    db.execute("INSERT INTO requests VALUES (?, ?, ?, 'pending', ?, ?)",
                               (rid, operation, payload, _json(pending), _now()))
            # The journal and each project, its metadata and placement commit
            # together. A concurrent replay can only claim the next whole item.
            while True:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    receipt = _receipt(db, rid, operation, payload)
                    state = json.loads(receipt["result_json"])
                    if receipt["state"] == "completed":
                        return {**state, "request_id": rid, "replayed": True}
                    revision = db.execute("SELECT revision FROM library").fetchone()[0]
                    project_count = db.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
                    _check((sources, revision, project_count) == (state["sources"], state["revision"], state["project_count"]),
                           "The sources or library changed during import. Inspect the receipt and refresh the plan.",
                           "revision_conflict")
                    item = state["planned"][len(state["items"])]
                    idx, action = item["index"], item["action"]
                    pid = None
                    if action == "reuse":
                        pid = item["project_id"]
                    elif action != "skip":
                        path, raw = inputs[idx]
                        source = parsed.get(idx) or parse_source(raw, item["encoding"])
                        _check(not source.errors and source.sha256 == item["sha256"],
                               "Source no longer matches the preview", "revision_conflict")
                        pid = self._insert_project(db, source, path, item["project_name"],
                                                   item["source_language"], item["target_language"])
                        db.execute("INSERT INTO collection_sources VALUES (?,?,?,?)", (pid, item["variant"], item["sdh"], rid))
                        state["project_count"] += 1
                        self._place_import(db, rid, state, item, pid)
                    state["items"].append(dict(index=idx, action=action, project_id=pid))
                    if pid:
                        state["project_ids"].append(pid)
                    done = len(state["items"]) == len(state["planned"])
                    if done:
                        if config.get("queue", True):
                            _library_edit(db, rid, state, "queue", project_ids=state["project_ids"])
                        state = {k: state[k] for k in ("plan_id", "revision", "items", "project_ids")}
                    db.execute("UPDATE requests SET state=?, result_json=? WHERE request_id=?",
                               ("completed" if done else "pending", _json(state), rid))
                if done:
                    return {**state, "request_id": rid, "replayed": bool(prior)}

    @staticmethod
    def _place_import(db, rid, state, item, pid):
        parent = None
        for step in item["destination"]:
            key = _digest([parent, step["kind"], step["number"] if step["number"] is not None
                           else step["name"].casefold()])
            node_id = step["id"] or state["nodes"].get(key)
            if not node_id:
                result = _library_edit(db, rid, state, "create", parent_id=parent, kind=step["kind"],
                                       name=step["name"], number=step["number"])
                node_id = state["nodes"][key] = result["node_id"]
            parent = node_id
        if parent:
            _library_edit(db, rid, state, "project", project_id=pid, expected_project_revision=1, node_id=parent)


def _library_edit(db, rid, state, action, **args):
    result = _LibraryEdit(db, dict(action=action, expected_revision=state["revision"], request_id=rid, **args)).run()
    state["revision"] = result["revision"]
    return result
