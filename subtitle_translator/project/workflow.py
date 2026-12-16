"""Persistent agent workflow. The queue is the authority for project ordering."""

from collections import Counter
import json
import time
import uuid

from . import packets
from .common import _json, _now, _project, _request_id
from .context import _units
from .errors import ProjectError
from .library import _LibraryEdit, _check, _node_map, _path
from .queue import progress, queue_status
from .story import load_records
from .translation import _actor, _require, job_info


def _step(db, req, run, pid, operation, **stats):
    db.execute("INSERT INTO workflow_steps VALUES(?,?,?,?,?,?)",
               (req["request_id"], run, pid, operation, _json(stats), _now()))


class WorkflowOperations:
    def run_stats(self, project_ids):
        """Return aggregate counters only, even when called by a delivery publisher."""
        with self.store.connect(require_version=5) as db:
            row = db.execute("SELECT run_id FROM workflows WHERE selected_json=? ORDER BY rowid DESC LIMIT 1",
                             (_json(project_ids),)).fetchone()
            if not row:
                return {}
            operations, metrics = Counter(), Counter()
            for op, raw in db.execute("SELECT operation, stats_json FROM workflow_steps WHERE run_id=?", (row[0],)):
                operations[op] += 1
                metrics.update({k: v for k, v in json.loads(raw).items() if type(v) is int and
                                k not in ("base_revision", "verified_revision", "part", "parts")})
            return {"run_id": row[0], "operations": dict(operations), "metrics": dict(metrics),
                    "resumptions": operations["resume"], "reported_workarounds": metrics["workarounds"],
                    "reported_retries": metrics["retries"]}


    def start_workflow(self, request):
        _require(request, (), ("request_id", "source", "project_ids", "parts", "rules", "actor", "proofread"))
        _check(type(request.get("proofread", False)) is bool, "Use a boolean proofreading flag")
        _check(not ("source" in request and "project_ids" in request), "Choose a source or a selection")
        rid = _request_id(request.get("request_id"))
        parts = request.get("parts", 3)
        _check(type(parts) is int and 1 <= parts <= 16, "Choose between 1 and 16 parts")
        actor = _actor(request.get("actor", "agent"))
        rules = request.get("rules", [])
        _check(isinstance(rules, list) and len(rules) <= 100, "Provide at most 100 shared decisions")
        ids = request.get("project_ids")
        if "project_ids" in request:
            _check(isinstance(ids, list) and ids and all(isinstance(i, str) for i in ids), "Select project IDs")
        if "source" in request:
            source = request["source"]
            _check(isinstance(source, dict) and source.get("queue", True) is True, "Source must enable its queue")
            child = str(uuid.uuid5(uuid.UUID(rid), "collection.apply"))
            try:
                plan_id = self.receipt(child)["result"]["plan_id"]
            except ProjectError as exc:
                if exc.code not in ("workspace_not_found", "request_not_found"):
                    raise
                plan = self.plan_import(source)
                if not plan["ready"]:
                    raise ProjectError("import_conflict", "Resolve import choices first", {"plan": plan})
                plan_id = plan["plan_id"]
            ids = self.apply_import({**source, "plan_id": plan_id, "request_id": child})["project_ids"]

        def action(db, req):
            queue = queue_status(db)
            selected = ids if ids is not None else queue["project_ids"]
            _check(selected, "Select a nonempty queue first", "queue_inactive")
            prior = _active(db)
            if (prior and prior["project_ids"] == queue["project_ids"]
                    and (queue["state"] != "completed" or queue.get("proofread_pending"))):
                raise ProjectError("workflow_active", "Resume the active run", {"run_id": prior["run_id"]})
            if selected != queue["project_ids"]:
                _library(db, rid, "queue", project_ids=selected)
            if rules:
                _seed(db, rid, selected, rules, actor)
            run = "run_" + uuid.uuid4().hex
            db.execute("UPDATE workflows SET active=0 WHERE active=1")
            options = {"parts": parts}
            if request.get("proofread"):
                options["proofread"] = True
            db.execute("INSERT INTO workflows VALUES (?,?,?,?,1)",
                       (run, _json(selected), _json(options), _now()))
            _step(db, req, run, None, "start", projects=len(selected), shared_rules=len(rules),
                  import_id=child if "source" in request else None)
            return _status(db)

        return self._mutate("workflow.start", {**request, "request_id": rid}, action)

    def workflow_status(self, request):
        _require(request, (), ("run_id", "history"))
        if not self.store.database.exists():
            return _idle()
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN")
            state = _status(db, request.get("run_id"))
            if state["phase"] == "context":
                state["analysis"] = _analysis(db, state)
                state["parts"] = min(state["parts"], len(_units(db, state["current_project_id"])))
            if state.get("batch_id"):
                saved = {}
                for row in db.execute("""SELECT stats_json FROM workflow_steps
                      WHERE run_id=? AND operation='draft' AND json_extract(stats_json,'$.batch_id')=?
                      ORDER BY rowid""", (state["run_id"], state["batch_id"])):
                    item = json.loads(row[0])
                    saved[int(item["section"])] = item.get("reviewed", False)
                state["draft_parts"] = sorted(saved)
                state["reviewed_parts"] = sorted(k for k in saved if saved[k])
            if state["run_id"] and request.get("history"):
                state["steps"] = [dict(request_id=k, project_id=pid, operation=op, stats=json.loads(raw), created_at=ts)
                                  for k, pid, op, raw, ts in db.execute(
                                      "SELECT id,project_id,operation,stats_json,created_at FROM workflow_steps "
                                      "WHERE run_id=? ORDER BY rowid", (state["run_id"],))]
            if state["run_id"] and state["state"] not in ("paused", "stopped", "failed"):
                delivery = self._delivery_status(db, state["project_ids"], True)
                state.update(files=delivery["files"], zip_ready=delivery["zip_ready"])
                for key in ("zip_path", "manifest_path", "report_path", "zip_sha256", "zip_request_id"):
                    if key in delivery:
                        state[key] = delivery[key]
                pending = [i for i in delivery["items"] if i.get("reason") == "proofread_required"]
                if state.get("proofread"):
                    state["proofread_completed"] = sum(i.get("proofreading", {}).get("complete", False)
                                                       for i in delivery["items"])
                if pending and state["state"] == "completed":
                    state.update(phase="proofreading", state="running", next="proofread.packet",
                                 proofread_index=delivery["items"].index(pending[0]) + 1,
                                 proofread_project_id=pending[0]["project_id"])
                    return state
                missing = next((i for i in delivery["items"] if i["translated"] and not i["file_ready"]
                                and i["reason"] != "proofread_required"), None)
                if missing:
                    state.update(phase="export", state="running", export_project_id=missing["project_id"],
                                 reason=missing["reason"], next="workflow.resume")
                elif state["state"] == "completed" and not delivery["zip_ready"]:
                    state.update(phase="package", state="running", next="workflow.resume")
            return state

    def workflow_packet(self, request):
        _require(request, (), ("part", "run_id", "changed_only", "ticket", "batch_id"))
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN")
            state = _running(db, request)
            pid = state["current_project_id"]
            number = request.get("part", 1)
            batch = _batch(db, state, request.get("batch_id"))
            if batch:
                units = batch["units"]
                records = batch["context"]["records"]
            else:
                _check(state["phase"] == "context", "Resume to prepare a current batch", "batch_required")
                units = _units(db, pid)
                records = list(load_records(db, pid).values())
                for u in units:
                    u["writable_entry_ids"] = [e["entry_id"] for e in u["source_entries"] if not e["protected"]]
            selected, before, after = packets.partition(units, state["parts"], number)
            if batch:
                saved = packets.drafts(db, state["run_id"], batch, selected)
                packets.describe_changes(db, selected, saved)
                for unit in selected:
                    unit["draft"] = saved[packets.key(unit)]
                if request.get("changed_only"):
                    selected = [u for u in selected if u["draft"]["state"] != "reusable"]
                used = {k for u in selected for k in u["context_ids"]}
                records = [r for r in records if r["id"] in used]
            for u in before + after:
                u["writable_entry_ids"] = []
            return dict(run_id=state["run_id"], phase=state["phase"], project_id=pid, name=state["name"],
                        ticket=state["ticket"], batch_id=state["batch_id"], records=records,
                        part=number, parts=min(state["parts"], len(units)), units=selected, before=before, after=after)

    def save_analysis(self, request):
        def action(db, req):
            _require(req, ("ticket", "part", "scenes", "request_id"), ("run_id", "actor"))
            state = _running(db, req)
            _check(state["phase"] == "context", "Analysis already closed", "revision_conflict")
            pid, run, part = state["current_project_id"], state["run_id"], req["part"]
            units = _units(db, pid)
            section, _, _ = packets.partition(units, state["parts"], part)
            starts = {packets.key(u) for u in section}
            scenes = req["scenes"]
            _check(isinstance(scenes, list) and len(scenes) <= 99, "Provide at most 99 scenes")
            previous = 0
            for scene in scenes:
                _require(scene, ("start", "value"), ("speaker", "addressee"))
                _check(type(scene["start"]) is int and scene["start"] in starts and scene["start"] > previous
                       and isinstance(scene["value"], str) and 1 <= len(scene["value"].strip()) <= 4000,
                       "Use ordered scene starts in this part", "invalid_context")
                previous = scene["start"]
            _check(part != 1 or (scenes and scenes[0]["start"] == 1), "Begin with cue 1", "invalid_context")
            _check(part not in _analysis(db, state), "This section already has an analysis", "analysis_exists")
            actor = _actor(req.get("actor", "agent"))
            _step(db, req, run, pid, "analyze", ticket=state["ticket"], section=str(part), actor=actor,
                  analysis_units=len(section))
            db.execute("""INSERT INTO jobs VALUES(?, 'running', ?, 'analyzing', NULL, ?, 120, 1)
                       ON CONFLICT(project_id) DO UPDATE SET last_seen=excluded.last_seen, state='running',
                       phase='analyzing', agent_label=excluded.agent_label, activity_revision=activity_revision+1""",
                       (pid, actor, time.time()))
            return dict(project_id=pid, ticket=state["ticket"], part=part, scenes=scenes)
        return self._mutate("workflow.analyze", request, action)

    def check_work(self, request):
        with self.store.connect(require_version=5) as db:
            db.execute("BEGIN")
            return _draft(db, request, False)

    def save_draft(self, request):
        return self._mutate("workflow.draft", request, lambda db, req: _draft(db, req, True))

    def resume_workflow(self, request):
        _require(request, (), ("run_id", "ticket", "batch_id", "answers", "reviewed", "changed_only",
                               "story", "scenes", "actor", "request_id", "retries", "workarounds"))
        _check(all(type(request.get(k, 0)) is int and request.get(k, 0) >= 0 for k in ("retries", "workarounds")),
               "Report non-negative retry and workaround counts")
        actor = _actor(request.get("actor", "agent"))
        submitting = any(k in request for k in ("batch_id", "answers", "reviewed", "changed_only"))
        context = "scenes" in request or "story" in request
        _check(not (context and submitting), "Submit context before translations")

        def action(db, req):
            state = _status(db, req.get("run_id"))
            if (not submitting and not context and state.get("reason") == "job_pause_requested"):
                db.execute("UPDATE jobs SET state='paused',phase='paused' WHERE project_id=?",
                           (state["current_project_id"],))
                _step(db, req, state["run_id"], state["current_project_id"], "paused")
                return dict(run_id=state["run_id"], project_id=state["current_project_id"], operation="paused")
            _check(state["run_id"] and state["state"] in ("running", "completed", "blocked"),
                   "Check the queue before resuming", "queue_not_running")
            pid, run = state["current_project_id"], state["run_id"]
            stats = {k: req.get(k, 0) for k in ("retries", "workarounds")}
            op = "resume"
            if context or submitting:
                _running(db, req)
            if context:
                _check(state["phase"] == "context" and req.get("ticket") == state["ticket"],
                       "Use the current analysis ticket", "revision_conflict")
                if "scenes" not in req:
                    analysis = _analysis(db, state)
                    count = min(state["parts"], len(_units(db, pid)))
                    _check(len(analysis) == count, "Finish the analysis of every part", "analysis_incomplete")
                    req = dict(req, scenes=[s for n in sorted(analysis) for s in analysis[n]])
                records = _scenes(db, pid, req)
                self._context_action(db, dict(project_id=pid, actor=actor, records=records,
                                              request_id=req["request_id"], expected_project_revision=state["revision"]))
                stats.update(scenes=len(records)-1)
                op = "context"
            if submitting:
                _check(req.get("reviewed") is True and isinstance(req.get("batch_id"), str),
                       "Review the complete batch and supply its ID", "review_required")
                batch = _batch(db, state, req["batch_id"])
                translations = _translations(db, run, batch, state["parts"], req)
                payload = {k: batch[k] for k in ("batch_id", "source_sha256", "context_revision",
                                                 "expected_project_revision")}
                result = self._submit_action(db, dict(**payload, translations=translations, actor=actor,
                                                      request_id=req["request_id"]))
                stats.update(units=len(translations), submitted=result["submitted_entries"],
                             review_notes=len(result["review_notes"]), batch_id=batch["batch_id"])
                op = "submit"
            if pid and not submitting and (context or state["phase"] == "translation"):
                if not state["batch_id"]:
                    project = _project(db, pid)
                    prepared = self._prepare_action(db, dict(project_id=pid, request_id=req["request_id"],
                                                            expected_project_revision=project["revision"],
                                                            max_chars=50000, context_before=0, context_after=0,
                                                            actor=actor))["batch"]
                    if prepared:
                        stats.update(batch_id=prepared["batch_id"], source_chars=prepared["source_chars"],
                                     context_chars=len(_json(prepared["context"])))
            _step(db, req, run, pid, op, **stats)
            return {"run_id": run, "project_id": pid, "operation": op, "stats": stats}

        receipt = self._mutate("workflow.resume", request, action)
        # The acknowledged linguistic work survives disk failure. Recovery only
        # publishes missing or invalidated artifacts, never replays a submission.
        result = self._finish_ready(receipt["run_id"])
        return {**result, "last_step": receipt, "request_id": receipt["request_id"],
                "replayed": receipt["replayed"]}

    def _finish_ready(self, run):
        state = self.workflow_status({"run_id": run})
        while state["phase"] in ("export", "package"):
            ids = [state["export_project_id"]] if state["phase"] == "export" else state["project_ids"]
            status = self.delivery_status(dict(project_ids=ids, progress_only=True))
            kind = "file" if len(ids) == 1 and state["phase"] == "export" else "zip"
            if kind == "file" and not status["translated"]:
                return self.workflow_status({"run_id": run})
            rid = _delivery_key(self, run, status, kind)
            try:
                self.publish_delivery(dict(request_id=rid, project_ids=ids, snapshot=status["snapshot"], kind=kind))
            except (ProjectError, OSError) as exc:
                code = exc.code if isinstance(exc, ProjectError) else "io_error"
                state.update(state="blocked", reason=code, delivery_request_id=rid,
                             next="review.report" if code == "quality_blocked" else "workflow.resume")
                return state
            state = self.workflow_status({"run_id": run})
        return state


