"""Checked target exports, selection snapshots and no-clobber delivery."""

from collections import Counter
import io
import json
from pathlib import Path
import re
import uuid
import zipfile

from ..formatting import format_subtitle_texts
from ..srt_format import format_timestamp
from .collection_import import _SUFFIX as SOURCE_SUFFIX, _inputs
from .common import API_VERSION, _atomic_create, _hash, _json, _now, _project, _receipt, _request_id
from .errors import ProjectError
from .library import _check, _node_map, _path
from .queue import _ENTRIES, _FINAL, _selection
from .srt import parse_source
from .translation import _entries, _require


_SUFFIX = {"zip": ".zip", "manifest": ".json", "report": ".txt"}


def _digest(value):
    return _hash(_json(value).encode("utf-8"))


def _ids(request):
    ids = request["project_ids"]
    _check(isinstance(ids, list) and ids and all(isinstance(pid, str) and pid for pid in ids)
           and len(ids) == len(set(ids)), "Select distinct subtitle projects in order")
    return ids


def _filename(item):
    def safe(text, limit):
        return re.sub(r"[^\w-]+", "-", text, flags=re.UNICODE).strip("-_")[:limit]
    title = re.split(r"[/\\]", item["name"])[-1]
    title = SOURCE_SUFFIX.sub("", title) or title
    parts = [safe(title, 55) or "felirat", safe(item["variant"], 24), safe(item["target_language"], 16),
             "SDH" if item["sdh"] else ""]
    return ".".join(part for part in parts if part) + ".srt"


def _location(store, filename):
    # Treat even a restored database as untrusted. Never accept a linked
    # delivery folder, an absolute/relative path, an NT stream or a link.
    _check(re.fullmatch(r"[a-z0-9-]+\.(?:srt|zip|json|txt)", filename), "Unsafe delivery name", "invalid_path")
    file = store.root / "deliveries" / filename
    try:
        _check(file.resolve() == file and not file.is_symlink() and not file.parent.is_symlink(),
               "Delivery directory and files must stay in the workspace", "invalid_path")
    except (OSError, RuntimeError) as exc:
        raise ProjectError("invalid_path", "Cannot resolve the delivery path") from exc
    return file


def _verified(path, sha256):
    try:
        data = path.read_bytes()
    except OSError:
        return None
    return data if _hash(data) == sha256 else None


def _metadata(db, ids):
    from .proofread import configured, proof_state
    config = configured(db)
    nodes = _node_map(db)
    items, placements = [], []
    for pid in ids:
        project = _project(db, pid)
        row = db.execute("""SELECT l.node_id,l.position,c.variant,c.sdh,c.request_id
                            FROM placements l LEFT JOIN collection_sources c USING(project_id)
                            WHERE l.project_id=?""", (pid,)).fetchone()
        item = {key: project[key] for key in ("project_id", "name", "revision", "context_revision", "source_sha256",
                                               "source_language", "target_language", "entry_count")}
        item.update(variant=row["variant"] or "", sdh=None if row["sdh"] is None else bool(row["sdh"]))
        proof = proof_state(db, item, config)
        if proof:
            item["proofreading"] = proof
        item["snapshot"] = _digest(item)
        items.append(item)
        placements.append([row["position"], [(n["id"], n["position"], n["name"], n["number"])
                                             for n in _path(nodes, row["node_id"])]])
    # Selection order belongs to the archive, never to the individual SRT.
    order = [pid for pid in _selection(db).get("project_ids", []) if pid in ids]
    snapshot = items[0]["snapshot"] if len(ids) == 1 else _digest([items, placements, order])
    return items, snapshot


def _check_snapshot(db, ids, expected):
    items, current = _metadata(db, ids)
    _check(current == expected, "The selection or a subtitle changed. Refresh delivery status.",
           "revision_conflict")
    return items


def _export_receipt(db, export_id, item, path, sha256):
    row = db.execute("SELECT operation,state,result_json FROM requests WHERE request_id=?", (export_id,)).fetchone()
    if not row or row["operation"] != "project.export" or row["state"] != "completed":
        return False
    result = json.loads(row["result_json"])
    # Older receipts predate two-row reflow. Their bytes are still verifiable.
    item["layout_version"] = result.get("layout_version", 1)
    return all(result.get(k) == item[k] for k in ("project_id", "revision", "entry_count")) and (
        result.get("variant") == "target" and result.get("sha256") == sha256 and Path(result["path"]).name == path.name)


