"""Model-free coverage of ordered project work across fresh service instances."""

from pathlib import Path
import tempfile
import unittest
import uuid

from subtitle_translator.project.errors import ProjectError
from subtitle_translator.project.service import ProjectService


def request_id():
    return str(uuid.uuid4())


class ProjectQueueTests(unittest.TestCase):
    def setUp(self):
        location = Path(__file__).resolve().parents[2] / ".local" / "queue-tests"
        location.mkdir(parents=True, exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=location)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.service = ProjectService(root / "workspace")
        source = root / "episode.srt"
        source.write_text("1\n00:00:01,000 --> 00:00:03,000\nHello.\n", encoding="utf-8")
        # Identical files remain independent, selected by project ID only.
        self.first, self.second, self.other = [
            self.service.import_project(source)["project"]["project_id"] for _ in range(3)]

    def reopen(self):
        self.service = ProjectService(self.service.store.root)

    def queue(self):
        return self.service.get_library()["queue"]

    def library_request(self, action, **fields):
        return {"action": action, "request_id": request_id(),
                "expected_revision": self.service.get_library()["revision"], **fields}

    def edit(self, action, **fields):
        return self.service.edit_library(self.library_request(action, **fields))

    def project_request(self, pid, **fields):
        return {"project_id": pid, "request_id": request_id(),
                "expected_project_revision": self.service.status(pid)["project"]["revision"], **fields}

    def prepare(self, pid, **fields):
        return self.service.prepare_batch(self.project_request(pid, **fields))["batch"]

    def submission(self, batch, state="translated", review="agent_reviewed"):
        unit = batch["units"][0]
        return {**{k: batch[k] for k in ("batch_id", "expected_project_revision", "source_sha256", "context_revision")},
                "request_id": request_id(), "translations": [{"unit_id": unit["unit_id"], "entries": [
                    {"entry_id": unit["writable_entry_ids"][0], "text": "Szia!",
                     "state": state, "review_state": review}]}]}

    def control(self, action):
        self.service.control_job({"request_id": request_id(), "project_id": self.first, "action": action})

    def activity(self, phase, pid=None):
        self.service.job_activity({"request_id": request_id(), "project_id": pid or self.first,
                                   "agent_label": "test", "phase": phase})

    def error(self, code, call, *args, **kwargs):
        with self.assertRaises(ProjectError) as raised:
            call(*args, **kwargs)
        self.assertEqual(raised.exception.code, code)

    def test_explicit_order_pause_restart_and_prepared_batches(self):
        later = self.submission(self.prepare(self.first))
        order = [self.second, self.first]
        self.edit("queue", project_ids=order)
        self.error("queue_not_current", self.prepare, self.first)
        self.error("queue_not_current", self.service.submit_batch, later)
        current = self.submission(self.prepare(self.second))
        self.edit("pause")
        self.reopen()
        self.assertEqual(self.queue(), {"state": "paused", "project_ids": order,
                                        "current_project_id": self.second, "completed": 0})
        self.error("queue_not_running", self.service.submit_batch, current)
        self.service.submit_batch(self.submission(self.prepare(self.other)))
        self.edit("resume")
        self.assertEqual(self.service.job_status(self.second)["batch_id"], current["batch_id"])
        self.service.submit_batch(current)
        self.reopen()
        self.assertEqual(self.queue(), {"state": "running", "project_ids": order,
                                        "current_project_id": self.first, "completed": 1})
        self.assertTrue(self.service.submit_batch(current)["replayed"])
        self.service.submit_batch(later)
        self.assertEqual(self.queue(), {"state": "completed", "project_ids": order,
                                        "current_project_id": None, "completed": 2})

    def test_invalid_selection_replay_and_stop(self):
        for ids in (None, [], self.first, [""], [self.first, []], [self.first, self.first]):
            self.error("invalid_request", self.edit, "queue", project_ids=ids)
        self.error("invalid_request", self.edit, "queue")
        self.error("invalid_request", self.edit, "pause", project_ids=[self.first])
        self.error("project_not_found", self.edit, "queue", project_ids=[self.first, "missing"])
        self.error("queue_inactive", self.edit, "resume")
        self.assertEqual(self.queue()["state"], "idle")
        req = self.library_request("queue", project_ids=[self.first, self.second])
        self.service.edit_library(req)
        self.error("revision_conflict", self.service.edit_library, {**req, "request_id": request_id()})
        self.error("queue_active", self.edit, "queue", project_ids=[self.second])
        self.edit("pause")
        self.error("queue_not_running", self.prepare, self.first)
        self.edit("stop")
        self.reopen()
        self.assertTrue(self.service.edit_library(req)["replayed"])
        self.assertEqual(self.queue(), {"state": "idle", "project_ids": [], "current_project_id": None, "completed": 0})
        self.assertIsNotNone(self.prepare(self.second))

    def test_failed_or_paused_job_holds_its_place_until_explicit_resume(self):
        self.edit("queue", project_ids=[self.first, self.second])
        submission = self.submission(self.prepare(self.first))
        self.activity("failed")
        self.reopen()
        self.assertEqual(self.queue()["state"], "failed")
        self.error("queue_not_running", self.activity, "starting")
        self.error("queue_not_running", self.service.submit_batch, submission)
        self.error("queue_not_current", self.prepare, self.second)
        self.edit("resume")
        self.control("pause")
        self.assertEqual(self.queue()["state"], "paused")
        self.activity("paused")
        self.error("queue_not_running", self.service.submit_batch, submission)
        self.edit("resume")
        self.service.submit_batch(submission)
        self.activity("failed")
        self.assertEqual(self.queue()["current_project_id"], self.first)
        self.control("resume")
        self.assertEqual(self.queue()["current_project_id"], self.second)

    def test_cancelled_jobs_need_explicit_job_resume(self):
        self.edit("queue", project_ids=[self.first, self.second])
        old = self.prepare(self.first)
        self.control("cancel")
        self.assertEqual(self.queue()["state"], "blocked")
        self.error("queue_not_running", self.prepare, self.first)
        self.error("queue_not_current", self.prepare, self.second)
        self.control("resume")
        self.assertEqual(self.queue()["state"], "running")
        self.assertNotEqual(self.prepare(self.first)["batch_id"], old["batch_id"])

    def test_trash_protects_active_selection_and_releases_completed_queue(self):
        film = self.edit("create", kind="film", name="Example")["node_id"]
        self.edit("project", **self.project_request(self.first, node_id=film))
        self.edit("queue", project_ids=[self.first, self.second])
        self.edit("trash", project_id=self.other)
        self.error("queue_active", self.edit, "trash", node_id=film)
        self.service.submit_batch(self.submission(self.prepare(self.first)))
        self.error("queue_active", self.edit, "trash", project_id=self.first)
        self.service.submit_batch(self.submission(self.prepare(self.second)))
        self.edit("trash", node_id=film)
        self.reopen()
        self.assertEqual(self.queue()["state"], "idle")
        for pid in (self.first, self.other):
            self.error("project_not_found", self.edit, "queue", project_ids=[pid])
        self.edit("restore", node_id=film)
        self.edit("queue", project_ids=[self.first, self.second])
        self.assertEqual(self.queue()["state"], "completed")

    def test_stale_proposals_no_longer_block_ordinary_work(self):
        self.edit("queue", project_ids=[self.first, self.second])
        entry = self.service.list_entries(self.first)["items"][0]["entry_id"]
        self.service.submit_batch(self.submission(self.prepare(self.first, entry_ids=[entry])))
        self.assertEqual(self.queue()["state"], "blocked")
        self.assertIsNone(self.prepare(self.first))
        self.service.edit_entry(self.project_request(self.first, entry_id=entry, changes={"source_text": "Hi."}))
        self.assertEqual(self.queue()["state"], "running")
        self.assertEqual(self.prepare(self.first)["mode"], "translation")

    def test_partial_progress_matches_reviewed_job_counts(self):
        source = self.service.store.root.parent / "two.srt"
        source.write_text("1\n00:00:01,000 --> 00:00:02,000\nAda.\n\n"
                          "2\n00:00:03,000 --> 00:00:04,000\nHello.\n", encoding="utf-8")
        pid = self.service.import_project(source)["project"]["project_id"]
        self.edit("queue", project_ids=[pid, self.first])
        batch = self.prepare(pid)
        req = self.submission(batch, "intentionally_preserved", "human_reviewed")
        req["translations"][0]["entries"][0]["text"] = "Ada."
        second = batch["units"][1]
        req["translations"].append({"unit_id": second["unit_id"], "entries": [
            {"entry_id": second["writable_entry_ids"][0], "text": "Szia!",
             "state": "needs_review", "review_state": "unchecked"}]})
        self.service.submit_batch(req)
        self.activity("finished", pid)
        library = self.service.get_library()
        item = next(p for p in library["projects"] if p["project_id"] == pid)
        self.assertEqual(item["completed_entries"], 1)
        self.assertEqual(item["completed_entries"], self.service.job_status(pid)["completed_entries"])
        self.assertEqual(library["queue"]["current_project_id"], pid)
        self.error("queue_not_current", self.prepare, self.first)
        self.service.submit_batch(self.submission(self.prepare(pid)))
        self.assertEqual(self.queue()["current_project_id"], self.first)

    def test_draft_protected_target_and_proposal_wait_for_review(self):
        self.edit("queue", project_ids=[self.first, self.second])
        self.service.submit_batch(self.submission(self.prepare(self.first), "draft", "unchecked"))
        self.assertEqual(self.queue()["completed"], 0)
        entry = self.service.list_entries(self.first)["items"][0]["entry_id"]
        self.service.edit_entry(self.project_request(self.first, entry_id=entry, changes={"target_text": "Üdv!"}))
        self.assertEqual(self.queue()["state"], "blocked")
        self.assertIsNone(self.prepare(self.first))
        proposal = self.prepare(self.first, entry_ids=[entry])
        self.assertEqual(proposal["mode"], "proposal")
        self.assertEqual(self.queue()["state"], "running")
        result = self.service.submit_batch(self.submission(proposal))
        self.reopen()
        self.assertEqual(self.queue()["state"], "blocked")
        self.assertEqual(self.service.list_entries(self.first)["items"][0]["target"]["text"], "Üdv!")
        self.error("queue_not_current", self.prepare, self.second)
        self.service.decide_proposal(self.project_request(
            self.first, proposal_id=result["proposal_ids"][0], decision="accept", confirm_protected=True))
        self.assertEqual(self.queue()["current_project_id"], self.second)

    def test_review_invalidation_rewinds_and_holds_existing_later_batch(self):
        self.service.submit_batch(self.submission(self.prepare(self.first)))
        self.edit("queue", project_ids=[self.first, self.second])
        later = self.submission(self.prepare(self.second))
        self.service.edit_context(self.project_request(self.first, record={
            "kind": "address", "scope": "scene", "start": 1, "end": 1, "key": "Friends",
            "value": "tegezés", "origin": "human", "source": "Test"}))
        self.reopen()
        self.assertEqual(self.queue()["current_project_id"], self.first)
        self.assertEqual(self.queue()["state"], "blocked")
        self.assertEqual(self.queue()["completed"], 0)
        self.error("queue_not_current", self.service.submit_batch, later)
        entry = self.service.list_entries(self.first)["items"][0]["entry_id"]
        self.service.edit_entry(self.project_request(
            self.first, entry_id=entry, changes={"target_text": "Szia!", "review_state": "human_reviewed"}))
        self.service.submit_batch(later)
        self.assertEqual(self.queue()["state"], "completed")
        self.service.edit_entry(self.project_request(self.first, entry_id=entry, changes={"end_ms": 3200}))
        self.assertEqual(self.queue()["current_project_id"], self.first)
        self.assertEqual(self.queue()["completed"], 1)