def _active(db):
    row = db.execute("SELECT * FROM workflows WHERE active=1").fetchone()
    if row:
        return {"run_id": row["run_id"], "project_ids": json.loads(row["selected_json"]),
                "started_at": row["started_at"], **json.loads(row["options_json"])}


def _idle(queue=None):
    empty = dict(project_ids=[], completed=0, current_project_id=None, state="idle")
    return dict(**empty, queue=queue or empty, run_id=None, phase="idle", job=None, next="workflow.start")


def _status(db, run_id=None):
    queue = queue_status(db, progress(db))
    active = _active(db)
    if run_id is not None and (not active or run_id != active["run_id"]):
        raise ProjectError("workflow_changed", "Check the selected run before continuing")
    if not active:
        return _idle(queue)
    result = {**queue, **active, "queue": queue, "job": None, "batch_id": None}
    if active["project_ids"] != queue["project_ids"]:
        return dict(result, state="stopped", phase="blocked", current_project_id=None,
                    reason="selection_changed", next="workflow.start")
    pid = queue["current_project_id"]
    if not pid:
        if queue.get("proofread_paused"):
            return dict(result, state="paused", phase="proofreading", reason="queue_paused", next="library.edit")
        return dict(result, phase="finished", next="delivery.status")
    project = _project(db, pid)
    job = job_info(db, project)
    result.update(job=job, name=project["name"], batch_id=job["batch_id"], revision=project["revision"],
                  ticket=f"{pid}:{project['revision']}")
    if queue["state"] != "running":
        code = {"paused": "queue_paused", "failed": "job_failed", "blocked": "review_required"}[queue["state"]]
        step = "library.edit" if queue["state"] == "paused" else "review.report"
        if job["state"] in ("paused", "cancelled", "failed", "pause_requested"):
            code, step = "job_" + job["state"], "job.control"
        return dict(result, phase="blocked", reason=code, next=step)
    if job["batch_id"]:
        row = db.execute("SELECT payload_json FROM batches WHERE batch_id=?", (job["batch_id"],)).fetchone()
        batch = json.loads(row[0])
        if batch.get("mode") == "proposal":
            return dict(result, phase="blocked", state="blocked", reason="proposal_pending", next="batch.get")
        result["parts"] = min(result["parts"], len(batch["units"]))
        result["units"] = len(batch["units"])
        return dict(result, phase="translation", next="workflow.packet")
    kinds = {r["kind"] for r in load_records(db, pid).values() if "shared_from" not in r}
    if {"story", "scene"} <= kinds:
        return dict(result, phase="translation", next="workflow.resume", reason="batch_required")
    return dict(result, phase="context", next="workflow.packet")


