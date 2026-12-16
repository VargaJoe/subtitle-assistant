"""Library hierarchy, recovery, migration and live context on synthetic subtitles."""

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
00:00:01,000 --> 00:00:03,000
Good morning, Red!

2
00:00:09,000 --> 00:00:11,000
It's cold.

3
00:00:20,000 --> 00:00:22,000
Welcome back, Red!
"""
NAME = dict(kind="nickname", key="Red", value="Piros", source="Style guide", origin="human")
PAIR = dict(source_language="en", target_language="hu")


class LibraryTests(unittest.TestCase):
    def setUp(self):
        base = ROOT / ".local" / "library-tests"
        base.mkdir(parents=True, exist_ok=True)
        folder = tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.s = ProjectService(self.root / "work")
        self.path = self.root / "Harbor.S02E01.srt"
        self.path.write_text(SOURCE, encoding="utf-8")

    def error(self, code, function, *args, **kwargs):
        with self.assertRaises(ProjectError) as raised:
            function(*args, **kwargs)
        self.assertEqual(raised.exception.code, code)

    def edit(self, action, **kwargs):
        return self.s.edit_library(dict(action=action, request_id=str(uuid.uuid4()),
                                        expected_revision=self.s.get_library()["revision"], **kwargs))

    def node(self, kind, parent_id=None, **kwargs):
        return self.edit("create", kind=kind, name=kind, parent_id=parent_id, **kwargs)["node_id"]

    def req(self, pid, **kwargs):
        return dict(project_id=pid, expected_project_revision=self.s.status(pid)["project"]["revision"], **kwargs)

    def place(self, pid, node_id, **kwargs):
        return self.edit("project", **self.req(pid, node_id=node_id, **kwargs))

    def subtitle(self, node_id=None, target_language="hu"):
        pid = self.s.import_project(self.path, target_language=target_language)["project"]["project_id"]
        if node_id:
            self.place(pid, node_id)
        return pid

    def rule(self, node_id, **kwargs):
        return self.edit("context", node_id=node_id, **PAIR, record=dict(NAME, **kwargs))["record_id"]

    def manual(self, pid, n=0):
        entry = self.s.list_entries(pid)["items"][n]
        self.s.edit_entry(self.req(pid, entry_id=entry["entry_id"],
                                   changes={"target_text": "Kézi javítás.", "review_state": "human_reviewed"}))
        return entry["entry_id"]

    def records(self, pid):
        return self.s.get_context(pid)["records"]

    def test_collection_order_project_edit_and_receipt_replay(self):
        self.assertFalse(self.s.store.database.exists())
        self.assertEqual(self.s.get_library()["revision"], 0)
        self.assertFalse(self.s.store.database.exists())
        collection = self.node("collection")
        film, series = self.node("film", collection), self.node("series", collection)
        stale = dict(request_id=str(uuid.uuid4()), expected_revision=3, action="update",
                     node_id=series, name="Harbor", position=1)
        self.s.edit_library(stale)
        self.assertTrue(self.s.edit_library(stale)["replayed"])
        self.error("request_id_conflict", self.s.edit_library, dict(stale, name="Other"))
        self.error("revision_conflict", self.s.edit_library, dict(stale, request_id=str(uuid.uuid4())))
        nodes = {n["id"]: n for n in self.s.get_library()["nodes"]}
        self.assertEqual((nodes[series]["name"], nodes[series]["position"], nodes[film]["position"]), ("Harbor", 1, 2))
        season = self.node("season", series, number=0)
        episode = self.node("episode", season, number=3)
        pid = self.subtitle()
        self.place(pid, episode, name="Commentary", source_language="fr")
        project = self.s.status(pid)["project"]
        self.assertEqual((project["name"], project["source_language"]), ("Commentary", "fr"))
        self.error("invalid_request", self.place, pid, series)
        self.error("invalid_request", self.edit, "update", node_id=series, parent_id=episode)
        self.error("invalid_request", self.edit, "update", node_id=film, number=1)
        self.error("invalid_request", self.edit, "update", node_id=series, position=True)
        self.error("invalid_request", self.edit, "update", node_id=series, name=" ")
        self.error("invalid_request", self.edit, "project", **self.req(pid))
        self.error("revision_conflict", self.edit, "project", project_id=pid, expected_project_revision=1, name="Lost")
        self.assertEqual(self.s.status(pid)["project"], project)

    def test_trash_restore_and_disband_preserve_independent_data(self):
        collection = self.node("collection")
        film = self.node("film", collection)
        first, second = self.subtitle(film), self.subtitle(film)
        cue = self.manual(first)
        self.error("language_change_conflict", self.place, first, None, target_language="fr")
        self.place(first, film, name="Cinema version")
        self.edit("trash", project_id=second)
        self.edit("trash", node_id=collection)
        self.assertEqual(self.s.list_projects()["total"], 0)
        self.error("project_not_found", self.s.status, first)
        self.error("library_conflict", self.edit, "restore", project_id=second)
        self.error("library_conflict", self.edit, "restore", node_id=film)
        self.edit("restore", node_id=collection)
        self.assertEqual(self.s.list_projects()["total"], 1)
        self.edit("disband", node_id=collection)
        files = {r["project_id"]: r for r in self.s.get_library()["projects"]}
        self.assertTrue(files[second]["deleted"])
        self.assertFalse(files[first]["deleted"])
        self.assertIsNone(files[first]["node_id"])
        self.assertIsNone(files[second]["node_id"])
        self.edit("restore", project_id=second)
        self.assertEqual(self.s.list_projects()["total"], 2)
        self.assertEqual(self.s.list_entries(first)["items"][0]["target"]["text"], "Kézi javítás.")
        self.assertIsNone(self.s.list_entries(second)["items"][0]["target"])
        self.assertTrue(self.s.entry_history(first, cue)["items"])
        archived = self.root / "original.srt"
        self.s.export_project(first, archived, variant="original")
        self.assertEqual(archived.read_bytes(), self.path.read_bytes())
        self.assertEqual(self.path.read_text(encoding="utf-8"), SOURCE)

    def test_shared_precedence_future_members_and_cross_language_isolation(self):
        root = self.node("collection")
        series, film = self.node("series", root), self.node("film", root)
        season = self.node("season", series)
        episode = self.node("episode", season)
        root_id = self.rule(root)
        season_id = self.rule(season, value="Rőti")
        movie = self.subtitle(film)
        alt = self.subtitle(film)
        other = self.subtitle(film, target_language="it")
        pid = self.subtitle(episode)
        self.assertEqual(self.records(other), [])
        self.assertEqual(self.records(pid)[0]["id"], season_id)
        self.assertEqual(self.records(movie)[0]["id"], root_id)
        self.assertEqual(self.records(alt)[0]["id"], root_id)
        self.error("shared_context_protected", self.s.edit_context, self.req(pid, delete_id=season_id))
        self.error("shared_context_protected", self.s.edit_context,
                   self.req(pid, record=dict(NAME, id=season_id, scope="episode")))
        self.error("invalid_context", self.rule, season, value="Other")
        self.error("invalid_context", self.rule, film, start=1)
        self.error("invalid_context", self.rule, film, evidence_ids=["cue"])
        self.error("language_change_conflict", self.place, self._with_local(pid), None, target_language="it")
        prepared = self.s.prepare_batch(self.req(pid))["batch"]
        self.assertEqual([u["context_ids"] for u in prepared["units"]], [
            [next(r["id"] for r in self.records(pid) if r["scope"] == "scene")], [], [season_id]])
        self.rule(root, id=root_id, value="Vörös")
        self.assertEqual(self.s.get_batch(prepared["batch_id"])["batch"]["state"], "prepared")
        self.assertEqual(self.records(movie)[0]["value"], "Vörös")
        self.assertEqual(self.records(alt)[0]["value"], "Vörös")
        self.edit("context", node_id=season, **PAIR, delete_id=season_id)
        self.assertEqual(self.s.get_batch(prepared["batch_id"])["batch"]["state"], "stale")
        self.assertEqual(self.s.get_context(pid)["last_affected"], [3])
        self.assertEqual(self.s.prepare_batch(self.req(pid))["batch"]["units"][2]["context_ids"], [root_id])

    def _with_local(self, pid):
        self.s.edit_context(self.req(pid, record=dict(NAME, value="Rőt", scope="scene", start=1, end=1)))
        return pid

    def test_season_translation_resume_and_separate_exports(self):
        series = self.node("series")
        season = self.node("season", series, number=1)
        pids = [self.subtitle(self.node("episode", season, number=n)) for n in range(1, 4)]
        key = self.rule(series)
        self.edit("update", node_id=series, name="Harbor")
        self.assertEqual(self.records(pids[0])[0]["shared_from"]["name"], "Harbor")
        self._with_local(pids[1])
        self.edit("queue", project_ids=pids)
        for index, pid in enumerate(pids):
            self.assertEqual(self.s.get_library()["queue"]["current_project_id"], pid)
            batch = self.s.prepare_batch(self.req(pid))["batch"]
            if index == 1:
                self.edit("pause")
                self.s = ProjectService(self.s.store.root)
                self.assertEqual(self.s.get_library()["queue"]["state"], "paused")
                self.edit("resume")
                batch = self.s.get_batch(self.s.job_status(pid)["batch_id"])["batch"]
            names = {r["id"]: r["value"] for r in batch["context"]["records"]}
            self.assertEqual(batch["units"][2]["context_ids"], [key])
            first = names[batch["units"][0]["context_ids"][0]]
            self.assertEqual(first, "Rőt" if index == 1 else "Piros")
            texts = [f"Jó reggelt, {first}!", "Hideg van.", "Üdv újra, Piros!"]
            request = {k: batch[k] for k in ("batch_id", "source_sha256", "expected_project_revision", "context_revision")}
            request["translations"] = [
                {"unit_id": u["unit_id"], "entries": [{"entry_id": u["writable_entry_ids"][0], "text": text,
                                                       "state": "translated", "review_state": "agent_reviewed"}]}
                for u, text in zip(batch["units"], texts)]
            self.assertEqual(self.s.submit_batch(request)["remaining"], 0)
            dest = self.root / f"demo-{index}.hu.srt"
            self.s.export_project(pid, dest, variant="target")
            output = dest.read_text(encoding="utf-8")
            self.assertIn(texts[0], output)
            self.assertEqual([s for s in output.splitlines() if "-->" in s],
                             [s for s in SOURCE.splitlines() if "-->" in s])
        self.assertEqual(self.s.get_library()["queue"]["state"], "completed")
        self.assertEqual(self.path.read_text(encoding="utf-8"), SOURCE)

    def test_shared_changes_recheck_only_matching_protected_cues_and_restore(self):
        series = self.node("series")
        episode = self.node("episode", series)
        pid = self.subtitle(episode)
        for n in range(3):
            self.manual(pid, n)
        self.assertEqual(self.s.get_library()["projects"][0]["completed_entries"], 3)
        key = self.rule(series)
        rows = self.s.list_entries(pid)["items"]
        self.assertEqual([r["stale_reasons"] for r in rows], [["context"], [], ["context"]])
        self.assertTrue(all(r["target"]["protected"] and r["target"]["text"] == "Kézi javítás." for r in rows))
        self.assertEqual(self.s.get_library()["projects"][0]["completed_entries"], 1)
        self.edit("trash", node_id=episode)
        self.rule(series, id=key, value="Vörös")
        self.edit("restore", node_id=episode)
        self.assertEqual(self.records(pid)[0]["value"], "Vörös")
        self.assertEqual(self.records(pid)[0]["shared_from"]["node_id"], series)
        self.place(pid, None)
        self.assertEqual(self.records(pid), [])
        self.assertTrue(self.s.list_entries(pid)["items"][0]["target"]["protected"])

    def test_moving_a_season_changes_ancestor_context_and_keeps_local_decisions(self):
        first, second = self.node("series"), self.node("series")
        season = self.node("season", first)
        episode = self.node("episode", season)
        pid = self._with_local(self.subtitle(episode))
        self.rule(first, kind="tone", key="tone", value="warm")
        self.rule(second, kind="tone", key="tone", value="formal")
        self.edit("update", node_id=season, parent_id=second, number=2)
        self.assertEqual({r["value"] for r in self.records(pid)}, {"formal", "Rőt"})
        self.edit("trash", node_id=first)
        self.assertEqual(self.s.list_projects()["total"], 1)

    def test_schema_three_migration_preserves_receipts_local_context_and_edits(self):
        pid = self._with_local(self.subtitle())
        cue = self.manual(pid)
        old = self.s.list_entries(pid)
        context = self.s.get_context(pid)
        with closing(sqlite3.connect(self.s.store.database)) as db, db:
            from _schema_fixture import remove_m4
            remove_m4(db)
            db.execute("DROP VIEW hidden_projects")
            for table in ("placements", "library_nodes", "library"):
                db.execute(f"DROP TABLE {table}")
            db.execute("PRAGMA user_version=3")
            receipt = db.execute("SELECT request_id FROM requests WHERE operation='entry.edit'").fetchone()[0]
        self.error("workspace_migration_required", self.s.get_library)
        self.error("workspace_migration_required", self.s.edit_library, {"action": "stop", "expected_revision": 0})
        self.assertEqual(self.s.list_projects()["total"], 1)
        result = self.s.migrate_workspace(3)
        self.assertEqual(result["schema_version"], 5)
        with closing(sqlite3.connect(result["backup"])) as backup:
            self.assertEqual(backup.execute("PRAGMA user_version").fetchone()[0], 3)
            self.assertEqual(backup.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(self.s.list_entries(pid), old)
        self.assertEqual(self.s.get_context(pid), context)
        self.assertEqual(self.s.receipt(receipt)["operation"], "entry.edit")
        self.assertIsNone(self.s.get_library()["projects"][0]["node_id"])
        self.assertTrue(self.s.entry_history(pid, cue)["items"])

    def test_cli_loads_a_saved_request_and_reads_back_the_same_item(self):
        path = self.root / "create.json"
        path.write_text(json.dumps(dict(action="create", kind="film", name="Kikötő",
                                        expected_revision=0, request_id=str(uuid.uuid4()))), encoding="utf-8")

        def cli(*args):
            command = [sys.executable, "-S", "-m", "subtitle_translator.tool", "library", *args,
                       "--workspace", str(self.s.store.root), "--json"]
            return json.loads(subprocess.check_output(command, cwd=ROOT, text=True))["data"]

        created = cli("edit", "--request", str(path))
        self.assertEqual(cli("get")["nodes"][0]["id"], created["node_id"])
        self.assertTrue(cli("edit", "--request", str(path))["replayed"])


if __name__ == "__main__":
    unittest.main()