def _file_status(db, store, item):
    record = db.execute("SELECT * FROM delivery_files WHERE project_id=?", (item["project_id"],)).fetchone()
    if not record:
        return "file_missing"
    if record["revision"] != item["revision"]:
        return "file_stale"
    original = db.execute("SELECT original_source FROM projects WHERE project_id=?", (item["project_id"],)).fetchone()[0]
    if _hash(original) != item["source_sha256"]:
        return "source_integrity_error"
    path = _location(store, record["filename"])
    if not _export_receipt(db, record["export_id"], item, path, record["sha256"]):
        return "receipt_mismatch"
    if _verified(path, record["sha256"]) is None:
        return "file_changed" if path.exists() else "file_missing"
    item.update(file_ready=True, path=str(path), sha256=record["sha256"], export_id=record["export_id"],
                request_id=record["request_id"], filename=_filename(item))
    return None


def _archive_status(db, store, result):
    if result["files"] != result["total"]:
        return
    archive = db.execute("SELECT * FROM delivery_archives WHERE snapshot=?", (result["snapshot"],)).fetchone()
    if not archive:
        return
    paths = {}
    for kind, suffix in _SUFFIX.items():
        path = _location(store, archive["filename"].removesuffix(".zip") + suffix)
        sha = archive["sha256" if kind == "zip" else kind + "_sha256"]
        raw = _verified(path, sha)
        if raw is None:
            return
        if kind == "manifest":
            # A repaired SRT gets a new export receipt even when the bytes
            # match. Do not present an archive with superseded provenance.
            if [i["export_id"] for i in json.loads(raw)["items"]] != [i["export_id"] for i in result["items"]]:
                return
        paths[kind + "_path"] = str(path)
        paths[kind + "_sha256"] = sha
    result.update(**paths, zip_ready=True, zip_request_id=archive["request_id"])


def _audit(db, pid, cache=None):
    from .review import project_report
    quality = project_report(db, pid, limit=5, cache=cache)
    _check(not quality["summary"]["blocking"], "Resolve blocking review findings before delivery", "quality_blocked")
    return quality


def _verify_target(db, item, raw, thresholds=None):
    """Compare the actual file to the final display text and current (possibly corrected) times."""
    entries = _entries(db, item["project_id"])
    formatted = format_subtitle_texts([e["target_text"] for e in entries],
                                      target_line_count=1 if item.get("layout_version") == 1 else None)
    parsed = parse_source(raw)
    expected = [(e["ordinal"], e["source_index"], e["start_ms"], e["end_ms"], text)
                for e, text in zip(entries, formatted)]
    actual = [(e.ordinal, e.source_index, e.start_ms, e.end_ms, e.text) for e in parsed.entries]
    ids_match = all(row["entry_id"] == f"{item['project_id']}:entry:{row['ordinal']:06d}" for row in entries)
    _check(ids_match and not parsed.errors and len(actual) == item["entry_count"] and actual == expected,
           "Exported SRT changed a cue, its timing or formatted text", "delivery_validation_failed")
    if thresholds:
        return _readability(entries, formatted, thresholds)


def _readability(entries, formatted, thresholds):
    """Measure retained visible spaces, ignoring markup and line separators."""
    from .quality import _metrics
    result = {side: dict(cps=0, high_cps=0, long_line=0, extra_lines=0) for side in ("source", "saved", "exported")}
    changes = 0
    for entry, rendered in zip(entries, formatted):
        changes += entry["target_text"] != rendered
        duration = entry["end_ms"] - entry["start_ms"]
        metrics = {}
        for side, text in (("source", entry["source_text"]), ("saved", entry["target_text"]), ("exported", rendered)):
            if text not in metrics:
                metrics[text] = _metrics(text, duration)
            info = metrics[text]
            counts = result[side]
            counts["cps"] += info["cps"] > thresholds["cps"]
            counts["high_cps"] += info["cps"] > thresholds["high_cps"]
            counts["long_line"] += info["max_length"] > thresholds["line_length"]
            counts["extra_lines"] += info["lines"] > thresholds["lines"]
    return dict(**result, changed_by_formatting=changes)