def _analysis(db, state):
    results = {}
    for raw, body in db.execute("""SELECT s.stats_json,r.result_json FROM workflow_steps s
           JOIN requests r ON r.request_id=s.id WHERE s.run_id=? AND s.project_id=?
           AND s.operation='analyze' ORDER BY s.rowid""", (state["run_id"], state["current_project_id"])):
        stats = json.loads(raw)
        if stats["ticket"] == state["ticket"]:
            results[int(stats["section"])] = json.loads(body)["scenes"]
    return results


def _running(db, req):
    state = _status(db, req.get("run_id"))
    _check(state["state"] == "running", "Check the queue before requesting work", "queue_not_running")
    _check("ticket" not in req or req["ticket"] == state["ticket"],
           "Use the latest analysis ticket", "revision_conflict")
    return state


def _batch(db, state, bid):
    current = state["batch_id"]
    _check(bid is None or bid == current, "Refresh the active batch", "batch_stale")
    if current:
        row = db.execute("SELECT payload_json FROM batches WHERE batch_id=? AND state='prepared'", (current,)).fetchone()
        _check(row, "Prepare a current batch", "batch_stale")
        return json.loads(row[0])


def _draft(db, req, write):
    optional = ("run_id", "actor", "changed_only")
    _require(req, ("batch_id", "part", "answer"), optional + (("request_id", "reviewed") if write else ()))
    _check(type(req.get("reviewed", False)) is bool, "Use a boolean review flag")
    _check(isinstance(req["batch_id"], str) and type(req.get("changed_only", False)) is bool,
           "Check batch ID and changed_only option")
    state = _running(db, req)
    run = state["run_id"]
    batch = _batch(db, state, req["batch_id"])
    units, _, _ = packets.partition(batch["units"], state["parts"], req["part"])
    mapped, saved, notes = packets.map_answers(db, run, batch, units, req["answer"], req.get("changed_only", False))
    if write:
        actor = _actor(req.get("actor", "agent"))
        packets.save(db, run, batch, units, mapped, saved, actor)
        db.execute("""UPDATE jobs SET last_seen=?,state='running',phase='translating',agent_label=?,
                      activity_revision=activity_revision+1 WHERE project_id=?""", (time.time(), actor, batch["project_id"]))
        _step(db, req, run, batch["project_id"], "draft", batch_id=batch["batch_id"], section=str(req["part"]),
              reviewed=req.get("reviewed", False), draft_units=len(units), reused=sum(info["state"] == "reusable" for info in saved.values()))
    return dict(batch_id=batch["batch_id"], part=req["part"], units=len(units), saved=write, review_notes=notes)


