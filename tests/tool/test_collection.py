"""Synthetic model-free season, collection, and single subtitle coverage."""

import base64
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid
import zipfile

from subtitle_translator.project.errors import ProjectError
from subtitle_translator.project.service import ProjectService


def uid():
    return str(uuid.uuid4())


def subtitle(index):
    return f"1\n00:00:01,000 --> 00:00:03,000\nHello {index}!\n".encode()


def upload(name, raw):
    return {"name": name, "content_base64": base64.b64encode(raw).decode()}


class CollectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "season"
        self.folder.mkdir()
        self.reopen()

    def reopen(self):
        self.service = ProjectService(self.root / "db")

    def season(self, count):
        for index in reversed(range(1, count+1)):
            name = f"Élet.S02E{index}.{'eng.SDH' if index % 2 else 'en'}.srt"
            (self.folder / name).write_bytes(subtitle(index))
        return {"folder": str(self.folder), "kind": "season", "title": "Élet", "season": 2}

    def plan(self, req):
        plan = self.service.plan_import(req)
        self.assertTrue(plan["ready"], plan)
        return {**req, "plan_id": plan["plan_id"], "request_id": uid()}

    def error(self, code, call, *args):
        with self.assertRaises(ProjectError) as error:
            call(*args)
        self.assertEqual(error.exception.code, code)

    def test_preview_is_read_only_and_ordered(self):
        req = self.season(12)
        (self.folder / "Élet.S02E4.en.srt").unlink()
        plan = self.service.plan_import({**req, "expected_count": 14})
        self.assertEqual(plan["gaps"], [4, 13, 14])
        self.assertEqual([x["episode"] for x in plan["items"]], [i for i in range(1, 13) if i != 4])
        first, second = plan["items"][:2]
        self.assertEqual([first["source_language"], second["source_language"]], ["en", "en"])
        self.assertTrue(first["sdh"])
        self.assertIsNone(second["sdh"])
        self.assertFalse(any(second["sdh_evidence"].values()))
        self.assertEqual(self.service.plan_import(req)["gaps"], [4])
        self.assertFalse(self.service.store.root.exists())
        apply = self.plan(req)
        (self.folder / second["name"]).write_bytes(subtitle(33))
        self.error("revision_conflict", self.service.apply_import, apply)
        self.assertEqual(self.service.list_projects()["total"], 0)

    def test_atomic_per_item_recovery_preserves_order_at_eight(self):
        request = self.plan(self.season(20))
        place = self.service._place_import

        def crash(db, rid, state, item, pid):
            if item["episode"] == 8:
                raise InterruptedError()
            place(db, rid, state, item, pid)

        with patch.object(self.service, "_place_import", crash), self.assertRaises(ProjectError):
            self.service.apply_import(request)
        self.reopen()
        pending = self.service.receipt(request["request_id"])
        self.assertEqual(pending["state"], "pending")
        self.assertEqual(len(pending["result"]["items"]), 7)
        self.assertEqual(self.service.list_projects()["total"], 7)
        result = self.service.apply_import(request)
        self.reopen()
        library = self.service.get_library()
        self.assertEqual(len(result["project_ids"]), 20)
        self.assertEqual(result["project_ids"][:7], pending["result"]["project_ids"])
        self.assertEqual(library["queue"]["project_ids"], result["project_ids"])
        self.assertEqual(len(library["nodes"]), 22)
        self.assertTrue(all(p["node_id"] for p in library["projects"]))
        self.assertTrue(self.service.apply_import(request)["replayed"])
        self.error("request_id_conflict", self.service.apply_import, {**request, "title": "Másik"})

    def test_files_conflicts_resolution_and_reselection(self):
        files = [upload("Őz.S01E02.eng.srt", subtitle(2)), upload("Őz.S01E02.hu.srt", subtitle(4)),
                 upload("Őz.S01E03.en.srt", subtitle(2)), upload("Őz.S01E04.en.srt", b"broken")]
        req = dict(files=files, kind="season", title="Őz", source_language="en", queue=False)
        plan = self.service.plan_import(req)
        self.assertFalse(plan["ready"])
        self.assertIn("duplicate_number", plan["items"][1]["blockers"])
        self.assertIn("language_mismatch", plan["items"][1]["blockers"])
        self.assertIn("duplicate_content", plan["items"][2]["blockers"])
        self.assertIn("invalid_subtitle", plan["items"][3]["blockers"])
        self.error("import_conflict", self.service.apply_import, {**req, "plan_id": plan["plan_id"]})
        overrides = [dict(index=1, action="variant", variant="Vágat", source_language="en"),
                     dict(index=2, action="skip"), dict(index=3, action="skip")]
        result = self.service.apply_import(self.plan({**req, "overrides": overrides}))
        self.assertEqual(len(result["project_ids"]), 2)
        self.assertEqual(len(self.service.get_library()["nodes"]), 3)
        new = {**req, "files": [upload("Őz.S01E02.other.en.srt", subtitle(2))]}
        match = self.service.plan_import(new)["items"][0]
        self.assertIn("existing_placement", match["blockers"])
        self.assertIn("duplicate_content", match["blockers"])
        reuse = dict(index=0, action="reuse", project_id=result["project_ids"][0])
        different = {**new, "files": [upload("Other.srt", subtitle(2))], "overrides": [reuse]}
        self.assertEqual(self.service.plan_import(different)["items"][0]["episode"], 2)
        repeated = self.service.apply_import(self.plan(different))
        self.assertEqual(repeated["project_ids"], result["project_ids"][:1])
        self.assertEqual(self.service.list_projects()["total"], 2)

    def test_strict_browser_basenames_and_mixed_destinations(self):
        for name in ("../outside.srt", "x\\outside.srt", "C:outside.srt", "other.txt"):
            self.error("invalid_request", self.service.plan_import, {"files": [upload(name, subtitle(1))]})
        film = self.service.apply_import(self.plan({"files": [upload("Film.srt", subtitle(1))],
                                                     "kind": "film", "title": "Film", "queue": False}))
        node = self.service.get_library()["nodes"][0]["id"]
        inputs = [upload("Another.srt", subtitle(2)), upload("Separate.srt", subtitle(3))]
        selection = self.plan({"kind": "single", "files": inputs,
                               "overrides": [{"index": 0, "node_id": node, "variant": "V2", "action": "variant"},
                                             {"index": 1, "node_id": None}]})
        other, single = self.service.apply_import(selection)["project_ids"]
        mapping = {p["project_id"]: p["node_id"] for p in self.service.get_library()["projects"]}
        self.assertEqual(mapping, {film["project_ids"][0]: node, other: node, single: None})

    def edit(self, pid, text, **changes):
        entries = self.service.list_entries(pid)
        self.service.edit_entry(dict(project_id=pid, request_id=uid(), expected_project_revision=entries["revision"],
                                     entry_id=entries["items"][0]["entry_id"],
                                     changes=dict(target_text=text, review_state="human_reviewed", **changes)))

    def translate(self, req):
        ids = self.service.apply_import(self.plan(req))["project_ids"]
        for index, pid in enumerate(ids, 1):
            batch = self.service.prepare_batch(dict(project_id=pid, request_id=uid(),
                                                   expected_project_revision=self.service.status(pid)["project"]["revision"]))["batch"]
            unit = batch["units"][0]
            args = {k: batch[k] for k in ("batch_id", "expected_project_revision", "source_sha256", "context_revision")}
            self.service.submit_batch(dict(**args, request_id=uid(), translations=[dict(unit_id=unit["unit_id"],
                entries=[dict(entry_id=unit["writable_entry_ids"][0], text=f"Szia {index}!",
                              state="translated", review_state="agent_reviewed")])]))
        return ids

    def delivery(self, ids, kind="zip"):
        status = self.service.delivery_status(dict(project_ids=ids))
        return dict(project_ids=ids, kind=kind, snapshot=status["snapshot"], request_id=uid())

    def test_delivery_edits_archive_and_receipt(self):
        ids = self.translate(self.season(20))
        self.assertEqual(self.service.get_library()["queue"]["completed"], 20)
        request = self.delivery(ids)
        result = self.service.publish_delivery(request)
        self.assertTrue(result["zip_ready"])
        self.assertEqual(result["files"], 20)
        self.assertTrue(self.service.publish_delivery(request)["replayed"])
        self.reopen()
        download = {k: request[k] for k in ("project_ids", "kind", "snapshot")}
        name, raw = self.service.delivery_download(download)
        self.assertTrue(name.endswith(".zip"))
        self.assertEqual(raw, Path(result["zip_path"]).read_bytes())
        old = result["items"][0]
        self.assertEqual(self.service.receipt(old["export_id"])["state"], "completed")
        self.edit(ids[0], "Helló!", start_ms=1200)
        self.assertEqual(self.service.get_library()["queue"]["completed"], 20)
        status = self.service.delivery_status(dict(project_ids=ids))
        self.assertEqual((status["translated"], status["ready"], status["files"], status["zip_ready"]),
                         (20, 20, 19, False))
        self.assertEqual(status["items"][0]["reason"], "file_stale")
        self.error("revision_conflict", self.service.delivery_download, download)
        current = self.service.publish_delivery(self.delivery(ids))
        self.assertNotEqual(current["zip_path"], result["zip_path"])
        self.assertNotEqual(current["items"][0]["path"], old["path"])
        self.assertEqual(current["items"][1:], result["items"][1:])
        self.assertIn(b"00:00:01,200", Path(current["items"][0]["path"]).read_bytes())
        self.assertIn(b"00:00:01,000", Path(old["path"]).read_bytes())
        self.assertEqual(self.service.receipt(request["request_id"])["result"]["zip_path"], result["zip_path"])
        manifest = json.loads(Path(current["manifest_path"]).read_bytes())
        self.assertEqual(manifest["items"][0]["changed_timings"], 1)
        self.assertEqual(manifest["items"][0]["reviewed"], {"human_reviewed": 1})
        self.assertEqual(manifest["items"][1]["reviewed"], {"agent_reviewed": 1})
        self.assertTrue({"source", "saved", "exported"} <= set(manifest["items"][0]["readability"]))

    def test_film_variants_preserve_selection_order_and_safe_names(self):
        files = [upload("ŐsFilm.en.srt", subtitle(i)) for i in [3, 1, 2]]
        req = dict(kind="collection", files=files, title="Filmek", overrides=[
            dict(index=0, title="Film", sdh=True),
            dict(index=1, title="Film", action="variant", variant="../Másik vágat"),
            dict(index=2, title="Második film", target_language="fr")])
        ids = self.translate(req)
        self.assertEqual([self.service.list_entries(pid)["items"][0]["source_text"] for pid in ids],
                         ["Hello 3!", "Hello 1!", "Hello 2!"])
        result = self.service.publish_delivery(self.delivery(ids))
        manifest_raw = Path(result["manifest_path"]).read_text(encoding="utf-8")
        manifest = json.loads(manifest_raw)
        self.assertEqual(manifest["project_ids"], ids)
        self.assertEqual(manifest["entry_count"], 3)
        self.assertNotIn(str(self.root), manifest_raw)
        self.assertNotIn("Hello 3!", manifest_raw)
        self.assertNotIn("Szia 1!", manifest_raw)
        with zipfile.ZipFile(result["zip_path"]) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(z.namelist(), [i["filename"] for i in manifest["items"]])
            self.assertEqual(len(set(z.namelist())), 3)
            self.assertIn("SDH", z.namelist()[0])
            self.assertIn("Másik", z.namelist()[1])
            self.assertIn("fr.srt", z.namelist()[2])
            for name, item in zip(z.namelist(), result["items"]):
                self.assertNotRegex(name, r"[\\/:]|\.\.")
                self.assertTrue(name.endswith(".srt"))
                self.assertEqual(z.read(name), Path(item["path"]).read_bytes())
        self.service.edit_library(dict(action="queue", expected_revision=self.service.get_library()["revision"],
                                       request_id=uid(), project_ids=ids[::-1]))
        self.assertFalse(self.service.delivery_status(dict(project_ids=ids))["zip_ready"])
        self.assertEqual(self.service.delivery_status(dict(project_ids=ids[::-1]))["files"], 3)

    def test_repair_corrupted_file_and_zip_without_overwriting(self):
        ids = self.translate({"files": [upload("One.srt", subtitle(1))]})
        first = self.service.publish_delivery(self.delivery(ids, "file"))
        dest = Path(first["items"][0]["path"])
        self.assertEqual(self.service.delivery_download(dict(kind="file", project_ids=ids, snapshot=first["snapshot"]))[1],
                         dest.read_bytes())
        dest.write_bytes(b"corrupt")
        self.assertEqual(self.service.delivery_status(dict(project_ids=ids))["files"], 0)
        fixed = self.service.publish_delivery(self.delivery(ids))
        self.assertEqual(dest.read_bytes(), b"corrupt")
        self.assertNotEqual(fixed["items"][0]["path"], str(dest))
        Path(fixed["zip_path"]).unlink()
        self.assertFalse(self.service.delivery_status(dict(project_ids=ids))["zip_ready"])
        again = self.service.publish_delivery(self.delivery(ids))
        self.assertNotEqual(fixed["zip_path"], again["zip_path"])
        self.assertEqual(fixed["items"], again["items"])

    def test_zip_interruption_and_revision_race(self):
        from subtitle_translator.project import delivery
        ids = self.translate(self.season(2))
        req = self.delivery(ids)
        atomic = delivery._atomic_create

        def abort(path, raw):
            if path.suffix == ".zip":
                raise OSError("no space")
            atomic(path, raw)

        with patch.object(delivery, "_atomic_create", abort), self.assertRaises(ProjectError):
            self.service.publish_delivery(req)
        self.reopen()
        self.assertEqual(self.service.receipt(req["request_id"])["state"], "pending")
        self.assertFalse(self.service.delivery_status(dict(project_ids=ids))["zip_ready"])
        self.assertTrue(self.service.publish_delivery(req)["zip_ready"])
        req = self.delivery(ids[::-1])
        build = delivery._make_zip

        def edit_during_zip(files):
            self.edit(ids[0], "Javítás.")
            return build(files)

        with patch.object(delivery, "_make_zip", edit_during_zip):
            self.error("revision_conflict", self.service.publish_delivery, req)
        self.reopen()
        self.assertFalse(self.service.delivery_status(dict(project_ids=ids[::-1]))["zip_ready"])
        self.assertEqual(self.service.delivery_status(dict(project_ids=ids))["files"], 1)

    def test_incomplete_and_failed_export_cannot_publish(self):
        source = self.folder / "Cím.srt"
        source.write_bytes(subtitle(1))
        ids = self.service.apply_import(self.plan(dict(paths=[str(source)], kind="single")))["project_ids"]
        self.error("translation_incomplete", self.service.publish_delivery, self.delivery(ids, "file"))
        self.edit(ids[0], "Szia!")
        req = self.delivery(ids, "file")
        with patch("subtitle_translator.project.service._atomic_create", side_effect=OSError("no space")):
            with self.assertRaises(ProjectError):
                self.service.publish_delivery(req)
        self.reopen()
        self.assertEqual(self.service.get_library()["queue"]["completed"], 1)
        self.assertEqual(self.service.receipt(req["request_id"])["state"], "pending")
        self.assertEqual(self.service.delivery_status(dict(project_ids=ids))["files"], 0)
        item = self.service.publish_delivery(req)["items"][0]
        self.assertTrue(item["file_ready"])
        self.assertEqual(item["request_id"], req["request_id"])
        self.assertEqual(source.read_bytes(), subtitle(1))

    def test_archive_collision_and_old_receipts_do_not_overwrite(self):
        ids = self.translate(self.season(2))
        req = self.delivery(ids)
        directory = self.service.store.root / "deliveries"
        directory.mkdir()
        reserved = directory / (req["request_id"] + ".zip")
        reserved.write_bytes(b"occupied")
        self.error("export_output_changed", self.service.publish_delivery, req)
        self.assertEqual(reserved.read_bytes(), b"occupied")
        fresh = self.service.publish_delivery(self.delivery(ids))
        self.assertTrue(fresh["zip_ready"])
        dest = Path(fresh["items"][0]["path"])
        dest.write_bytes(b"broken")
        self.assertFalse(self.service.delivery_status(dict(project_ids=ids))["zip_ready"])
        repaired = self.service.publish_delivery(self.delivery(ids))
        self.assertNotEqual(fresh["zip_request_id"], repaired["zip_request_id"])
        self.assertEqual(fresh["items"][1], repaired["items"][1])
        self.assertEqual(dest.read_bytes(), b"broken")
