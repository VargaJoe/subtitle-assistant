"""Model-free public operations with original, generated demo dialogue."""

import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid
import zipfile

from _schema_fixture import remove_m4
from subtitle_translator.project.errors import ProjectError
from subtitle_translator.project.packets import compact
from subtitle_translator.project.recovery import backup_workspace, restore_workspace, remember, reconcile
from subtitle_translator.project.service import ProjectService

ROOT = Path(__file__).resolve().parents[2]


def uid():
    return str(uuid.uuid4())


def demo(number):
    return (f"1\n00:00:01,000 --> 00:00:04,000\nTrain {number} is here!\n\n"
            "2\n00:00:04,000 --> 00:00:05,000\nCan you\n\n"
            "3\n00:00:05,000 --> 00:00:07,000\nsee the sea?\n\n"
            "4\n00:00:08,000 --> 00:00:11,000\n[Train whistle]\n")


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / "work"
        self.s = ProjectService(self.work)
        self.folder = self.root / "season"
        self.folder.mkdir()
        self.config = dict(folder=str(self.folder), kind="season", title="The coast", season=2)
        self.context = dict(story="A passenger arrives.", scenes=[dict(start=1, value="At the station."),
                                                                  dict(start=4, value="The whistle.")])

    def start(self, count=1, parts=1):
        for i in reversed(range(1, count+1)):
            (self.folder / f"Coast.S02E{i}.en.srt").write_text(demo(i), encoding="utf-8")
        self.request = dict(source=self.config, parts=parts, request_id=uid(),
                            rules=[dict(scope="season", record=dict(kind="tone", key="Tone",
                                        value="Friendly", source="Demo", origin="observation"))])
        return self.s.start_workflow(self.request)

    def prepare(self):
        return self.s.resume_workflow(dict(ticket=self.start()["ticket"], **self.context))

    def test_collection_plan_accepts_utf8_pipes_with_and_without_bom(self):
        folder = self.root / "Őrség"
        folder.mkdir()
        (folder / "Coast.S02E1.eng.sdh.srt").write_text(demo(1), encoding="utf-8")
        request = json.dumps({**self.config, "folder": str(folder)}, ensure_ascii=False)
        for encoding in ("utf-8-sig", "utf-8"):
            with self.subTest(encoding=encoding):
                result = subprocess.run(
                    [sys.executable, "-S", "-m", "subtitle_translator.tool", "--workspace",
                     str(self.work), "collection", "plan", "--request", "-", "--json"],
                    input=request.encode(encoding), cwd=ROOT, capture_output=True, timeout=30)
                self.assertEqual(0, result.returncode, result.stdout)
                self.assertTrue(json.loads(result.stdout)["data"]["ready"])

    def error(self, code, method, *args):
        with self.assertRaises(ProjectError) as caught:
            method(*args)
        self.assertEqual(code, caught.exception.code)

    @staticmethod
    def answer(n=1):
        return f"1 Itt a {n}. vonat!\n2 Látod|a tengert?\n4 [Vonatfütty]"

    def test_complete_real_queue_twenty_subtitles_and_loss_of_responses(self):
        state = self.start(20, 3)
        self.assertTrue(self.s.start_workflow(self.request)["replayed"])
        self.assertEqual(len(state["project_ids"]), 20)
        for n in range(1, 21):
            self.s = ProjectService(self.work)
            self.assertEqual(state["phase"], "context")
            packet = self.s.workflow_packet({"part": 2})
            self.assertEqual(packet["units"][0]["source_entries"][0]["ordinal"], 2)
            self.assertEqual(len(packet["units"][0]["source_entries"]), 2)
            self.assertEqual(packet["after"][0]["writable_entry_ids"], [])
            self.assertIn("Friendly", compact(packet))
            state = self.s.resume_workflow(dict(ticket=state["ticket"], **self.context))
            self.assertEqual(state["batch_id"], self.s.resume_workflow({})["batch_id"])
            request = dict(batch_id=state["batch_id"], answers=self.answer(n).splitlines(),
                           request_id=uid(), reviewed=True)
            state = self.s.resume_workflow(request)
            self.assertEqual(state["files"], n)
            self.assertEqual(state["completed"], n)
            self.assertTrue(self.s.resume_workflow(request)["replayed"])
        self.assertTrue(state["zip_ready"])
        self.assertEqual(state["phase"], "finished")
        with zipfile.ZipFile(state["zip_path"]) as archive:
            self.assertEqual(len(archive.namelist()), 20)
            self.assertIsNone(archive.testzip())
        manifest = json.loads(Path(state["manifest_path"]).read_bytes())
        self.assertEqual(manifest["entry_count"], 80)
        verified = self.s.verify_workflow(dict(folder=str(self.folder)))
        self.assertEqual(verified["counts"]["distinct_ids"], 80)
        self.assertEqual(verified["findings"]["blocking"], 0)
        (self.folder / "extra.srt").write_text(demo(21))
        self.error("source_changed", self.s.verify_workflow, dict(folder=str(self.folder)))
        self.assertEqual(manifest["run"]["operations"]["submit"], 20)
        self.assertNotIn(str(self.root), json.dumps(manifest, ensure_ascii=False))
        self.assertEqual(self.s.workflow_status({"history": True})["steps"][-1]["operation"], "submit")

    def test_draft_rebase_and_protected_manual_target(self):
        state = self.prepare()
        pid, bid = state["current_project_id"], state["batch_id"]
        req = dict(batch_id=bid, part=1, answer=self.answer())
        self.s.save_draft(req)
        self.assertTrue(self.s.check_work(req)["units"])
        self.s.edit_entry(dict(project_id=pid, entry_id=pid+":entry:000002", expected_project_revision=state["revision"],
                               changes=dict(target_text="Megpillantod", review_state="human_reviewed")))
        self.error("batch_stale", self.s.resume_workflow, dict(batch_id=bid, reviewed=True))
        state = self.s.resume_workflow({})
        packet = self.s.workflow_packet({})
        self.assertEqual([u["draft"]["state"] for u in packet["units"]], ["reusable", "changed", "reusable"])
        self.assertEqual(packet["units"][1]["writable_entry_ids"], [pid+":entry:000003"])
        self.assertIn("previous", packet["units"][1]["draft"])
        self.error("draft_incomplete", self.s.resume_workflow, dict(batch_id=state["batch_id"], reviewed=True))
        self.s.save_draft(dict(batch_id=state["batch_id"], part=1, changed_only=True, answer="2 a tengert?"))
        self.error("review_required", self.s.resume_workflow, dict(batch_id=state["batch_id"]))
        self.assertTrue(self.s.resume_workflow(dict(batch_id=state["batch_id"], reviewed=True))["zip_ready"])
        self.assertEqual(self.s.list_entries(pid)["items"][1]["target"]["text"], "Megpillantod")

    def test_timing_edit_reopens_only_the_affected_scene(self):
        state = self.prepare()
        pid = state["current_project_id"]
        self.s.save_draft(dict(batch_id=state["batch_id"], part=1, answer=self.answer()))
        self.s.edit_entry(dict(project_id=pid, entry_id=pid+":entry:000003", expected_project_revision=state["revision"],
                               changes=dict(end_ms=7010)))
        state = self.s.resume_workflow({})
        self.assertEqual(len(self.s.workflow_packet({"changed_only": True})["units"]), 2)
        self.assertEqual([u["draft"]["state"] for u in self.s.workflow_packet({})["units"]],
                         ["changed", "changed", "reusable"])

    def test_answer_errors_missing_foreign_duplicate_or_swapped_key(self):
        state = self.prepare()
        for bad in ("1 Hé!\n2 Mi|van?", "1 Hé!\n2 Mi|van?\n1 [Fütty]", "2 Mi|van?\n1 Hé!\n4 [Sípszó]", "1 X\n3 Y\n4 Z"):
            self.error("batch_incomplete", self.s.check_work, dict(answer=bad, batch_id=state["batch_id"], part=1))
        self.error("invalid_answer", self.s.check_work,
                   dict(batch_id=state["batch_id"], part=1, answer="1 Helló!\n2 Mi van?\n4 Sípszó"))
        self.assertEqual(self.s.workflow_status({})["job"]["completed_entries"], 0)

    def test_pause_cancel_restart_and_missing_export(self):
        state = self.prepare()
        pid, bid = state["current_project_id"], state["batch_id"]
        for action in ("pause", "resume"):
            self.s.edit_library(dict(action=action, expected_revision=self.s.get_library()["revision"]))
            if action == "pause":
                self.error("queue_not_running", self.s.resume_workflow, dict(batch_id=bid, reviewed=True))
        self.assertEqual(self.s.resume_workflow({})["batch_id"], bid)
        self.s.control_job(dict(action="cancel", project_id=pid))
        self.assertEqual(self.s.workflow_status({})["reason"], "job_cancelled")
        self.s.control_job(dict(action="resume", project_id=pid))
        state = self.s.resume_workflow({})
        self.assertNotEqual(bid, state["batch_id"])
        with patch.object(self.s, "publish_delivery", side_effect=OSError("disk full")):
            state = self.s.resume_workflow(dict(batch_id=state["batch_id"], reviewed=True, answers=[self.answer()]))
            self.assertEqual((state["phase"], state["state"], state["completed"]), ("export", "blocked", 1))
        self.s = ProjectService(self.work)
        state = self.s.resume_workflow({})
        self.assertTrue(state["zip_ready"])
        Path(state["zip_path"]).unlink()
        self.assertEqual(self.s.workflow_status({})["phase"], "package")
        self.assertTrue(self.s.resume_workflow({})["zip_ready"])

    def test_backup_restore_active_job_and_journal(self):
        state = self.prepare()
        (self.work / "api-connection.json").write_text('{"token":"not-in-a-backup"}')
        payload = dict(batch_id=state["batch_id"], part=1, answer=self.answer(), request_id=uid())
        rid = remember(self.work, "workflow.draft", payload)
        self.assertEqual(reconcile(self.s, rid)["state"], "unconfirmed")
        self.error("request_id_conflict", remember, self.work, "workflow.draft", {**payload, "answer": ""})
        self.s.save_draft(payload)
        self.assertEqual(reconcile(self.s, rid)["next"], "done")
        backup = backup_workspace(self.work, self.root / "snapshot")
        self.assertNotIn(b"not-in-a-backup", Path(backup["path"]).read_bytes())
        dest = self.root / "restored"
        self.error("backup_integrity_error", restore_workspace, dest, backup["path"], "bad")
        restore_workspace(dest, backup["path"], backup["sha256"])
        self.assertFalse((dest / "api-connection.json").exists())
        self.error("output_exists", restore_workspace, dest, backup["path"], backup["sha256"])
        other = ProjectService(dest)
        self.assertEqual(other.workflow_packet({}), self.s.workflow_packet({}))
        self.assertTrue(other.resume_workflow(dict(batch_id=state["batch_id"], reviewed=True))["zip_ready"])

    def test_backed_up_v4_upgrade_with_human_target(self):
        source = self.folder / "Waves.srt"
        source.write_text(demo(1))
        pid = self.s.import_project(source)["project"]["project_id"]
        self.s.edit_entry(dict(project_id=pid, entry_id=pid+":entry:000001", expected_project_revision=1,
                               changes=dict(target_text="Megérkezett.", review_state="human_reviewed")))
        expected = self.s.list_entries(pid)
        with self.s.store.connect() as db, db:
            remove_m4(db)
            db.execute("PRAGMA user_version=4")
        self.error("workspace_migration_required", self.s.start_workflow, dict(project_ids=[pid]))
        upgrade = self.s.migrate_workspace(4)
        backup = sqlite3.connect(upgrade["backup"])
        self.addCleanup(backup.close)
        self.assertEqual(backup.execute("PRAGMA user_version").fetchone()[0], 4)
        self.assertEqual(self.s.list_entries(pid), expected)
        self.assertFalse(self.s.migrate_workspace(4)["migrated"])

    def test_independent_analysis_and_draft_sections_across_clients(self):
        state = self.start(parts=3)
        ticket = state["ticket"]
        req = dict(ticket=ticket, part=2, scenes=[dict(start=2, value="A question.")])
        self.error("invalid_context", self.s.save_analysis, {**req, "part": 1})
        self.s.save_analysis(req)
        self.error("analysis_exists", self.s.save_analysis, req)
        self.error("analysis_incomplete", self.s.resume_workflow, dict(ticket=ticket, story="A journey."))
        for part in (1, 3):
            self.s.save_analysis(dict(ticket=ticket, part=part, scenes=[self.context["scenes"][part//2]]))
        self.assertEqual(len(self.s.workflow_status({})["analysis"]), 3)
        state = self.s.resume_workflow(dict(ticket=ticket, story="A journey."))
        pid, batch = state["current_project_id"], state["batch_id"]
        self.s.control_job(dict(action="pause", project_id=pid))
        self.assertEqual(self.s.resume_workflow({})["job"]["state"], "paused")
        self.s.control_job(dict(action="resume", project_id=pid))
        for part in (3, 1, 2):
            ProjectService(self.work).save_draft(dict(batch_id=batch, part=part,
                                                      answer=self.answer().splitlines()[part-1]))
        self.assertEqual(self.s.workflow_status({})["draft_parts"], [1, 2, 3])
        self.assertTrue(self.s.resume_workflow(dict(batch_id=batch, reviewed=True))["zip_ready"])
        report = self.s.quality_report(dict(project_id=pid, code="section_boundary"))
        self.assertEqual([r["ordinal"] for r in report["items"]], [2, 4])
        path = self.root / "all.json"
        saved = self.s.export_review(dict(project_id=pid, code="section_boundary"), path)
        self.assertEqual(saved["total"], 2)
        self.assertEqual(json.loads(path.read_bytes())["items"][0]["start"], "00:00:04,000")

    def test_cue_six_hundred_and_cross_page_sentence_have_one_writer(self):
        from subtitle_translator.srt_format import format_timestamp

        def block(n):
            line = {500: "Across", 501: "the sea.", 600: "(whistle)"}.get(n, "Wind.")
            return f"{n}\n{format_timestamp(n*2000)} --> {format_timestamp(n*2000+1500)}\n{line}\n\n"

        (self.folder / "Coast.S02E1.en.srt").write_text("".join(block(n) for n in range(1, 902)))
        start = self.s.start_workflow(dict(source=self.config, parts=3))
        state = self.s.resume_workflow(dict(ticket=start["ticket"], story="A crossing.",
                                      scenes=[dict(start=1, value="Sound of the wind.")]))
        owned = []
        for part in range(1, 4):
            packet = self.s.workflow_packet(dict(batch_id=state["batch_id"], part=part))
            for neighbor in packet["before"] + packet["after"]:
                self.assertEqual(neighbor["writable_entry_ids"], [])
            for unit in packet["units"]:
                numbers = [int(eid.rsplit(":", 1)[1]) for eid in unit["writable_entry_ids"]]
                if 500 in numbers or 501 in numbers:
                    self.assertEqual(numbers, [500, 501])
                owned.extend(numbers)
        self.assertEqual(owned, list(range(1, 902)))
        self.assertEqual(owned.count(600), 1)
        with patch("subtitle_translator.project.translation.time.time", return_value=state["job"]["last_seen"]+700):
            self.assertEqual(self.s.workflow_status({})["job"]["freshness"], "stale")
            self.assertEqual(self.s.resume_workflow({})["batch_id"], state["batch_id"])

    def test_context_transaction_rolls_back_if_batch_preparation_stops(self):
        first = self.start()
        request = dict(self.context, request_id=uid(), ticket=first["ticket"])
        with patch.object(self.s, "_prepare_action", side_effect=InterruptedError):
            self.error("workspace_error", self.s.resume_workflow, request)
        opened = ProjectService(self.work)
        self.assertEqual(opened.workflow_status({})["ticket"], first["ticket"])
        self.error("request_not_found", opened.receipt, request["request_id"])
        self.assertTrue(opened.resume_workflow(request)["batch_id"])

    def test_cli_exchange_reopened_between_steps(self):
        def cli(*args):
            result = subprocess.run([sys.executable, "-S", "-m", "subtitle_translator.tool", "--json",
                                     "--workspace", str(self.work), *args], cwd=ROOT, capture_output=True)
            parsed = json.loads(result.stdout)
            self.assertEqual(result.returncode, 0, parsed)
            return parsed
        initial = self.start()
        scenes = self.root / "scenes.txt"
        scenes.write_text("1 A train arrives.\n4 The train whistles.", encoding="utf-8")
        state = cli("workflow", "resume", "--ticket", initial["ticket"], "--story", "Arrival", "--scenes", str(scenes))
        self.assertIn("batch_id", state["data"])
        self.assertEqual(cli("request", "reconcile", "--request-id", state["request_id"])["data"]["next"], "workflow.status")
        answer = self.root / "answer.hu"
        answer.write_text(self.answer(), encoding="utf-8")
        result = cli("workflow", "resume", "--batch-id", state["data"]["batch_id"], "--answers", str(answer), "--reviewed")
        self.assertTrue(result["data"]["zip_ready"])
        self.assertTrue(cli("workflow", "status")["data"]["zip_ready"])