def _translations(db, run, batch, parts, req):
    count = min(parts, len(batch["units"]))
    if "answers" not in req:
        return packets.map_answers(db, run, batch, batch["units"], None, True)[0]
    answers = req["answers"]
    _check(isinstance(answers, list) and len(answers) == count and all(isinstance(s, str) for s in answers),
           "Submit every part in order", "batch_incomplete")
    _check(type(req.get("changed_only", False)) is bool, "Invalid changed_only option")
    mapped = []
    for part, answer in enumerate(answers, 1):
        units, _, _ = packets.partition(batch["units"], parts, part)
        mapped.extend(packets.map_answers(db, run, batch, units, answer, req.get("changed_only", False))[0])
    return mapped


def _library(db, rid, action, **args):
    revision = db.execute("SELECT revision FROM library").fetchone()[0]
    return _LibraryEdit(db, dict(action=action, request_id=rid, expected_revision=revision, **args)).run()


def _seed(db, rid, ids, rules, actor):
    nodes = _node_map(db)
    paths = []
    for pid in ids:
        node = db.execute("SELECT node_id FROM placements WHERE project_id=?", (pid,)).fetchone()[0]
        paths.append([n["id"] for n in _path(nodes, node)])
    common = [n for n in paths[0] if all(n in path for path in paths)]
    for item in rules:
        _require(item, ("record",), ("scope", "source_language", "target_language"))
        scope = item.get("scope")
        _check(scope is None or isinstance(scope, str), "Invalid shared scope")
        target = next((n for n in common if scope is None or nodes[n]["kind"] == scope), None)
        _check(target, "Select a shared library ancestor for these rules")
        project = _project(db, ids[0])
        _library(db, rid, "context", node_id=target, actor=actor, record=item["record"],
                 source_language=item.get("source_language", project["source_language"]),
                 target_language=item.get("target_language", project["target_language"]))


