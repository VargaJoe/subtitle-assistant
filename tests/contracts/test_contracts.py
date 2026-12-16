"""Formal published contracts, separate from the dependency-free tool suite.

Install the optional [contracts] extra to run these checks.
"""

import json
from pathlib import Path
import tempfile
import unittest

from jsonschema import Draft202012Validator
from openapi_spec_validator import OpenAPIV31SpecValidator

from subtitle_translator.project.http_api import OPERATIONS, _dispatch
from subtitle_translator.project.service import ProjectService


ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "docs/schemas/tool-v1.schema.json"
OPENAPI_PATH = ROOT / "docs/schemas/tool-v1.openapi.json"
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def validator(definition):
    return Draft202012Validator({"$defs": SCHEMA["$defs"], "$ref": "#/$defs/" + definition})


class ContractTests(unittest.TestCase):
    def test_json_schema_and_openapi_are_valid_standard_documents(self):
        Draft202012Validator.check_schema(SCHEMA)
        document = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
        OpenAPIV31SpecValidator(document, base_uri=OPENAPI_PATH.as_uri()).validate()

    def test_runtime_capabilities_match_the_published_contract(self):
        # No workspace or database is created by capabilities discovery.
        data = ProjectService(ROOT / "temp/contract-capabilities").capabilities()
        validator("Capabilities").validate(data)
        document = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
        self.assertEqual(document["info"]["version"], data["api_version"])
        requests = SCHEMA["$defs"]["OperationRequest"]["oneOf"]
        self.assertCountEqual([r["properties"]["operation"]["const"] for r in requests], data["operations"])
        self.assertCountEqual(SCHEMA["$defs"]["OperationName"]["enum"], data["operations"])
        self.assertCountEqual(OPERATIONS, data["operations"])
        for version in (1, 2, 3, 4):
            validator("MigrationArguments").validate({"expected_version": version})
        self.assertFalse(validator("MigrationArguments").is_valid({"expected_version": 5}))

    def test_workflow_contract_on_real_envelopes(self):
        import uuid
        with tempfile.TemporaryDirectory() as tmp:
            # Match serve_api's canonical root even when TEMP uses a Windows 8.3 alias.
            root = Path(tmp).resolve()
            (root / "Demo.S01E01.en.srt").write_text("1\n00:00:01,000 --> 00:00:03,000\nSunny.\n")
            service = ProjectService(root/"workspace")

            def call(operation, *, expect_success=True, **args):
                validator("OperationRequest").validate(dict(operation=operation, arguments=args))
                result = _dispatch(service, operation, args, root)
                validator("Success" if result["ok"] else "Failure").validate(result)
                self.assertEqual(result["ok"], expect_success, (operation, result.get("error")))
                if "request_id" in args:
                    self.assertEqual(result["request_id"], args["request_id"])
                return result

            source = dict(kind="season", folder=tmp, title="Weather", season=1)
            self.assertTrue(call("collection.plan", **source)["data"]["ready"])
            state = call("workflow.start", source=source, parts=1, request_id=str(uuid.uuid4()))["data"]
            packet = call("workflow.packet", part=1)["data"]
            self.assertEqual(packet["ticket"], state["ticket"])
            self.assertTrue(call("workflow.analyze", ticket=state["ticket"], part=1,
                                 scenes=[dict(start=1, value="Sunshine.")])["ok"])
            batch = call("workflow.resume", ticket=state["ticket"], story="A sunny day.")["data"]["batch_id"]
            call("workflow.draft", expect_success=False, request_id=str(uuid.uuid4()),
                 batch_id=batch, part=1, answer="2 Nap.")
            self.assertTrue(call("workflow.draft", batch_id=batch, part=1, answer="1 Napsütés.")["ok"])
            self.assertTrue(call("workflow.resume", batch_id=batch, reviewed=True)["data"]["zip_ready"])
            self.assertTrue(call("workflow.verify", folder=tmp)["data"]["verified"])
            self.assertTrue(call("delivery.status", project_ids=state["project_ids"])["data"]["zip_ready"])
            self.assertEqual(call("review.report", project_id=state["current_project_id"])["data"]["summary"]["blocking"], 0)
            self.assertTrue(call("proofread.start", run_id=state["run_id"])["ok"])
            self.assertEqual(call("proofread.status")["data"]["completed"], 0)
            fields = dict(actor="Second reader", index=1, part=1)
            packet = call("proofread.packet", **fields)["data"]
            answer = dict(**fields, ticket=packet["ticket"], answer="1 style Süt a nap.")
            self.assertEqual(call("proofread.check", **answer)["data"]["changes"], 1)
            self.assertTrue(call("proofread.submit", **answer, reviewed=True,
                                 request_id=str(uuid.uuid4()))["data"]["complete"])
            self.assertEqual(call("proofread.changes", reason="style")["data"]["total"], 1)
            self.assertTrue(call("workflow.resume")["data"]["zip_ready"])
            self.assertEqual(call("workflow.verify", folder=tmp)["data"]["proofreading"]["changes"], 1)

    def test_closed_library_actions(self):
        project = "prj_" + "a" * 32
        node = "node_" + "b" * 32
        record = {"kind": "name", "key": "Alice", "value": "Alíz", "origin": "human", "source": "Style guide"}
        context = {"action": "context", "node_id": node, "source_language": "en", "target_language": "hu"}
        edit = {"action": "project", "project_id": project, "expected_project_revision": 1}
        valid = [
            {"action": "create", "kind": "season", "parent_id": node, "number": 0, "name": "Specials"},
            {"action": "update", "node_id": node, "position": 1, "number": None},
            {**edit, "node_id": None, "source_language": "de"},
            {"action": "trash", "project_id": project},
            {"action": "restore", "node_id": node},
            {"action": "disband", "node_id": node},
            {**context, "delete_id": "ctx_1"},
            {**context, "record": {**record, "id": "ctx_1"}},
            {"action": "queue", "project_ids": [project]},
            {"action": "pause"}, {"action": "resume"}, {"action": "stop"},
        ]
        invalid = [
            {"action": "create", "kind": "collection", "name": "a" * 241},
            {"action": "create", "kind": "episode", "name": "Pilot", "parent_id": node, "number": -1},
            {"action": "create", "kind": "episode", "name": "Pilot"},
            {"action": "create", "kind": "collection", "name": "Demo", "parent_id": node},
            {"action": "update", "node_id": node},
            {"action": "update", "node_id": node, "number": 1000000},
            {"action": "update", "node_id": node, "position": 0},
            {"action": "project", "project_id": project, "node_id": node},
            edit,
            {"action": "trash", "project_id": project, "node_id": node},
            {"action": "restore"},
            {"action": "disband", "project_id": project},
            {**context, "record": record, "delete_id": "ctx_1"},
            {**context, "record": {**record, "kind": "scene"}},
            {**context, "record": {**record, "scope": "series"}},
            {**context, "record": {**record, "evidence_ids": []}},
            {"action": "queue", "project_ids": []},
            {"action": "queue", "project_ids": [project, project]},
            {"action": "stop", "project_ids": [project]},
            {"action": "stop", "expected_revision": -1},
        ]
        schema = validator("LibraryEditArguments")
        for request in valid:
            with self.subTest(valid=request):
                schema.validate({"expected_revision": 0, **request})
                self.assertFalse(schema.is_valid(request))
        for request in invalid:
            with self.subTest(invalid=request):
                self.assertFalse(schema.is_valid({"expected_revision": 0, **request}))

    def test_library_and_shared_context_round_trip(self):
        location = ROOT / ".local" / "contract-tests"
        location.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=location) as directory:
            path = Path(directory).resolve()
            service = ProjectService(path / "workspace")

            def invoke(operation, result_type, **arguments):
                validator("OperationRequest").validate({"operation": operation, "arguments": arguments})
                response = _dispatch(service, operation, arguments, path)
                self.assertTrue(response["ok"], response)
                validator("Success").validate(response)
                validator(result_type).validate(response["data"])
                return response["data"]

            def edit(action, **arguments):
                return invoke("library.edit", "LibraryEditResult", action=action,
                              expected_revision=service.get_library()["revision"], **arguments)

            self.assertEqual(invoke("library.get", "Library")["projects"], [])
            source = path / "source.srt"
            source.write_text("1\n00:00:01,001 --> 00:00:02,777\nHello, Alice!\n", encoding="utf-8")
            project = service.import_project(source)["project"]
            validator("Project").validate(project)
            pid = project["project_id"]
            node = edit("create", kind="film", name="Demo")["node_id"]
            edit("project", project_id=pid, expected_project_revision=project["revision"], node_id=node)
            record = {"kind": "name", "key": "Alice", "value": "Alíz", "origin": "human", "source": "Style guide"}
            edit("context", node_id=node, source_language="en", target_language="hu", record=record)
            edit("queue", project_ids=[pid])
            library = invoke("library.get", "Library")
            self.assertEqual(library["queue"]["current_project_id"], pid)
            self.assertFalse(validator("Project").is_valid(library["projects"][0]))
            revision = library["projects"][0]["revision"]
            batch = invoke("batch.prepare", "BatchPrepareResult", project_id=pid,
                           expected_project_revision=revision)["batch"]
            shared = batch["context"]["records"][0]["shared_from"]
            self.assertEqual(shared["node_id"], node)
            request = {"project_id": pid, "expected_project_revision": revision,
                       "record": {**record, "scope": "film", "shared_from": shared}}
            self.assertFalse(validator("ContextEditArguments").is_valid(request))

    def test_persisted_partial_entry_matches_public_entry_contract(self):
        location = ROOT / "temp/contract-tests"
        location.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=location) as directory:
            path = Path(directory)
            source = path / "source.srt"
            source.write_text("7\n00:00:01,001 --> 00:00:02,777\nHello!\n", encoding="utf-8")
            service = ProjectService(path / "workspace")
            project = service.import_project(source)["project"]
            entry = service.list_entries(project["project_id"])["items"][0]
            validator("Entry").validate(entry)
            changed = service.edit_entry({"project_id": project["project_id"], "entry_id": entry["entry_id"],
                                "expected_project_revision": 1, "changes": {"target_text": "Félkész"}})
            validator("PublicEntry").validate(changed["entry"])
            reopened = ProjectService(path / "workspace").list_entries(project["project_id"])["items"][0]
            self.assertEqual(reopened["target"]["state"], "draft")
            validator("Entry").validate(reopened)

    def test_video_requests_and_frame_evidence(self):
        pid = "prj_" + "1" * 32
        frame_id = "a" * 64
        request = validator("OperationRequest")
        for action, args in [
                ("status", {}), ("link", dict(path="demo.mkv", offset_ms=-100, expected_project_revision=1)),
                ("link", dict(detach=True, expected_project_revision=2)),
                ("frame", dict(time_ms=500)), ("frame", dict(scene_id="ctx_1")),
                ("frame", dict(frame_id=frame_id)), ("clip", dict(entry_id=pid+":entry:000001")),
                ("observe", dict(frame_id=frame_id, expected_project_revision=2, question="Shape?",
                                 baseline="Unknown", observation="Square", answer="Square", outcome="helpful"))]:
            request.validate(dict(operation="video."+action, arguments=dict(project_id=pid, **args)))
        self.assertFalse(request.is_valid(dict(operation="video.frame",
            arguments=dict(project_id=pid, time_ms=500, frame_id=frame_id))))
        self.assertFalse(request.is_valid(dict(operation="video.link",
            arguments=dict(project_id=pid, expected_project_revision=1, detach=True, path="demo.mkv"))))
        validator("VideoFrame").validate(dict(project_id=pid, video_id="a"*64, frame_id=frame_id,
            sha256="d"*64, pts_ms=480, time_ms=600, offset_ms=-100, video_ms=500))

    def test_context_operations_and_comparison_batch(self):
        location = ROOT / ".local" / "contract-tests"
        location.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=location) as directory:
            path = Path(directory)
            source = path / "source.srt"
            source.write_text("1\n00:00:01,001 --> 00:00:02,777\nHello!\n\n"
                              "2\n00:00:05,000 --> 00:00:06,000\nBye!\n", encoding="utf-8")
            service = ProjectService(path / "workspace")
            pid = service.import_project(source)["project"]["project_id"]
            cursor = service.analyze_context(pid, 1)["next_cursor"]
            validator("OperationRequest").validate({"operation": "context.analyze",
                                                     "arguments": {"project_id": pid, "cursor": cursor}})
            context = {"project_id": pid, "expected_project_revision": 1,
                       "record": {"kind": "name", "scope": "scene", "start": 1, "end": 1, "key": "Hello",
                                  "value": "Szia", "origin": "human", "source": "Editorial decision"}}
            validator("OperationRequest").validate({"operation": "context.edit", "arguments": context})
            service.edit_context(context)
            entry = service.list_entries(pid)["items"][0]
            args = {"project_id": pid, "entry_ids": [entry["entry_id"]], "expected_project_revision": 2}
            validator("OperationRequest").validate({"operation": "batch.prepare", "arguments": args})
            batch = service.prepare_batch(args)["batch"]
            validator("Batch").validate(batch)
            decision = {"project_id": pid, "expected_project_revision": 3,
                        "decision": "accept", "proposal_id": "proposal_1234"}
            validator("OperationRequest").validate({"operation": "proposal.decide", "arguments": decision})
            self.assertFalse(validator("ContextRecord").is_valid({**context["record"], "start": 0}))


if __name__ == "__main__":
    unittest.main()
