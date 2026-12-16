"""Persistent project selection, evaluated inside the caller's workspace transaction."""

import json

from .common import _json, _project
from .errors import ProjectError


# SQL equivalent of translation._final for library-wide counts. Context changes
# only invalidate the entries covered by their impact, not an entire episode.
_FINAL = """t.state IN ('translated', 'intentionally_preserved')
            AND t.review_state IN ('agent_reviewed', 'human_reviewed')
            AND t.source_revision=e.source_revision AND t.timing_revision=e.timing_revision
            AND t.context_revision>=COALESCE(c.required_version, 0)"""
_ENTRIES = """FROM entries e LEFT JOIN translations t ON t.entry_id=e.entry_id
              LEFT JOIN context_impacts c ON c.entry_id=e.entry_id"""
_HELD = {"failed": "failed", "cancelled": "blocked", "paused": "paused", "pause_requested": "paused"}


def progress(connection):
    """Count current, reviewed targets without loading subtitle text."""
    return dict(connection.execute(
        f"""SELECT e.project_id, count(CASE WHEN {_FINAL} THEN 1 END)
            {_ENTRIES} GROUP BY e.project_id"""))


def _selection(connection):
    return json.loads(connection.execute("SELECT queue_json FROM library WHERE id=1").fetchone()[0])


def _save(connection, selection):
    connection.execute("UPDATE library SET queue_json=? WHERE id=1", (_json(selection),))


def _review_needed(connection, project_id):
    # Only proposals and stale context can disqualify an entire unit based on
    # another entry. In those cases ask the actual batch selector to judge.
    if connection.execute(
            """SELECT 1 FROM proposals WHERE project_id=? AND state='pending'
               UNION ALL SELECT 1 FROM entries e JOIN context_impacts c ON c.entry_id=e.entry_id
               JOIN translations t ON t.entry_id=e.entry_id
               WHERE e.project_id=? AND t.context_revision<c.required_version LIMIT 1""",
            (project_id, project_id)).fetchone():
        from .translation import ordinary_work_pending
        return not ordinary_work_pending(connection, project_id)
    return connection.execute(
        f"""SELECT 1 {_ENTRIES} WHERE e.project_id=? AND (t.entry_id IS NULL
            OR (NOT ({_FINAL}) AND t.protected=0)) LIMIT 1""", (project_id,)).fetchone() is None


def _pending(connection, selection, counts=None):
    """Yield unfinished projects in selection order, including explicit job holds."""
    ids = selection.get("project_ids", [])
    if not ids:
        return
    placeholders = ",".join("?" for _ in ids)
    jobs = {pid: (state, batch) for pid, state, batch in connection.execute(
        f"SELECT project_id, state, batch_id FROM jobs WHERE project_id IN ({placeholders})", ids)}
    if counts is not None:
        totals = dict(connection.execute(
            f"SELECT project_id, count(*) FROM entries WHERE project_id IN ({placeholders}) GROUP BY project_id", ids))
    for pid in ids:
        job, batch_id = jobs.get(pid, (None, None))
        if job not in _HELD:
            if counts is not None:
                if counts[pid] == totals[pid]:
                    continue
            elif connection.execute(
                    f"""SELECT 1 {_ENTRIES} WHERE e.project_id=?
                        AND (t.entry_id IS NULL OR NOT ({_FINAL})) LIMIT 1""", (pid,)).fetchone() is None:
                continue
        state = "paused" if selection.get("paused") else _HELD.get(job, "running")
        yield pid, state, batch_id


def _proof_pending(connection, selection):
    ids = selection.get("project_ids")
    if not ids or connection.execute("PRAGMA user_version").fetchone()[0] < 5:
        return False
    from .proofread import configured, proof_state
    config = configured(connection)
    return bool(config and config[1] == ids and
                any(not proof_state(connection, _project(connection, pid), config)["complete"] for pid in ids))


def queue_status(connection, counts=None):
    selection = _selection(connection)
    ids = selection.get("project_ids", [])
    pending = list(_pending(connection, selection, counts))
    current, state, batch = pending[0] if pending else (None, "completed" if ids else "idle", None)
    if state == "running" and not batch and _review_needed(connection, current):
        state = "blocked"
    result = {"project_ids": ids, "current_project_id": current, "completed": len(ids) - len(pending), "state": state}
    if not current and _proof_pending(connection, selection):
        result.update(proofread_pending=True, proofread_paused=bool(selection.get("paused")))
    return result


def queue_edit(connection, req):
    action = req["action"]
    fields = {"request_id", "action", "expected_revision"}
    if action == "queue":
        fields.add("project_ids")
    if set(req) != fields or action not in ("queue", "pause", "resume", "stop"):
        raise ProjectError("invalid_request", "Missing or unsupported queue fields")
    if action == "stop":
        _save(connection, {})
        return
    selection = _selection(connection)
    current = next(_pending(connection, selection), None)
    if action == "queue":
        ids = req["project_ids"]
        if (not isinstance(ids, list) or not ids or any(not isinstance(i, str) or not i.strip() for i in ids)
                or len(set(ids)) != len(ids)):
            raise ProjectError("invalid_request", "Select an ordered, nonempty list of distinct project IDs")
        if current or _proof_pending(connection, selection):
            raise ProjectError("queue_active", "Stop the current queue before replacing it")
        for pid in ids:
            _project(connection, pid)
        selection = {"project_ids": ids}
    elif current is None and _proof_pending(connection, selection):
        selection["paused"] = action == "pause"
    elif current is None:
        raise ProjectError("queue_inactive", "There is no unfinished project in the queue")
    elif action == "pause":
        selection["paused"] = True
    else:
        selection["paused"] = False
        # Retain any prepared batch and its revision. A cancelled job requires
        # an explicit job resume, and a queue pause never cancels a batch.
        connection.execute(
            """UPDATE jobs SET state='pending', phase='waiting'
               WHERE project_id=? AND state IN ('failed', 'pause_requested', 'paused')""", (current[0],))
    _save(connection, selection)


def queue_guard(connection, project_id):
    """Check both preparation and submission, including pre-existing batches."""
    selection = _selection(connection)
    if project_id not in selection.get("project_ids", []):
        return
    # Stop at the first unfinished entry, without scanning later episodes.
    current = next(_pending(connection, selection), None)
    if current is None:
        return
    pid, state, _ = current
    if project_id != pid:
        raise ProjectError("queue_not_current", "Finish the current project first",
                           {"current_project_id": pid})
    # Review-only projects can still prepare and submit targeted proposals.
    if state != "running":
        message = "Resume the cancelled project job" if state == "blocked" else "Resume the queue first"
        raise ProjectError("queue_not_running", message, {"state": state})


def queue_trash_guard(connection, project_ids):
    """Protect selected projects, including descendants of a trashed folder."""
    selection = _selection(connection)
    if set(project_ids).isdisjoint(selection.get("project_ids", [])):
        return
    if any(_pending(connection, selection)) or _proof_pending(connection, selection):
        raise ProjectError("queue_active", "Stop the queue before trashing a selected project")
    _save(connection, {})
