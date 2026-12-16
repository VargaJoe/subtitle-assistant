"""Local request evidence and consistent, non-destructive workspace snapshots."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile

from .common import _atomic_create, _hash, _json, _request_id
from .errors import ProjectError
from .store import APPLICATION_ID, SCHEMA_VERSION, WorkspaceStore


def _journal_path(root, key):
    path = Path(root).expanduser().resolve() / "requests" / (_request_id(key) + ".json")
    if path.resolve() != path:
        raise ProjectError("invalid_storage_path", "Request journal cannot follow links")
    return path


def remember(workspace, operation, arguments):
    """Persist the exact operation, never the HTTP headers or workspace token."""
    key = _request_id(arguments.get("request_id"))
    path = _journal_path(workspace, key)
    body = _json({"operation": operation, "arguments": {**arguments, "request_id": key}}).encode()
    if not path.exists():
        try:
            _atomic_create(path, body)
        except ProjectError as exc:
            if exc.code != "output_exists":
                raise
    if path.read_bytes() != body:
        raise ProjectError("request_id_conflict", "This UUID already identifies another request")
    return key


def reconcile(service, key):
    """Read-only. A missing receipt never authorizes generating a replacement ID."""
    key = _request_id(key)
    path = _journal_path(service.store.root, key)
    saved = None
    if path.is_file():
        try:
            saved = json.loads(path.read_bytes())
            if saved["arguments"]["request_id"] != key:
                raise ValueError
        except (KeyError, TypeError, ValueError) as exc:
            raise ProjectError("journal_integrity_error", "Invalid saved operation") from exc
    try:
        result = service.receipt(key)
    except ProjectError as exc:
        if not saved or exc.code not in ("workspace_not_found", "request_not_found"):
            raise
        return {"request_id": key, "operation": saved["operation"], "state": "unconfirmed",
                "saved_request": str(path), "next": "verify_workspace_and_original_request"}
    if saved and saved["operation"] != result["operation"]:
        raise ProjectError("request_id_conflict", "Receipt and journal operation differ")
    if saved:
        result["saved_request"] = str(path)
    result["next"] = "done" if result["state"] == "completed" else "inspect_pending"
    if result["operation"] == "delivery.publish" and result["state"] == "completed":
        old = result["result"]
        current = service.delivery_status(dict(project_ids=old["project_ids"], progress_only=True))
        result["file_verified"] = (current["snapshot"] == old["snapshot"] and
            current["files"] == current["total"] and
            [item.get("export_id") for item in old["items"]] == [item.get("export_id") for item in current["items"]]
            and (not old["zip_ready"] or current.get("zip_request_id") == old.get("zip_request_id")))
        if not result["file_verified"]:
            result["next"] = "delivery.status"
    if result["operation"] == "workflow.resume":
        result["next"] = "workflow.status"
    if result["operation"] == "project.export":
        output = Path(result["result"]["path"])
        matches = output.is_file() and _hash(output.read_bytes()) == result["result"]["sha256"]
        result["file_verified"] = matches
        if result["state"] == "completed" and not matches:
            result["next"] = "publish_new_file"
        elif result["state"] == "pending" and matches:
            result["next"] = "reconcile_same_export_id"
    return result


def _verify(connection):
    if (connection.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID
            or connection.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION
            or connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
            or connection.execute("PRAGMA foreign_key_check").fetchone() is not None):
        raise ProjectError("backup_integrity_error", "Invalid workspace snapshot or version")
    count = 0
    for digest, source in connection.execute("SELECT source_sha256, original_source FROM projects"):
        if _hash(source) != digest:
            raise ProjectError("backup_integrity_error", "Archived source does not match its checksum")
        count += 1
    return count


def backup_workspace(workspace, destination):
    """SQLite's online backup includes committed WAL data, without instance files."""
    store = WorkspaceStore(workspace)
    path = Path(destination).expanduser().resolve()
    if path.exists():
        raise ProjectError("output_exists", "Choose a new backup path")
    try:
        with store.connect(require_version=SCHEMA_VERSION) as source, tempfile.TemporaryDirectory() as tmp:
            snapshot = Path(tmp) / "snapshot.sqlite3"
            with closing(sqlite3.connect(snapshot)) as target:
                source.backup(target)
                target.execute("PRAGMA journal_mode=DELETE")
                count = _verify(target)
            raw = snapshot.read_bytes()
            _atomic_create(path, raw)
    except sqlite3.Error as exc:
        raise ProjectError("backup_integrity_error", "Cannot verify backup") from exc
    return {"path": str(path), "projects": count, "sha256": _hash(raw), "schema_version": SCHEMA_VERSION}


def restore_workspace(workspace, source, expected_sha256):
    store = WorkspaceStore(workspace)
    if store.root.exists() and (not store.root.is_dir() or any(store.root.iterdir())):
        raise ProjectError("output_exists", "Restore requires a new or empty workspace")
    path = Path(source).expanduser().resolve()
    raw = path.read_bytes()
    if not raw or _hash(raw) != expected_sha256:
        raise ProjectError("backup_integrity_error", "Backup checksum mismatch")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            snapshot = Path(tmp) / "restore.sqlite3"
            snapshot.write_bytes(raw)
            with closing(sqlite3.connect(snapshot.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                count = _verify(db)
        _atomic_create(store.database, raw)
    except sqlite3.Error as exc:
        raise ProjectError("backup_integrity_error", "Invalid SQLite snapshot") from exc
    return {"workspace": str(store.root), "projects": count, "sha256": expected_sha256,
            "schema_version": SCHEMA_VERSION, "recheck_deliveries": True}
