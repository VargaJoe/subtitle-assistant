"""M3 + M7b, with deliberately ambiguous names, timing, and second episode."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import uuid

from subtitle_translator.project.errors import ProjectError
from subtitle_translator.project.service import ProjectService

ROOT = Path(__file__).resolve().parents[2]
SOURCE = """1
00:00:01,000 --> 00:00:02,000
Doctor, would you

2
00:00:02,020 --> 00:00:03,000
wait for me?

3
00:00:10,000 --> 00:00:12,000
- Yes, Red.
- Thanks!

4
00:00:12,100 --> 00:00:14,000
Freddy, wait!

5
00:00:16,100 --> 00:00:17,000
[DOOR CLOSES]

6
00:00:17,010 --> 00:00:20,000
I spoke to Scarlet.
"""
TEXTS = ["Doktor úr,", "megvárna?", "- Igen, Piros.\n- Kösz!", "Freddy, várj!",
         "[BECSUKÓDIK AZ AJTÓ]", "Beszéltem Pirossal."]
ADDRESS = dict(kind="address", scope="scene", start=1, end=2, key="Orvos és barátja",
               value="tegezés", origin="human", source="Próba")
NAME = dict(kind="nickname", scope="series", key="Red", aliases=["Scarlet"],
            value="Piros", forms=["Pirossal"], source="Szereplőlista", origin="metadata")


class ContextTest(unittest.TestCase):
    def setUp(self):
        base = ROOT / ".local" / "m3-tests"
        base.mkdir(exist_ok=True, parents=True)
        temp = tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.service = ProjectService(self.root / "work")
        self.path = self.root / "Harbor.2025.S02E03.srt"
        self.path.write_text(SOURCE, encoding="utf-8")
        self.pid = self.service.import_project(self.path)["project"]["project_id"]
        self.ids = [e["entry_id"] for e in self.entries()]

    def entries(self):
        return self.service.list_entries(self.pid)["items"]

    def req(self, **kw):
        return dict(project_id=self.pid, request_id=str(uuid.uuid4()),
                    expected_project_revision=self.service.status(self.pid)["project"]["revision"], **kw)

    def context(self):
        return self.service.get_context(self.pid)

    def prepare(self, **kw):
        return self.service.prepare_batch(self.req(**kw))["batch"]

    def submission(self, batch, texts=TEXTS):
        return {**{k: batch[k] for k in ("batch_id", "source_sha256", "expected_project_revision", "context_revision")},
                "actor": "Test", "request_id": str(uuid.uuid4()), "translations": [
                    {"unit_id": u["unit_id"], "entries": [
                        {"entry_id": i, "text": texts[self.ids.index(i)], "state": "translated",
                         "review_state": "agent_reviewed"} for i in u["writable_entry_ids"]]}
                    for u in batch["units"]]}

    def error(self, code, call, *args):
        with self.assertRaises(ProjectError) as raised:
            call(*args)
        self.assertEqual(raised.exception.code, code)

    def test_address_change_from_protected_text_to_supervised_acceptance(self):
        s = self.service
        s.submit_batch(self.submission(self.prepare()))
        s.edit_entry(self.req(entry_id=self.ids[1], changes={"target_text": "Megvárna?",
                                                          "review_state": "human_reviewed"}))
        old = self.entries()
        prior = self.prepare(entry_ids=[self.ids[1]])
        edit = self.req(record=ADDRESS)
        self.assertEqual(s.edit_context(edit)["affected"], [1, 2])
        self.assertTrue(s.edit_context(edit)["replayed"])
        self.error("request_id_conflict", s.edit_context, {**edit, "record": NAME})
        self.assertEqual(s.get_batch(prior["batch_id"])["batch"]["state"], "stale")
        self.error("revision_conflict", s.submit_batch, self.submission(prior))
        self.assertEqual(self.entries()[2:], old[2:])
        self.assertEqual(self.entries()[1]["stale_reasons"], ["context"])
        self.assertEqual(s.job_status(self.pid)["completed_entries"], 4)
        self.assertIsNone(self.prepare())
        self.error("translation_incomplete", s.export_project, self.pid, self.root / "target.srt", "target")
        draft = s.export_project(self.pid, self.root / "draft.srt", "draft")["draft"]
        self.assertEqual([e["reason"] for e in draft["entries"]], ["stale_translation"] * 2)
        batch = self.prepare(entry_ids=[self.ids[1]])
        self.assertEqual(batch["mode"], "proposal")
        self.assertEqual(batch["units"][0]["writable_entry_ids"], self.ids[:2])
        self.assertEqual(batch["context"]["records"][0]["value"], "tegezés")
        self.assertEqual(batch["context"]["version"], 1)
        self.assertEqual(s.job_status(self.pid)["freshness"], "unknown")
        submit = self.submission(batch, ["Doki,", "megvársz?"])
        result = s.submit_batch(submit)
        self.assertTrue(s.submit_batch(submit)["replayed"])
        self.service = s = ProjectService(s.store.root)
        compare = self.context()["proposals"][0]
        self.assertEqual(compare["entries"][1]["current"], "Megvárna?")
        self.assertEqual(compare["entries"][1]["text"], "megvársz?")
        self.assertEqual(self.entries()[1]["target"], old[1]["target"])
        decision = self.req(proposal_id=result["proposal_ids"][0], decision="accept")
        self.error("manual_edit_protected", s.decide_proposal, decision)
        accepted = self.req(proposal_id=compare["proposal_id"], decision="accept", confirm_protected=True)
        self.assertEqual(s.decide_proposal(accepted)["state"], "accepted")
        self.assertTrue(s.decide_proposal(accepted)["replayed"])
        self.assertEqual(self.entries()[1]["target"]["protected"], 1)
        self.assertEqual(self.entries()[1]["target"]["text"], "megvársz?")
        self.assertEqual(self.entries()[2:], old[2:])
        self.assertTrue(s.validate(self.pid)["target_ready"])
        self.assertEqual(self.context()["proposals"], [])
        self.assertEqual(s.entry_history(self.pid, self.ids[1])["items"][-1]["before"]["target_text"], "Megvárna?")

    def test_proposals_are_whole_independent_units_and_conflict_with_manual_edits(self):
        s = self.service
        batch = self.prepare(entry_ids=[self.ids[0], self.ids[-1]])
        self.assertEqual([u["entry_ids"] for u in batch["units"]], [self.ids[:2], self.ids[-1:]])
        first, last = s.submit_batch(self.submission(batch))["proposal_ids"]
        s.edit_entry(self.req(entry_id=self.ids[1], changes={"target_text": "Kézi."}))
        self.assertEqual([p["state"] for p in self.context()["proposals"]], ["stale", "pending"])
        self.error("proposal_stale", s.decide_proposal, self.req(proposal_id=first, decision="accept"))
        s.decide_proposal(self.req(proposal_id=last, decision="accept"))
        s.decide_proposal(self.req(proposal_id=first, decision="reject"))
        self.assertIsNone(self.entries()[0]["target"])
        self.assertEqual(self.entries()[1]["target"]["text"], "Kézi.")
        self.assertEqual(self.entries()[-1]["target"]["text"], TEXTS[-1])

    def test_inheritance_aliases_and_time_local_relationship(self):
        s = self.service
        s.edit_context(self.req(records=[NAME, ADDRESS, {**ADDRESS, "start": 6, "end": 6, "value": "magázás"}]))
        batch = self.prepare()
        self.assertEqual([len(u["context_ids"]) for u in batch["units"]], [1, 1, 0, 0, 2])
        self.assertEqual(s.submit_batch(self.submission(batch))["review_notes"], [])
        original = self.pid
        path = self.root / "Harbor.S02E04.srt"
        path.write_text(SOURCE.replace("Freddy", "Ted"), encoding="utf-8")
        self.pid = s.import_project(path)["project"]["project_id"]
        self.ids = [e["entry_id"] for e in self.entries()]
        self.assertEqual(s.edit_context(self.req(inherit_from=original))["affected"], [3, 6])
        self.assertEqual(self.context()["records"][0]["inherited_from"]["project_id"], original)
        s.edit_context(self.req(record={**ADDRESS, "value": "magázás"}))
        batch = self.prepare(entry_ids=[self.ids[0], self.ids[2]])
        self.assertEqual([r["value"] for r in batch["context"]["records"]], ["magázás", "Piros"])
        result = s.submit_batch(self.submission(batch, [*TEXTS[:2], "- Igen, Red.\n- Kösz!"]))
        self.assertEqual(result["review_notes"][0]["code"], "glossary_review")
        original_records = s.get_context(original)["records"]
        self.assertEqual(next(r["value"] for r in original_records if r.get("start") == 1), "tegezés")

    def test_metadata_scene_boundaries_and_full_source_paging(self):
        s = self.service
        data = self.context()
        self.assertEqual([data["candidate"][k] for k in ("title", "year", "season", "episode")],
                         ["Harbor", 2025, 2, 3])
        self.assertEqual([r["start"] for r in data["suggestions"]], [1, 3, 5])
        cursor, entries = None, []
        while True:
            page = s.analyze_context(self.pid, limit=1, cursor=cursor)
            entries.extend(page["items"][0]["entries"])
            cursor = page["next_cursor"]
            if not cursor:
                break
        self.assertEqual([e["entry_id"] for e in entries], self.ids)
        scene = {**ADDRESS, "kind": "scene", "origin": "inference", "evidence_ids": [self.ids[0]]}
        for invalid in ({"end": 1}, {"start": True}, {"origin": "certain"}, {"evidence_ids": ["unknown"]},
                        {"source": ""}, {"aliases": "wrong"}, {"confidence": 1}):
            self.error("invalid_context", s.edit_context, self.req(records=[NAME, {**scene, **invalid}]))
        self.assertEqual(self.context()["records"], [])
        key = s.edit_context(self.req(record=scene))["record_ids"][0]
        self.assertEqual(self.context()["records"][0]["speaker"], "unknown")
        self.error("invalid_context", s.edit_context, self.req(record=scene))
        s.edit_entry(self.req(entry_id=self.ids[0], changes={"start_ms": 900}))
        self.assertTrue(self.context()["records"][0]["needs_review"])
        self.assertEqual(self.context()["suggestions"][0]["start_ms"], 1000)
        self.assertEqual(self.prepare()["units"][0]["source_entries"][0]["start_ms"], 900)
        moved = s.edit_context(self.req(record={**scene, "id": key, "start": 3, "end": 3}))
        self.assertEqual(moved["affected"], [1, 2, 3])
        self.assertEqual(s.edit_context(self.req(delete_id=key))["affected"], [3])
        self.assertEqual(s.context_history(self.pid)["items"][-1]["changes"], {key: None})
        self.assertEqual(self.context()["records"], [])

    def test_v2_backup_keeps_receipts_edits_and_prepared_work(self):
        s = self.service
        edit = self.req(entry_id=self.ids[-1], changes={"target_text": "Védett."})
        s.edit_entry(edit)
        batch = self.prepare()
        with closing(sqlite3.connect(s.store.database)) as con, con:
            from _schema_fixture import remove_m4
            remove_m4(con)
            con.execute("DROP VIEW hidden_projects")
            for table in ("placements", "library_nodes", "library", "proposals", "context_changes", "context_impacts"):
                con.execute(f"DROP TABLE {table}")
            con.execute("PRAGMA user_version=2")
        self.assertTrue(s.doctor()["migration_required"])
        self.assertEqual(self.entries()[-1]["target"]["text"], "Védett.")
        self.error("workspace_migration_required", s.edit_context, self.req(record=NAME))
        self.error("revision_conflict", s.migrate_workspace, 1)
        result = s.migrate_workspace(2)
        with closing(sqlite3.connect(result["backup"])) as backup:
            self.assertEqual(backup.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(backup.execute("SELECT text FROM translations").fetchone()[0], "Védett.")
        self.assertEqual(self.context()["records"], [])
        self.assertTrue(s.edit_entry(edit)["replayed"])
        s.submit_batch(self.submission(batch))
        self.assertEqual(self.entries()[-1]["target"]["text"], "Védett.")

    def test_analysis_cursor_tracks_source_but_not_story_edits(self):
        s = self.service
        cursor = s.analyze_context(self.pid, 1)["next_cursor"]
        s.edit_context(self.req(record=ADDRESS))
        self.assertEqual(s.analyze_context(self.pid, 1, cursor)["items"][0]["entries"][0]["ordinal"], 3)
        s.edit_entry(self.req(entry_id=self.ids[-1], changes={"end_ms": 20100}))
        self.error("invalid_cursor", s.analyze_context, self.pid, 1, cursor)

    def test_glossary_check_flags_unlisted_variants_until_human_review(self):
        s = self.service
        s.edit_context(self.req(record=NAME))
        submitted = s.submit_batch(self.submission(self.prepare(), [*TEXTS[:-1], "Vörössel beszéltem."]))
        self.assertEqual(len(submitted["review_notes"]), 1)
        self.assertEqual(self.context()["glossary_reviews"][0]["ordinals"], [6])
        s.edit_entry(self.req(entry_id=self.ids[-1], changes={"target_text": "Vörössel beszéltem.",
                                                             "review_state": "human_reviewed"}))
        self.assertEqual(self.context()["glossary_reviews"], [])

    def test_pending_comparisons_survive_unrelated_context_and_remember_applied_version(self):
        s = self.service
        s.edit_context(self.req(record=ADDRESS))
        batch = self.prepare(entry_ids=[self.ids[1]])
        key = s.submit_batch(self.submission(batch))["proposal_ids"][0]
        s.edit_context(self.req(record=NAME))
        auto = self.prepare()
        self.assertEqual(auto["units"][0]["entry_ids"], [self.ids[2]])
        s.submit_batch(self.submission(auto))
        s.decide_proposal(self.req(proposal_id=key, decision="accept"))
        self.assertEqual(self.entries()[0]["target"]["context_revision"], 1)
        self.assertEqual(self.entries()[2]["target"]["context_revision"], 2)
        self.assertTrue(s.validate(self.pid)["target_ready"])

    def test_scene_exception_and_stale_proposal_rejection(self):
        s = self.service
        s.edit_context(self.req(record=NAME))
        batch = self.prepare(entry_ids=[self.ids[2]])
        key = s.submit_batch(self.submission(batch))["proposal_ids"][0]
        result = s.edit_context(self.req(record={**NAME, "value": "Vörös", "scope": "scene", "start": 3, "end": 3}))
        self.assertEqual(result["affected"], [3])
        self.error("proposal_stale", s.decide_proposal, self.req(proposal_id=key, decision="accept"))
        s.decide_proposal(self.req(proposal_id=key, decision="reject"))
        new = self.prepare(entry_ids=[self.ids[2]])
        self.assertEqual([r["value"] for r in new["context"]["records"]], ["Vörös"])
        self.assertEqual([e["ordinal"] for e in new["units"][0]["context_after"]], [4, 5])

    def test_non_destructive_v2_backup_conflict_and_atomic_context_errors(self):
        s = self.service
        with closing(sqlite3.connect(s.store.database)) as con, con:
            from _schema_fixture import remove_m4
            remove_m4(con)
            con.execute("DROP VIEW hidden_projects")
            for table in ("placements", "library_nodes", "library", "proposals", "context_changes", "context_impacts"):
                con.execute(f"DROP TABLE {table}")
            con.execute("PRAGMA user_version=2")
        backup = s.store.root / "before-schema-v2.sqlite3"
        backup.write_bytes(b"owner")
        self.error("migration_backup_exists", s.migrate_workspace, 2)
        self.assertEqual(backup.read_bytes(), b"owner")
        self.assertEqual(s.doctor()["schema_version"], 2)
        self.assertEqual(len(self.entries()), 6)

    def test_cli_receipt_and_reopen(self):
        def run(*args):
            call = subprocess.run([sys.executable, "-S", "-m", "subtitle_translator.tool",
                                   "--workspace", str(self.service.store.root), "--json", *args],
                                  cwd=ROOT, capture_output=True, check=True)
            return json.loads(call.stdout)["data"]
        path = self.root / "edit.json"
        req = self.req(record=NAME)
        path.write_text(json.dumps(req), encoding="utf-8")
        self.assertEqual(run("context", "edit", "--request", str(path))["affected"], [3, 6])
        self.assertEqual(run("context", "get", "--project", self.pid)["context_revision"], 1)
        self.assertEqual(run("context", "history", "--project", self.pid)["total"], 1)
        self.assertEqual(run("context", "analyze", "--project", self.pid)["total"], 5)
        self.assertEqual(run("request", "receipt", "--request-id", req["request_id"])["state"], "completed")
