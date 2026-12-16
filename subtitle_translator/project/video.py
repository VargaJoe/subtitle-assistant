"""Opt-in project video references, local frame evidence and paired assessments."""

import base64
import json
from pathlib import Path
import re

from . import media
from .common import _atomic_create, _hash, _json, _project, _receipt, _request_id
from .context import _units
from .errors import ProjectError
from .story import coverage, load_records, save_delta, validate_record
from .translation import _actor, _advance, _entries, _require, _revision

OUTCOMES = ("helpful", "misleading", "unnecessary", "inconclusive")
SELECTORS = ("time_ms", "entry_id", "scene_id")


def _digest(data):
    return _hash(_json(data).encode())


def _local(root, directory, key):
    if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{64}", key):
        raise ProjectError("invalid_request", "Expected a SHA-256 identifier")
    path = root / "video" / directory / (key + ".json")
    if path.resolve() != path:
        raise ProjectError("invalid_storage_path", "Video storage cannot follow links")
    return path


def _publish(path, data):
    raw = _json(data).encode()
    try:
        _atomic_create(path, raw)
    except ProjectError as exc:
        if exc.code != "output_exists" or path.read_bytes() != raw:
            raise


def _events(db, pid, operation):
    # These immutable receipts are also the audit trail in a schema-5 backup.
    rows = db.execute("SELECT result_json FROM requests WHERE operation=? AND state='completed' ORDER BY rowid DESC",
                      (operation,))
    for row in rows:
        result = json.loads(row[0])
        if result["project_id"] == pid:
            yield result


def _link(db, pid):
    return next(_events(db, pid, "video.link"), {"linked": False})


def _source(root, link):
    if not link["linked"]:
        raise ProjectError("video_unavailable", "Link a local video first")
    try:
        ref = json.loads(_local(root, "links", link["reference_id"]).read_bytes())
        if _digest(ref) != link["reference_id"]:
            raise ValueError
        path = Path(ref["path"])
        if media.signature(path) != ref["signature"]:
            raise ValueError
        return path
    except (OSError, KeyError, ValueError) as exc:
        raise ProjectError("video_unavailable", "Relink the missing or changed video") from exc


def _select(db, pid, request):
    keys = [k for k in SELECTORS if k in request]
    if len(keys) != 1:
        raise ProjectError("invalid_request", "Select one timestamp, cue or saved scene")
    key, value = keys[0], request[keys[0]]
    entries = _entries(db, pid)
    if key == "time_ms":
        if type(value) is not int or value < 0:
            raise ProjectError("invalid_request", "Use a nonnegative subtitle time in milliseconds")
        selected = [e for e in entries if e["start_ms"] <= value < e["end_ms"]]
        if len(selected) != 1:
            return dict(project_id=pid, time_ms=value)
    elif key == "entry_id":
        selected = [e for e in entries if e["entry_id"] == value]
    else:
        scene = load_records(db, pid).get(value) if isinstance(value, str) else None
        if not scene or scene["kind"] != "scene" or scene.get("needs_review"):
            raise ProjectError("invalid_request", "Select a current saved scene in this project")
        selected = entries[scene["start"] - 1:scene["end"]]
    if not selected:
        raise ProjectError("invalid_request", "Select an entry from this project")
    first, last = selected[0], selected[-1]
    time = value if key == "time_ms" else (first["start_ms"] + last["end_ms"]) // 2
    anchor = [[e[k] for k in ("entry_id", "source_revision", "timing_revision")] for e in selected]
    selection = dict(project_id=pid, time_ms=time, start=first["ordinal"], end=last["ordinal"],
                     anchor=_digest(anchor))
    if key == "scene_id":
        selection.update(scene_id=value, scene_version=scene["version"])
    else:
        selection.update(entry_id=first["entry_id"])
    return selection


def _at(link, time):
    if not link["linked"]:
        raise ProjectError("video_unavailable", "Link a local video first")
    at = time + link["offset_ms"]
    if not 0 <= at < link["duration_ms"]:
        raise ProjectError("video_out_of_range", "Subtitle time plus offset is outside this video")
    return at