def _scenes(db, pid, req):
    units = _units(db, pid)
    by_number = {e["ordinal"]: e["entry_id"] for u in units for e in u["source_entries"]}
    starts = {packets.key(u) for u in units}
    scenes = req.get("scenes")
    _check(isinstance(scenes, list) and 1 <= len(scenes) <= 99 and isinstance(req.get("story"), str),
           "Supply an episode story and 1 to 99 scenes")
    for item in scenes:
        _require(item, ("start", "value"), ("speaker", "addressee"))
    numbers = [s["start"] for s in scenes]
    _check(all(type(n) is int and n in starts for n in numbers) and numbers[0] == 1
           and numbers == sorted(set(numbers)), "Scene starts must cover whole units in order from 1", "invalid_context")
    base = dict(origin="inference", source="Agent analysis of cited subtitle cues")
    records = [dict(base, kind="story", scope="episode", key="Story", value=req["story"],
                    evidence_ids=[by_number[n] for n in numbers[:64]])]
    for scene, stop in zip(scenes, numbers[1:] + [len(by_number)+1]):
        start = scene["start"]
        records.append(dict(base, kind="scene", scope="scene", key=f"Scene {start}", end=stop-1,
                            evidence_ids=list(dict.fromkeys([by_number[start], by_number[stop-1]])), **scene))
    return records


def _delivery_key(service, run, status, kind):
    # Reuse an interrupted operation. For acknowledged artifacts that went
    # missing afterwards choose a fresh immutable destination.
    with service.store.connect(require_version=5) as db:
        count = 0
        for row in db.execute("SELECT request_id,state,result_json FROM requests WHERE operation='delivery.publish'"):
            data = json.loads(row[2])
            if data.get("snapshot") != status["snapshot"]:
                continue
            if row[1] == "pending" and data.get("kind") == kind:
                return row[0]
            count += 1
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{run}/{status['snapshot']}/{kind}/{count}"))