def _make_zip(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, raw in files:
            archive.writestr(zipfile.ZipInfo(name), raw, compress_type=zipfile.ZIP_DEFLATED)
    data = stream.getvalue()
    names = [name for name, _ in files]
    _check(len(set(n.casefold() for n in names)) == len(names)
           and all(re.fullmatch(r"[\w.-]+\.srt", n) and ".." not in n for n in names),
           "Invalid archive member names", "delivery_validation_failed")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        _check(archive.namelist() == names and archive.testzip() is None and
               all(_hash(archive.read(name)) == _hash(raw) for name, raw in files),
               "The ZIP did not pass the directory, CRC or file hash check", "delivery_validation_failed")
    return data


def _counts(db, pid):
    reviews = dict(db.execute("""SELECT t.review_state,count(*) FROM entries e JOIN translations t USING(entry_id)
                                 WHERE e.project_id=? GROUP BY t.review_state""", (pid,)))
    corrections = db.execute("SELECT count(*) FROM corrections WHERE project_id=?", (pid,)).fetchone()[0]
    edits = db.execute("SELECT count(*) FROM changes WHERE project_id=? AND actor='human'", (pid,)).fetchone()[0]
    timing = db.execute("""SELECT count(*) FROM entries WHERE project_id=? AND
                           (start_ms!=original_start_ms OR end_ms!=original_end_ms)""", (pid,)).fetchone()[0]
    return dict(reviewed=reviews, corrections=corrections, manual_changes=edits, changed_timings=timing)


def _summary_item(db, item, filename, quality, readability):
    # Explicitly whitelist fields. Never include full findings, dialogue, raw
    # evidence, source paths, project notes, free-form actor names or credentials.
    fields = ("project_id", "revision", "context_revision", "source_sha256", "sha256", "request_id", "export_id",
              "source_language", "target_language", "sdh", "entry_count")
    result = {key: item[key] for key in fields}
    if "proofreading" in item:
        result["proofreading"] = item["proofreading"]
    result.update(filename=filename, variant=re.sub(r"[^\w-]+", "-", item["variant"])[:24],
                  receipt_state="completed", checks=["archived_bytes", "original_entries", "reviewed_targets",
                                                     "receipt", "sha256", "cue_order", "times", "formatted_text"],
                  quality={key: quality[key] for key in ("summary", "thresholds", "by_code")}, readability=readability,
                  samples=[{k: row[k] for k in ("entry_id", "ordinal", "start_ms", "end_ms", "code", "severity")}
                           for row in quality["items"][:5]], **_counts(db, item["project_id"]))
    return result


def _proof_summary(items):
    proofs = [item["proofreading"] for item in items if item.get("proofreading", {}).get("complete")]
    if not proofs:
        return None
    result = {key: sum(p[key] for p in proofs)
              for key in ("entries", "changes", "parts", "passes", "checked_entries", "reviewed_sections")}
    for key in ("before", "after", "reasons"):
        counts = Counter()
        for proof in proofs:
            counts.update(proof[key])
        result[key] = dict(counts)
    return dict(projects=len(proofs), **result)


def _human_report(manifest):
    lines = ["Feliratok átadási jelentése", "",
             f"{len(manifest['items'])} felirat, {manifest['entry_count']} időzített jelzés.",
             "A források, jóváhagyások, nyugták, időzítések és a tördelt célszövegek ellenőrzése sikerült.",
             "A ZIP fájllistája, CRC-je és az egyes fájlok SHA-256 lenyomata egyezik.",
             f"ZIP SHA-256  {manifest['zip_sha256']}",
             "A felülvizsgálati jelölések a tárolt döntéseket mutatják. Videós ellenőrzést a rendszer nem igazol."]
    proofed = manifest.get("proofreading")
    if proofed:
        lines += [f"Független lektorálás · {proofed['projects']} felirat, {proofed['entries']} jelzés, "
                  f"{proofed['changes']} javítás.",
                  "Azonos tördeléssel, lektorálás előtt és után"]
        for field, name in (("cps", "20 karakter/mp felett"), ("high_cps", "30 karakter/mp felett"),
                            ("long_line", "42 karakternél hosszabb sorral"), ("extra_lines", "Két sornál több")):
            lines.append(f"{name} · {proofed['before'][field]} → {proofed['after'][field]}")
    run = manifest["run"]
    if run:
        lines += [f"Folytatások {run['resumptions']}, jelzett újrapróbálások {run['reported_retries']}, "
                  f"kerülőutak {run['reported_workarounds']}."]
    for item in manifest["items"]:
        quality = item["quality"]["summary"]
        saved, exported = (item["readability"][side] for side in ("saved", "exported"))
        limits = item["quality"]["thresholds"]
        lines += ["", f"{item['filename']} · {item['revision']}. verzió · {item['entry_count']} jelzés",
                  f"Agent által ellenőrzött {item['reviewed'].get('agent_reviewed', 0)}, "
                  f"ember által ellenőrzött {item['reviewed'].get('human_reviewed', 0)}, "
                  f"kézi módosítások {item['manual_changes']}, csoportos javítások {item['corrections']}.",
                  f"Blokkoló hibák {quality['blocking']}, észrevételek {quality['advisory']}, "
                  f"videós minták {quality['video']}, rendezett ügyek {quality['resolved']}.",
                  f"A mentett és a tördelt feliratban {limits['cps']} karakter/másodperc felett "
                  f"{saved['cps']} és {exported['cps']}, {limits['high_cps']} felett "
                  f"{saved['high_cps']} és {exported['high_cps']} jelzés van.",
                  f"A tördelés {item['readability']['changed_by_formatting']} jelzés szövegképét módosította."]
        for sample in item["samples"]:
            lines.append(f"  {format_timestamp(sample['start_ms'])}  {sample['ordinal']}. jelzés · {sample['code']}")
    lines += ["", "A részletes mérési adatok és a nyugták azonosítói a JSON-jegyzékben találhatók."]
    return ("\n".join(lines) + "\n").encode("utf-8")


class DeliveryOperations:
    def delivery_status(self, request):
        _require(request, ("project_ids",), ("progress_only",))
        _check(type(request.get("progress_only", False)) is bool, "progress_only must be a boolean")
        ids = _ids(request)
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN")
            return self._delivery_status(db, ids, request.get("progress_only", False))

    def _delivery_status(self, db, ids, progress_only):
        items, snapshot = _metadata(db, ids)
        quality_cache = {}
        for item in items:
            pid = item["project_id"]
            reviewed = db.execute(f"SELECT count(*) {_ENTRIES} WHERE e.project_id=? AND {_FINAL}", (pid,)).fetchone()[0]
            translated = reviewed == item["entry_count"]
            item.update(translated=translated, target_ready=False, file_ready=False, reason="translation_incomplete")
            if not translated:
                continue
            if not item.get("proofreading", {}).get("complete", True):
                item["reason"] = "proofread_required"
                continue
            item["reason"] = _file_status(db, self.store, item)
            if progress_only:
                item["target_ready"] = True if item["file_ready"] else None
                continue
            try:
                project, _, _ = self._source_data(db, pid)
                self._target_bytes(db, project)
                _audit(db, pid, quality_cache)
                item["target_ready"] = True
            except ProjectError as exc:
                item.update(file_ready=False, reason=exc.code)
        result = dict(project_ids=ids, snapshot=snapshot, items=items, total=len(ids),
                      translated=sum(i["translated"] for i in items), ready=sum(i["target_ready"] is True for i in items),
                      files=sum(i["file_ready"] for i in items), zip_ready=False)
        _archive_status(db, self.store, result)
        return result

    def publish_delivery(self, request):
        _require(request, ("project_ids", "snapshot"), ("kind", "request_id"))
        ids = _ids(request)
        kind = request.get("kind", "zip")
        _check(kind == "zip" or (kind == "file" and len(ids) == 1), "Choose a ZIP or one subtitle file")
        rid = _request_id(request.get("request_id"))
        snapshot = request["snapshot"]
        payload = _digest({**request, "request_id": rid})
        operation = "delivery.publish"
        with self.store.connect(require_version=5) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                prior = _receipt(db, rid, operation, payload)
                status = self._delivery_status(db, ids, True)
                _check(snapshot == status["snapshot"], "Refresh delivery status", "revision_conflict")
                _check(not any(i["reason"] == "proofread_required" for i in status["items"]),
                       "Complete independent review before delivery", "proofread_required")
                if prior and prior["state"] == "completed":
                    saved = json.loads(prior["result_json"])
                    current = status.get("zip_request_id") if kind == "zip" else status["items"][0].get("request_id")
                    original = saved.get("zip_request_id") if kind == "zip" else saved["items"][0].get("request_id")
                    _check(current == original, "Refresh delivery status. The completed output changed.",
                           "export_output_changed")
                    return {**saved, "request_id": rid, "replayed": True}
                incomplete = [i["project_id"] for i in status["items"] if not i["translated"]]
                if incomplete:
                    raise ProjectError("translation_incomplete", "Review the remaining subtitles before delivery",
                                       {"project_ids": incomplete})
                if not prior:
                    pending = dict(project_ids=ids, snapshot=snapshot, kind=kind)
                    if kind == "zip":
                        pending["run"] = self.run_stats(ids)
                    db.execute("INSERT INTO requests VALUES (?, ?, ?, 'pending', ?, ?)",
                               (rid, operation, payload, _json(pending), _now()))
            # Keep expensive rendering outside the final writer transaction.
            # Each child uses a stable request UUID for crash reconciliation.
            result = None
            if kind == "file":
                if not status["items"][0]["file_ready"]:
                    result = self._publish_srt(db, rid, status["items"][0])
            elif not status["zip_ready"]:
                for item in status["items"]:
                    if not item["file_ready"]:
                        child = str(uuid.uuid5(uuid.UUID(rid), item["project_id"]))
                        self.publish_delivery(dict(request_id=child, project_ids=[item["project_id"]],
                                                   snapshot=item["snapshot"], kind="file"))
                result = self._publish_zip(db, rid, ids, snapshot)
            if result is None:
                # The verified file or archive already exists. This request is
                # a separate acknowledgement of the current selection.
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    _check_snapshot(db, ids, snapshot)
                    result = self._finish_delivery(db, rid, ids, kind)
            return {**result, "request_id": rid, "replayed": bool(prior)}

    def _finish_delivery(self, db, rid, ids, kind):
        """Publish the new pointer and its completed receipt in the same commit."""
        result = self._delivery_status(db, ids, True)
        _check(result["files"] == len(ids) and (kind == "file" or result["zip_ready"]),
               "Missing or changed delivery output", "export_output_changed")
        db.execute("UPDATE requests SET state='completed',result_json=? WHERE request_id=?", (_json(result), rid))
        return result

    def _publish_srt(self, db, rid, item):
        pid = item["project_id"]
        with db:
            db.execute("BEGIN")
            _check_snapshot(db, [pid], item["snapshot"])
            _audit(db, pid)
        path = _location(self.store, rid + ".srt")
        export_id = str(uuid.uuid5(uuid.UUID(rid), "target"))
        result = self.export_project(pid, path, variant="target", expected_revision=item["revision"],
                                     request_id=export_id)
        with db:
            db.execute("BEGIN IMMEDIATE")
            _check_snapshot(db, [pid], item["snapshot"])
            _check(result["request_id"] == export_id and _export_receipt(db, export_id, item, path, result["sha256"]),
                   "The target export receipt does not match the selected subtitle", "receipt_mismatch")
            raw = _verified(_location(self.store, path.name), result["sha256"])
            _check(raw is not None, "Missing or changed target file", "export_output_changed")
            _verify_target(db, item, raw)
            db.execute("INSERT OR REPLACE INTO delivery_files VALUES (?,?,?,?,?,?)",
                       (pid, item["revision"], rid, export_id, path.name, result["sha256"]))
            return self._finish_delivery(db, rid, [pid], "file")

    def _publish_zip(self, db, rid, ids, snapshot):
        status = self.delivery_status(dict(project_ids=ids, progress_only=True))
        _check(status["snapshot"] == snapshot, "Refresh delivery status", "revision_conflict")
        _check(status["files"] == len(ids), "Rebuild missing or changed files", "export_output_changed")
        files, summaries = [], []
        with db:
            db.execute("BEGIN")
            _check_snapshot(db, ids, snapshot)
            quality_cache = {}
            pending = db.execute("SELECT result_json FROM requests WHERE request_id=?", (rid,)).fetchone()
            run = json.loads(pending[0]).get("run", {})
            for index, item in enumerate(status["items"], 1):
                pid = item["project_id"]
                self._source_data(db, pid)
                quality = _audit(db, pid, quality_cache)
                data = _verified(_location(self.store, Path(item["path"]).name), item["sha256"])
                _check(data is not None, "A subtitle changed before packaging", "export_output_changed")
                readability = _verify_target(db, item, data, quality["thresholds"])
                name = f"{index:03d}-{item['filename']}"
                files.append((name, data))
                summaries.append(_summary_item(db, item, name, quality, readability))
        archive = _make_zip(files)
        manifest = dict(api_version=API_VERSION, schema_version=db.execute("PRAGMA user_version").fetchone()[0],
                        request_id=rid, snapshot=snapshot, project_ids=ids, items=summaries, zip_sha256=_hash(archive),
                        checks=["selection", "directory", "crc", "member_sha256"], video_verification="not_confirmed",
                        entry_count=sum(i["entry_count"] for i in summaries), run=run)
        if proof := _proof_summary(summaries):
            manifest["proofreading"] = proof
        report = _human_report(manifest)
        machine = json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
        with db:
            db.execute("BEGIN IMMEDIATE")
            _check_snapshot(db, ids, snapshot)
            live = self._delivery_status(db, ids, True)
            _check([i.get("export_id") for i in live["items"]] == [i["export_id"] for i in summaries],
                   "Refresh the changed target exports before packaging", "export_output_changed")
            if live["zip_ready"]:
                return
            # A crash can leave complete but unregistered artifacts. Only
            # reconcile exact bytes for this UUID, never overwrite a file.
            for suffix, data in ((".json", machine), (".txt", report), (".zip", archive)):
                path = _location(self.store, rid + suffix)
                if not path.exists():
                    _atomic_create(path, data)
                _check(_verified(path, _hash(data)) is not None,
                       "Published delivery differs from the verified bytes", "export_output_changed")
            db.execute("INSERT OR REPLACE INTO delivery_archives VALUES (?,?,?,?,?,?,?)",
                       (snapshot, _json(ids), rid, rid + ".zip", _hash(archive), _hash(machine), _hash(report)))
            return self._finish_delivery(db, rid, ids, "zip")

    def verify_workflow(self, request):
        """Reopen the completed package and verify its current source and delivery records."""
        _require(request, (), ("run_id", "folder"))
        state = self.workflow_status({k: v for k, v in request.items() if k == "run_id"})
        _check(state.get("zip_ready"), "Finish or rebuild the package first", "delivery_incomplete")
        ids = state["project_ids"]
        external = None
        if "folder" in request:
            external = Counter(_hash(raw) for _, raw in _inputs(dict(folder=request["folder"])))
        counts, findings, decisions = Counter(), Counter(), Counter()
        measurements = {side: Counter() for side in ("source", "saved", "exported")}
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN")
            row = db.execute("SELECT run_id,selected_json FROM workflows WHERE active=1").fetchone()
            _check(row and row[0] == state["run_id"] and json.loads(row[1]) == ids,
                   "The active selection changed", "workflow_changed")
            live = self._delivery_status(db, ids, True)
            _check(live["zip_ready"] and live["zip_request_id"] == state["zip_request_id"],
                   "The published download changed", "export_output_changed")
            raw = _verified(Path(live["zip_path"]), live["zip_sha256"])
            data = _verified(Path(live["manifest_path"]), live["manifest_sha256"])
            _check(raw and data, "Delivery changed during verification", "export_output_changed")
            manifest = json.loads(data)
            _check(manifest["project_ids"] == ids and manifest["zip_sha256"] == _hash(raw)
                   and manifest["request_id"] == live["zip_request_id"]
                   and [i["project_id"] for i in manifest["items"]] == ids,
                   "Unexpected manifest contents", "delivery_validation_failed")
            if external is not None:
                _check(external == Counter(i["source_sha256"] for i in live["items"]),
                       "The folder must contain exactly the imported original files", "source_changed")
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                names = [item["filename"] for item in manifest["items"]]
                _check(archive.namelist() == names and len(names) == len(set(names)) and archive.testzip() is None,
                       "ZIP content or CRC mismatch", "delivery_validation_failed")
                cache = {}
                for item, saved in zip(live["items"], manifest["items"]):
                    pid = item["project_id"]
                    self._source_data(db, pid)
                    target = archive.read(saved["filename"])
                    _check(_hash(target) == saved["sha256"] == item["sha256"] and saved["revision"] == item["revision"],
                           "ZIP member or revision mismatch", "delivery_validation_failed")
                    quality = _audit(db, pid, cache)
                    actual = _verify_target(db, item, target, quality["thresholds"])
                    if "proofreading" in item:
                        _check(saved.get("proofreading") == item["proofreading"]
                               and item["proofreading"]["entries"] == item["entry_count"]
                               and item["proofreading"]["after"] == actual["exported"],
                               "Independent review no longer matches this export", "delivery_validation_failed")
                    for side in measurements:
                        measurements[side].update(actual[side])
                    counts["changed_by_formatting"] += actual["changed_by_formatting"]
                    counts["entries"] += item["entry_count"]
                    counts["changed_timings"] += saved["changed_timings"]
                    counts["manual_changes"] += saved["manual_changes"]
                    counts["corrections"] += saved["corrections"]
                    findings.update(quality["summary"])
                    decisions.update(saved["reviewed"])
                    unique, total = db.execute("""SELECT count(DISTINCT e.entry_id), count(t.entry_id)
                        FROM entries e LEFT JOIN translations t USING(entry_id) WHERE e.project_id=?""", (pid,)).fetchone()
                    _check(unique == total == item["entry_count"], "Cue identity mismatch", "delivery_validation_failed")
                    counts["distinct_ids"] += unique
            _check(counts["entries"] == manifest["entry_count"], "Unexpected cue count", "delivery_validation_failed")
            proof = _proof_summary(live["items"])
            _check(proof == manifest.get("proofreading"), "Review summary mismatch", "delivery_validation_failed")
            return dict(run_id=state["run_id"], project_ids=ids, files=len(ids), original_folder_verified=external is not None,
                        zip_path=live["zip_path"], manifest_path=live["manifest_path"], report_path=live["report_path"],
                        zip_sha256=live["zip_sha256"], verified=True, findings=dict(findings), reviews=dict(decisions),
                        counts=dict(counts), readability=measurements, run=manifest["run"], video_verification="not_confirmed",
                        **({"proofreading": proof} if proof else {}))

    def delivery_download(self, request, *, receipt_id=None):
        _require(request, ("kind", "project_ids", "snapshot"))
        ids = _ids(request)
        kind = request["kind"]
        _check(kind in ("zip", "manifest", "report") or (kind == "file" and len(ids) == 1), "Unknown download type")
        with self.store.connect(require_version=5) as db, db:
            db.execute("BEGIN IMMEDIATE")
            _check_snapshot(db, ids, request["snapshot"])
            result = self._delivery_status(db, ids, True)
            if kind == "file":
                item = result["items"][0]
                _check(item["file_ready"], "Rebuild the missing or changed subtitle", "export_output_changed")
                path, sha, name = item["path"], item["sha256"], "01-" + item["filename"]
            else:
                _check(result["zip_ready"], "Rebuild the missing or changed archive", "export_output_changed")
                path, sha, name = result[kind + "_path"], result[kind + "_sha256"], "feliratok" + _SUFFIX[kind]
            current_id = item["request_id"] if kind == "file" else result["zip_request_id"]
            _check(receipt_id is None or receipt_id == current_id,
                   "The requested download is no longer current", "export_output_changed")
            data = _verified(_location(self.store, Path(path).name), sha)
            _check(data is not None, "Delivery changed during download", "export_output_changed")
            return name, data
