"""Public CLI regression. Three original demo subtitles, two cuts of one film."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid
import zipfile


class SupervisedCollectionTests(unittest.TestCase):
    def test_collection_manual_override_recovery_and_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "incoming"
            folder.mkdir()
            work = root / "work"
            paths = []
            for n in (3, 1, 2):
                path = folder / f"Trip{n}.en.srt"
                path.write_text(f"1\n00:00:01,000 --> 00:00:03,000\nTrain {n}!\n\n"
                                "2\n00:00:03,000 --> 00:00:04,000\nCan you\n\n"
                                "3\n00:00:04,000 --> 00:00:06,000\nsee our lighthouse?\n", encoding="utf-8")
                paths.append(str(path))

            def call(op, failure=None, **data):
                # Each step must reopen its state from a different process.
                args = [sys.executable, "-S", "-m", "subtitle_translator.tool", "--workspace",
                        str(work), "--json", *op.split(".")]
                if data:
                    request = root / (str(uuid.uuid4()) + ".json")
                    request.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                    args.extend(["--request", str(request)])
                p = subprocess.run(args, cwd=Path(__file__).resolve().parents[2], capture_output=True, timeout=60)
                self.assertEqual(p.returncode, int(bool(failure)), p.stdout or p.stderr)
                result = json.loads(p.stdout)
                if failure:
                    self.assertEqual(result["error"]["code"], failure)
                    return
                return result["data"]

            source = dict(paths=paths, kind="collection", title="A partvidék", overrides=[
                dict(index=0, title="Utazás", variant="Mozi"),
                dict(index=1, title="Utazás", action="variant", variant="Hosszú"),
                dict(index=2, title="Hazafelé")])
            self.assertTrue(call("collection.plan", **source)["ready"])
            rule = dict(scope="collection", record=dict(kind="tone", key="Team", value="Tegeződés",
                                                        origin="inference", source="The friends travel together."))
            state = call("workflow.start", source=source, parts=1, rules=[rule])
            for i, n in enumerate((3, 1, 2)):
                state = call("workflow.resume", ticket=state["ticket"], story="A journey to the coast.",
                             scenes=[dict(start=1, value="Friends look for their lighthouse.")])
                bid = state["batch_id"]
                self.assertTrue(any(r["value"] == "Tegeződés" for r in call("workflow.packet")["records"]))
                answer = f"1 A {n}. vonat!\n2 Látod|a világítótornyunkat?"
                if not i:
                    call("workflow.draft", batch_id=bid, part=1, answer=answer)
                    pid = state["current_project_id"]
                    call("job.control", action="pause", project_id=pid)
                    self.assertEqual(call("workflow.resume")["job"]["state"], "paused")
                    call("entry.edit", project_id=pid, entry_id=pid+":entry:000002", actor="human",
                         expected_project_revision=state["revision"],
                         changes=dict(target_text="Megpillantod", protected=True, review_state="human_reviewed"))
                    call("job.control", action="resume", project_id=pid)
                    call("workflow.resume", failure="batch_stale", batch_id=bid, reviewed=True)
                    bid = call("workflow.resume")["batch_id"]
                    changes = call("workflow.packet", changed_only=True)["units"]
                    self.assertEqual([u["writable_entry_ids"] for u in changes], [[pid+":entry:000003"]])
                    state = call("workflow.resume", batch_id=bid, reviewed=True, changed_only=True,
                                 answers=["2 a világítótornyunkat?"])
                else:
                    state = call("workflow.resume", batch_id=bid, reviewed=True, answers=[answer])
                self.assertEqual(state["files"], i+1)
            final = call("workflow.verify", folder=str(folder))
            self.assertEqual(final["counts"]["distinct_ids"], 9)
            self.assertEqual(final["reviews"], {"human_reviewed": 1, "agent_reviewed": 8})
            self.assertEqual(final["findings"]["blocking"], 0)
            with zipfile.ZipFile(final["zip_path"]) as archive:
                names = archive.namelist()
                self.assertIn("Mozi", names[0])
                self.assertIn("Hosszú", names[1])
                self.assertIn("Megpillantod", archive.read(names[0]).decode("utf-8"))
                self.assertIn("Látod", archive.read(names[1]).decode("utf-8"))
