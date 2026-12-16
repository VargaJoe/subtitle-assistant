"""Independent review across processes, revisions and verified downloads."""

from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
import uuid
import zipfile

from subtitle_translator.project.errors import ProjectError
from subtitle_translator.project.proofread import compact
from subtitle_translator.project.grouping import accessibility_changes, speaker_labels
from subtitle_translator.project.service import ProjectService


def uid():
    return str(uuid.uuid4())


class ProofreadingTests(unittest.TestCase):
    def test_no_space_in_source_speaker_label_can_be_corrected(self):
        source = "MIRA:Wait for me!"
        self.assertEqual(speaker_labels(source), ["MIRA"])
        self.assertEqual(list(accessibility_changes(source, "MIRA: Várj meg!")), [])
        self.assertEqual(list(accessibility_changes(source, "Várj meg!")), ["speaker_label"])
        self.assertEqual(speaker_labels("Time:12:34\nhttps://example.test\nNote:special"), [])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.service = ProjectService(self.root / "work")
        self.folder = self.root / "season"
        self.folder.mkdir()
        (self.folder / "Sky.S01E01.en.srt").write_text(
            "1\n00:00:01,000 --> 00:00:02,000\nHere I am!\n\n"
            "2\n00:00:03,000 --> 00:00:05,000\nMIRA: Look up!\n\n"
            "3\n00:00:05,000 --> 00:00:07,000\n<i>The clouds!</i>\n", encoding="utf-8")

    def start(self, enabled=True):
        step = self.service.start_workflow(dict(
            source=dict(folder=str(self.folder), kind="season", title="Sky", season=1),
            parts=2, proofread=enabled, request_id=uid()))
        self.run = step["run_id"]
        self.pid = step["current_project_id"]
        state = self.service.resume_workflow(dict(ticket=step["ticket"], story="Friends meet.",
            scenes=[dict(start=1, value="Watching the sky.")], actor="Coordinator", request_id=uid()))
        for part, answer in [(1, "1 Hát most végre megérkeztem ide én is!"),
                             (2, "2 MIRA: Nézz fel!\n3 <i>A felhők!</i>")]:
            self.service.save_draft(dict(batch_id=state["batch_id"], part=part, actor="Translator",
                                         answer=answer, reviewed=True, request_id=uid()))
        return self.service.resume_workflow(dict(batch_id=state["batch_id"], actor="Coordinator",
                                                 reviewed=True, request_id=uid()))

    def fail_with(self, code, method, *args, **kwargs):
        with self.assertRaises(ProjectError) as caught:
            method(*args, **kwargs)
        self.assertEqual(code, caught.exception.code, caught.exception)

    def packet(self, part, actor="Reader"):
        args = dict(actor=actor, index=1, part=part)
        value = self.service.proofread_packet(args)
        return value, {**args, "ticket": value["ticket"], "answer": ""}

    def submit(self, args, **extra):
        return self.service.proofread_submit({**args, "request_id": uid(), "reviewed": True, **extra})

    def test_delivery_waits_for_every_part_and_survives_reopen(self):
        state = self.start()
        self.assertEqual((state["phase"], state["next"]), ("proofreading", "proofread.packet"))
        self.assertFalse(state["zip_ready"])
        self.assertFalse(self.service.validate(self.pid)["target_ready"])
        status = self.service.delivery_status(dict(project_ids=[self.pid]))
        self.fail_with("proofread_required", self.service.publish_delivery,
                       dict(project_ids=[self.pid], snapshot=status["snapshot"], request_id=uid()))
        for actor in ("  TRANSLATOR ", "Coordinator", "Ｔranslator"):
            self.fail_with("independent_reviewer_required", self.packet, 1, actor)
        first, args = self.packet(1)
        self.assertIn("Watching the sky.", compact(first))
        self.assertIn("!37/20", compact(first))
        self.assertEqual(first["units"][0]["source_entries"][0]["budget"], 20)
        args.update(answer="1 speed Itt vagyok!")
        self.assertEqual(self.service.proofread_check(args)["changes"], 1)
        self.assertEqual(self.service.proofread_status({})["items"][0]["reviewed_parts"], [])
        request = dict(**args, request_id=uid(), reviewed=True)
        self.assertFalse(self.service.proofread_submit(request)["complete"])
        self.assertEqual(self.service.proofread_changes({})["total"], 0)
        self.service = ProjectService(self.root / "work")
        self.assertTrue(self.service.proofread_submit(request)["replayed"])
        self.fail_with("part_reviewed", self.submit, args)
        self.assertEqual(self.service.proofread_status({})["items"][0]["reviewed_parts"], [1])
        self.assertIn("megérkeztem", self.service.list_entries(self.pid)["items"][0]["target"]["text"])
        second, end = self.packet(2, "Another reader")
        self.assertEqual(second["reviewed_parts"], [1])
        final = self.submit(end)
        self.assertTrue(final["complete"])
        self.assertEqual(final["total_changes"], 1)
        comparison = self.service.proofread_changes(dict(project_id=self.pid, reason="speed", limit=1))
        self.assertEqual(comparison["total"], 1)
        item = comparison["items"][0]
        self.assertEqual(item["actor"], "Reader")
        self.assertEqual(item["source_text"], "Here I am!")
        self.assertEqual(item["after_text"], "Itt vagyok!")
        self.assertIn("megérkeztem", item["before_text"])
        self.assertEqual(self.service.proofread_changes(dict(reason="voice"))["total"], 0)
        self.fail_with("invalid_request", self.service.proofread_changes, dict(reason="anything"))
        self.assertEqual((final["before"]["high_cps"], final["after"]["high_cps"]), (1, 0))
        self.assertTrue(self.service.resume_workflow(dict(request_id=uid()))["zip_ready"])
        verified = self.service.verify_workflow(dict(folder=str(self.folder)))
        self.assertEqual(verified["proofreading"]["entries"], 3)
        self.assertEqual(verified["proofreading"]["reasons"], {"speed": 1})
        self.assertEqual(verified["proofreading"]["after"], verified["readability"]["exported"])
        self.assertEqual(verified["counts"]["changed_timings"], 0)
        self.assertIn("Független lektorálás", Path(verified["report_path"]).read_text(encoding="utf-8"))
        with zipfile.ZipFile(verified["zip_path"]) as bundle:
            self.assertIn("Itt vagyok!", bundle.read(bundle.namelist()[0]).decode("utf-8"))

    def test_partial_review_invalidated_by_human_and_stale_answers_refused(self):
        self.start()
        _, first = self.packet(1)
        _, old = self.packet(2)
        self.submit(first)
        status = self.service.status(self.pid)["project"]
        self.service.edit_entry(dict(project_id=self.pid, entry_id=self.pid+":entry:000002", actor="Owner",
            expected_project_revision=status["revision"], request_id=uid(),
            changes=dict(target_text="MIRA: Felnéznél?", protected=True, review_state="human_reviewed")))
        self.fail_with("revision_conflict", self.submit, old)
        self.assertEqual(self.service.proofread_status({})["items"][0]["reviewed_parts"], [])
        page, fresh = self.packet(2)
        self.assertIn("2* MIRA:", compact(page))
        self.fail_with("protected_target", self.submit, fresh, answer="2 style MIRA: Nézz fel!")
        self.submit(fresh, answer="3 style <i>Felhők!</i>")
        self.submit(self.packet(1)[1])
        self.assertEqual(self.service.list_entries(self.pid)["items"][1]["target"]["text"], "MIRA: Felnéznél?")
        self.service.resume_workflow(dict(request_id=uid()))
        self.assertEqual(self.service.verify_workflow({})["reviews"]["human_reviewed"], 1)

    def test_wrong_actor_part_invalid_markers_duplicate_and_unreviewed(self):
        self.start()
        _, first = self.packet(1)
        self.fail_with("revision_conflict", self.submit, first, actor="Another agent")
        self.fail_with("revision_conflict", self.submit, first, part=2)
        self.fail_with("review_required", self.submit, first, reviewed=False)
        self.fail_with("invalid_request", self.submit, first, answer="1 sense Itt!\n1 style Én!")
        self.fail_with("invalid_request", self.submit, first, answer="2 lines MIRA: Hahó!")
        self.fail_with("invalid_request", self.submit, first, answer="1 whatever Hahó!")
        _, second = self.packet(2)
        self.fail_with("accessibility_markers_changed", self.submit, second, answer="2 style Hahó!")
        self.fail_with("formatting_scope_changed", self.submit, second, answer="3 sense Felhők!")
        self.assertFalse(self.service.proofread_status({})["items"][0]["reviewed_parts"])

    def test_pause_resume_and_replacement_before_review_completes(self):
        self.start()
        def queue(action, **kwargs):
            return self.service.edit_library(dict(action=action, request_id=uid(),
                expected_revision=self.service.get_library()["revision"], **kwargs))

        packet, first = self.packet(1)
        self.fail_with("workflow_active", self.service.start_workflow, dict(request_id=uid()))
        self.fail_with("queue_active", queue, "queue", project_ids=[self.pid])
        queue("pause")
        self.assertEqual(self.service.workflow_status({})["state"], "paused")
        self.fail_with("queue_not_running", self.submit, first)
        self.assertEqual(self.service.proofread_status({})["completed"], 0)
        queue("resume")
        self.assertEqual(self.packet(1)[0]["ticket"], packet["ticket"])
        self.submit(first)
        queue("stop")
        self.assertEqual(self.service.workflow_status({})["state"], "stopped")
        self.fail_with("workflow_changed", self.packet, 2)

    def test_attach_to_existing_delivery_and_submit_from_installed_style_cli(self):
        initial = self.start(False)
        old_zip = Path(initial["zip_path"])
        self.assertTrue(initial["zip_ready"])
        self.service.start_proofread(dict(run_id=self.run, parts=1, request_id=uid()))
        self.assertFalse(self.service.workflow_status({})["zip_ready"])
        self.fail_with("workflow_active", self.service.start_proofread, dict(run_id=self.run, request_id=uid()))
        base = [sys.executable, "-S", "-m", "subtitle_translator.tool", "--workspace",
                str(self.root / "work"), "proofread"]
        reader = ["--index", "1", "--actor", "Reviewer", "--part", "1"]
        text = subprocess.check_output(base+["packet", "--plain"]+reader).decode("utf-8")
        args = base+["submit", "--ticket", text.split()[0], "--reviewed", "--answer", "-", "--json"]+reader
        result = json.loads(subprocess.check_output(args, input="1 style Itt vagyok!".encode("utf-8-sig")))
        self.assertTrue(result["data"]["complete"])
        self.assertTrue(self.service.receipt(result["request_id"])["result"]["complete"])
        final = self.service.resume_workflow(dict(request_id=uid()))
        self.assertNotEqual(final["zip_path"], str(old_zip))
        self.assertTrue(old_zip.exists())
        self.assertTrue(self.service.verify_workflow({"folder": str(self.folder)})["verified"])

    def test_completed_proof_is_current_only_at_the_verified_revision(self):
        self.start()
        self.submit(self.packet(1)[1], answer="1 speed Itt vagyok!")
        self.submit(self.packet(2)[1], answer="2 style MIRA: Felnéznél?")
        result = self.service.resume_workflow(dict(request_id=uid()))
        self.assertTrue(result["zip_ready"])
        page = self.service.proofread_changes(dict(limit=1))
        self.assertEqual(page["total"], 2)
        self.assertEqual(self.service.proofread_changes(dict(limit=1, cursor=page["next_cursor"]))["items"][0]["ordinal"], 2)
        revision = self.service.status(self.pid)["project"]["revision"]
        self.service.edit_entry(dict(project_id=self.pid, entry_id=self.pid+":entry:000002", actor="Owner",
            expected_project_revision=revision, request_id=uid(),
            changes=dict(target_text="MIRA: Pillants fel!", protected=True, review_state="human_reviewed")))
        current = self.service.workflow_status({})
        self.assertEqual(current["phase"], "proofreading")
        self.assertFalse(current["zip_ready"])
        self.assertEqual(self.service.proofread_changes({})["total"], 0)
        self.assertFalse(self.service.validate(self.pid)["target_ready"])
        self.assertEqual(self.service.proofread_status({})["completed"], 0)
        self.submit(self.packet(1, "Fresh reviewer")[1])
        self.submit(self.packet(2, "Fresh reviewer")[1])
        proof = self.service.proofread_status({})["items"][0]
        self.assertEqual((proof["entries"], proof["checked_entries"], proof["passes"]), (3, 6, 2))
        self.assertEqual((proof["changes"], proof["before"]["high_cps"]), (2, 1))
        self.assertEqual(self.service.proofread_changes({})["total"], 2)
        self.service.resume_workflow(dict(request_id=uid()))
        self.assertEqual(self.service.verify_workflow({})["proofreading"]["reviewed_sections"], 4)