def _cached(root, pid, frame_id):
    path = _local(root, "frames", frame_id)
    try:
        if path.stat().st_size > 12 * 1024 * 1024:
            raise ValueError
        data = json.loads(path.read_bytes())
        frame = data["frame"]
        manifest = {k: v for k, v in frame.items() if k != "frame_id"}
        if (frame["project_id"] != pid or frame["frame_id"] != frame_id or _digest(manifest) != frame_id
                or _hash(base64.b64decode(data["image_base64"], validate=True)) != frame["sha256"]):
            raise ValueError
        return data
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ProjectError("frame_unavailable", "Frame is missing or damaged; check the local cache") from exc


def _invalidate(db, project, actor):
    records = load_records(db, project["project_id"])
    delta = {k: dict(r, needs_review=True, version=project["context_revision"] + 1)
             for k, r in records.items() if "frame" in r and not r.get("needs_review")}
    if delta:
        affected = coverage(records, _units(db, project["project_id"]))
        save_delta(db, project, actor, delta, {n for k in delta for n in affected[k]})


class VideoOperations:
    def video_status(self, request):
        _require(request, ("project_id",))
        pid = request["project_id"]
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN")
            project = _project(db, pid)
            link = _link(db, pid)
            comparisons = [r["comparison"] for r in _events(db, pid, "video.observe")]
        try:
            _source(self.store.root, link)
            available = True
        except ProjectError:
            available = False
        return dict(project_id=pid, revision=project["revision"], linked=link["linked"],
                    video_id=link.get("video_id"), duration_ms=link.get("duration_ms"),
                    offset_ms=link.get("offset_ms", 0), available=available, ffmpeg=media.installed(),
                    comparisons=comparisons, counts={k: sum(c["outcome"] == k for c in comparisons)
                                                    for k in OUTCOMES})

    def video_link(self, request):
        _require(request, ("project_id", "expected_project_revision"),
                 ("request_id", "actor", "path", "offset_ms", "detach"))
        pid = request["project_id"]
        actor = _actor(request.get("actor", "human"))
        root = self.store.root
        binding = {}
        if "detach" in request:
            if request["detach"] is not True or "path" in request or "offset_ms" in request:
                raise ProjectError("invalid_request", "Detach without a path or offset")
        else:
            offset = request.get("offset_ms")
            if type(offset) is not int or abs(offset) > 86400000:
                raise ProjectError("invalid_request", "Expected a signed offset of at most 24 hours")
            if "path" in request:
                raw = request["path"]
                if not isinstance(raw, str) or not raw.strip() or "\0" in raw or raw.startswith(("//", "\\\\")):
                    raise ProjectError("invalid_path", "Choose a local video")
                path = Path(raw).expanduser().resolve()
                # Check retries before touching a possibly moved multi-GB movie.
                # _mutate repeats both guards inside the writer transaction.
                request = dict(request, request_id=_request_id(request.get("request_id")))
                with self.store.connect(require_version=5) as db:
                    prior = _receipt(db, request["request_id"], "video.link", _digest(request))
                    if prior:
                        return dict(json.loads(prior["result_json"]), request_id=request["request_id"], replayed=True)
                    _revision(_project(db, pid), request["expected_project_revision"])
                binding = media.inspect_video(path)
                reference = dict(path=str(path), signature=binding.pop("signature"))
                binding["reference_id"] = _digest(reference)
                _publish(_local(root, "links", binding["reference_id"]), reference)

        def action(db, req):
            project = _project(db, pid)
            _revision(project, req["expected_project_revision"])
            old = _link(db, pid)
            if "detach" in req:
                new = {"linked": False}
            else:
                new = dict(binding or old, linked=True, offset_ms=offset)
                if not binding and not old["linked"]:
                    raise ProjectError("video_unavailable", "Link a video before adjusting timing")
                _source(root, new)
            if any(old.get(k) != new.get(k) for k in ("video_id", "offset_ms")):
                _invalidate(db, project, actor)
            return dict(new, project_id=pid, revision=_advance(db, pid), actor=actor)

        return self._mutate("video.link", request, action)

    def video_frame(self, request):
        _require(request, ("project_id",), (*SELECTORS, "frame_id"))
        pid = request["project_id"]
        root = self.store.root
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN")
            revision = _project(db, pid)["revision"]
            link = _link(db, pid)
            if "frame_id" in request:
                _require(request, ("project_id", "frame_id"))
                data = _cached(root, pid, request["frame_id"])
                if link.get("video_id") != data["frame"]["video_id"]:
                    raise ProjectError("frame_stale", "Relink the matching video to inspect this frame")
                return dict(data, revision=revision, cached=True)
            selected = _select(db, pid, request)
        at = _at(link, selected["time_ms"])
        path = _source(root, link)
        selector = dict(selected, video_id=link["video_id"], video_ms=at, offset_ms=link["offset_ms"])
        # A query locates an immutable manifest. A citation binds the decoded
        # bytes and actual PTS as well as the requested time and movie.
        index = _local(root, "queries", _digest(selector))
        if index.exists():
            try:
                frame_id = json.loads(index.read_bytes())
            except ValueError as exc:
                raise ProjectError("frame_unavailable", "Damaged frame index") from exc
            data = _cached(root, pid, frame_id)
            if any(data["frame"].get(k) != v for k, v in selector.items()):
                raise ProjectError("frame_unavailable", "Frame does not match the requested timing")
            return dict(data, revision=revision, cached=True)
        raw, pts = media.decode(path, at)
        _source(root, link)
        frame = dict(selector, sha256=_hash(raw), pts_ms=pts)
        frame["frame_id"] = _digest(frame)
        data = dict(frame=frame, image_base64=base64.b64encode(raw).decode("ascii"))
        _publish(_local(root, "frames", frame["frame_id"]), data)
        _publish(index, frame["frame_id"])
        return dict(data, revision=revision, cached=False)

    def video_clip(self, request):
        _require(request, ("project_id", "entry_id"))
        pid = request["project_id"]
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN")
            revision = _project(db, pid)["revision"]
            link = _link(db, pid)
            entry = next((e for e in _entries(db, pid) if e["entry_id"] == request["entry_id"]), None)
            if not entry:
                raise ProjectError("invalid_request", "Unknown project cue")
        at = _at(link, entry["start_ms"])
        length = min(8000, link["duration_ms"] - at, entry["end_ms"] - entry["start_ms"] + 500)
        path = _source(self.store.root, link)
        raw, _ = media.decode(path, at, length)
        _source(self.store.root, link)
        return dict(revision=revision, video_ms=at, duration_ms=length,
                    video_base64=base64.b64encode(raw).decode("ascii"))

    def video_observe(self, request):
        def action(db, req):
            fields = ("question", "baseline", "observation", "answer")
            _require(req, ("project_id", "request_id", "expected_project_revision", "frame_id",
                           "outcome", *fields), ("actor",))
            pid = req["project_id"]
            project = _project(db, pid)
            _revision(project, req["expected_project_revision"])
            actor = _actor(req.get("actor", "human"))
            if req["outcome"] not in OUTCOMES or any(
                    not isinstance(req[k], str) or not req[k].strip() or "\0" in req[k] or len(req[k]) > 2000
                    for k in fields):
                raise ProjectError("invalid_request", "Give both readings, the question, observation and outcome")
            frame = _cached(self.store.root, pid, req["frame_id"])["frame"]
            link = _link(db, pid)
            _source(self.store.root, link)
            if ("start" not in frame or frame["video_id"] != link["video_id"]
                    or frame["offset_ms"] != link["offset_ms"]):
                raise ProjectError("frame_stale", "Select a current, time-aligned cue or scene")
            selection = {"scene_id": frame["scene_id"]} if "scene_id" in frame else {"entry_id": frame["entry_id"]}
            current = _select(db, pid, selection)
            if frame["anchor"] != current["anchor"] or frame.get("scene_version") != current.get("scene_version"):
                raise ProjectError("frame_stale", "Source, timing or scene has changed")
            comparison = dict(frame=frame, actor=actor, outcome=req["outcome"], record_id=None,
                              **{k: req[k] for k in fields})
            revision = project["revision"]
            if req["outcome"] == "helpful":
                records = load_records(db, pid)
                units = _units(db, pid)
                ids = {i for unit in units for i in unit["entry_ids"]}
                raw = dict(kind="story", scope="scene", origin="observation", speaker="unknown",
                           addressee="unknown", key="Frame " + req["request_id"],
                           value=req["observation"], source="video:" + frame["frame_id"],
                           start=frame["start"], end=frame["end"],
                           evidence_ids=[frame["entry_id"]] if "entry_id" in frame else [])
                record = validate_record(raw, project, ids, records, actor)
                record["frame"] = frame
                key = record["id"]
                affected = coverage({key: record}, units)[key]
                save_delta(db, project, actor, {key: record}, affected)
                comparison["record_id"] = key
                revision = _advance(db, pid)
            return dict(project_id=pid, revision=revision, comparison=comparison)

        return self._mutate("video.observe", request, action)
