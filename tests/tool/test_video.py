"""Exercise video through the same public operations used by CLI and editor."""

import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import uuid

from subtitle_translator.project import media, proofread, vision
from subtitle_translator.project.errors import ProjectError
from subtitle_translator.project.http_api import _dispatch
from subtitle_translator.project.service import ProjectService

SOURCE = b"""1
00:00:00,500 --> 00:00:01,500
Which one?

2
00:00:02,000 --> 00:00:03,000
Who said it?

3
00:00:04,000 --> 00:00:05,000
Green.
"""


class VideoTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        source = self.root / "film.srt"
        source.write_bytes(SOURCE)
        self.app = ProjectService(self.root / "workspace")
        self.pid = self.app.import_project(source)["project"]["project_id"]
        self.entry = self.app.list_entries(self.pid)["items"][0]["entry_id"]
        self.movie = self.root / "demo.mp4"

    def call(self, operation, error=None, **args):
        reply = _dispatch(self.app, operation, dict(project_id=self.pid, **args), self.root, browser=True)
        if error:
            self.assertFalse(reply["ok"])
            self.assertEqual(reply["error"]["code"], error, reply)
        else:
            self.assertTrue(reply["ok"], reply.get("error"))
            return reply["data"]

    def link(self, offset=0, revision=1, **args):
        return self.call("video.link", path=self.movie.name, expected_project_revision=revision,
                         offset_ms=offset, **args)

    def fake_link(self):
        self.movie.write_bytes(b"synthetic stand-in")
        info = dict(video_id="a"*64, duration_ms=6000, signature=media.signature(self.movie))
        with patch.object(media, "inspect_video", return_value=info):
            self.link()

    def compare(self, frame, revision=2, **changes):
        args = dict(frame_id=frame["frame_id"], question="Color?", baseline="Unknown", observation="Blue",
                    answer="The blue one", outcome="helpful", expected_project_revision=revision)
        return self.call("video.observe", **{**args, **changes})

    def test_text_only_and_input_boundaries(self):
        self.call("video.frame", time_ms=0, error="video_unavailable")
        self.call("video.frame", entry_id=self.entry, time_ms=1, error="invalid_request")
        self.call("video.frame", frame_id="../private", error="invalid_request")
        self.call("video.link", path="../outside.mp4", offset_ms=0, expected_project_revision=1,
                  error="path_outside_allowed_root")
        self.link(True, error="invalid_request")
        self.movie.write_bytes(b"broken")
        with patch.object(shutil, "which", return_value=None):
            self.assertFalse(self.call("video.status")["ffmpeg"])
            self.link(error="video_tools_missing")
            self.assertTrue(self.call("batch.prepare", expected_project_revision=1)["batch"]["units"])

    @patch.object(media, "decode", return_value=(b"synthetic JPEG", 1000))
    def test_isolation_cache_integrity_and_offline_receipts(self, decode):
        self.movie.write_bytes(b"synthetic stand-in")
        key = str(uuid.uuid4())
        info = dict(video_id="b"*64, duration_ms=6000, signature=media.signature(self.movie))
        with patch.object(media, "inspect_video", return_value=info):
            self.link(request_id=key)
        frame = self.call("video.frame", entry_id=self.entry)["frame"]
        second = self.app.import_project(self.root / "film.srt")["project"]["project_id"]
        with self.assertRaises(ProjectError) as error:
            self.app.video_frame(dict(project_id=second, frame_id=frame["frame_id"]))
        self.assertEqual(error.exception.code, "frame_unavailable")
        cache = next((self.root / "workspace/video/frames").glob("*.json"))
        raw = json.loads(cache.read_bytes())
        raw["frame"]["pts_ms"] += 1
        cache.write_text(json.dumps(raw))
        self.compare(frame, error="frame_unavailable")
        self.movie.unlink()
        self.assertTrue(self.link(request_id=key)["replayed"])
        self.assertFalse(self.call("video.status")["available"])

    @patch.object(media, "decode", return_value=(b"synthetic JPEG", 1000))
    def test_evidence_revision_history_and_protected_text(self, decode):
        self.fake_link()
        self.call("entry.edit", expected_project_revision=2, entry_id=self.entry,
                  changes=dict(target_text="Melyiket?", review_state="human_reviewed"))
        frame = self.call("video.frame", entry_id=self.entry)["frame"]
        self.assertTrue(self.call("video.frame", time_ms=1000)["cached"])
        self.assertEqual(decode.call_count, 1)
        self.compare(frame, error="revision_conflict")
        self.compare(frame, 3, speaker="Visible face", error="invalid_request")
        key = str(uuid.uuid4())
        result = self.compare(frame, 3, request_id=key)
        self.assertTrue(self.compare(frame, 3, request_id=key)["replayed"])
        self.compare(frame, 3, request_id=key, answer="different", error="request_id_conflict")
        self.assertEqual(self.app.receipt(key)["result"]["comparison"], result["comparison"])
        record = self.call("context.get")["records"][0]
        self.assertEqual((record["speaker"], record["addressee"]), ("unknown", "unknown"))
        self.assertEqual(record["frame"], frame)
        self.assertEqual(record["affected"], [1])
        self.assertNotIn(str(self.movie), json.dumps(record))
        self.call("context.edit", expected_project_revision=4, error="invalid_context",
                  record=dict(id=record["id"], kind="speaker", scope="episode", key="x",
                              value="x", origin="observation", source="x"))
        batch = self.call("batch.prepare", expected_project_revision=4, entry_ids=[self.entry])["batch"]
        self.assertEqual(batch["context"]["records"][0]["frame"], frame)
        self.assertNotIn("image_base64", json.dumps(batch))
        self.call("video.link", expected_project_revision=batch["expected_project_revision"], offset_ms=200)
        self.assertEqual(self.app.get_batch(batch["batch_id"])["batch"]["state"], "stale")
        self.compare(frame, 5, error="frame_stale")
        self.assertTrue(self.call("context.get")["records"][0]["needs_review"])
        review = dict(ticket="t", name="demo", index=1, part=1, parts=1, revision=5,
                      records=self.call("context.get")["records"], before=[], after=[], units=[])
        self.assertNotIn(frame["frame_id"], proofread.compact(review))
        review["units"] = [dict(context_ids=[record["id"]], source_entries=[])]
        self.assertIn("STALE - recheck " + frame["frame_id"], proofread.compact(review))
        self.assertEqual(self.call("video.frame", frame_id=frame["frame_id"])["frame"], frame)
        entry = self.app.list_entries(self.pid)["items"][0]
        self.assertTrue(entry["target"]["protected"])
        self.assertEqual(entry["target"]["text"], "Melyiket?")
        self.assertEqual((entry["start_ms"], entry["end_ms"]), (500, 1500))
        self.assertEqual(entry["stale_reasons"], ["context"])
        self.app.export_project(self.pid, self.root / "original.srt", "original")
        self.assertEqual((self.root / "original.srt").read_bytes(), SOURCE)

    @patch.object(media, "decode", return_value=(b"synthetic JPEG", 1000))
    def test_unaligned_and_changed_evidence(self, decode):
        self.fake_link()
        frame = self.call("video.frame", time_ms=0)["frame"]
        self.compare(frame, error="frame_stale")
        old = self.call("video.frame", entry_id=self.entry)["frame"]
        self.call("entry.edit", expected_project_revision=2, entry_id=self.entry, changes={"start_ms": 600})
        self.compare(old, 3, error="frame_stale")
        self.call("video.link", expected_project_revision=3, offset_ms=-2000)
        self.call("video.frame", entry_id=self.entry, error="video_out_of_range")
        self.movie.write_bytes(b"changed")
        self.assertFalse(self.call("video.status")["available"])
        self.call("video.frame", time_ms=3000, error="video_unavailable")
        self.call("video.link", expected_project_revision=4, detach=True)
        self.call("video.frame", frame_id=old["frame_id"], error="frame_stale")
        self.assertFalse(self.call("video.status")["linked"])

    @unittest.skipUnless(media.installed(), "FFmpeg and FFprobe are optional")
    def test_real_cut_scene_clip_and_comparison(self):
        args = ["ffmpeg", "-v", "error"]
        for color in ("red", "blue", "green"):
            args.extend(["-f", "lavfi", "-i", f"color={color}:s=320x180:d=2"])
        subprocess.run([*args, "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0",
                        "-c:v", "mpeg4", str(self.movie)], check=True, timeout=30)
        link = self.link(1000)
        self.assertEqual(link["video_id"], hashlib.sha256(self.movie.read_bytes()).hexdigest())
        scene = self.call("context.edit", expected_project_revision=2, record=dict(
            kind="scene", scope="scene", start=1, end=2, origin="human", key="Signals",
            value="A color test", source="demo"))["record_ids"][0]
        picture = self.call("video.frame", scene_id=scene)["frame"]
        self.assertEqual((picture["time_ms"], picture["video_ms"], picture["pts_ms"]), (1750, 2750, 2720))
        before = self.call("video.frame", time_ms=999)["frame"]
        at = self.call("video.frame", time_ms=1000)["frame"]
        self.assertEqual((before["pts_ms"], at["pts_ms"]), (1960, 2000))
        self.assertNotEqual(before["sha256"], at["sha256"])
        self.assertEqual(self.call("video.frame", time_ms=4999)["frame"]["pts_ms"], 5960)
        self.call("video.frame", time_ms=5000, error="video_out_of_range")
        clip = self.call("video.clip", entry_id=self.entry)
        self.assertEqual(clip["video_ms"], 1500)
        self.assertTrue(base64.b64decode(clip["video_base64"]).startswith(b"\x1a\x45\xdf\xa3"))
        self.compare(picture, 3, outcome="misleading", question="Initial color?", baseline="Red",
                     answer="Blue", observation="The midpoint is already after the cut.")
        self.compare(self.call("video.frame", time_ms=4500)["frame"], 3, outcome="unnecessary",
                     question="Last color?", baseline="Green", answer="Green", observation="Green")
        self.compare(self.call("video.frame", time_ms=2500)["frame"], 3, outcome="inconclusive",
                     question="Who spoke?", baseline="Unknown", answer="Unknown", observation="Only a color")
        self.compare(at, 3)
        status = self.call("video.status")
        self.assertEqual(status["counts"], dict(helpful=1, misleading=1, unnecessary=1, inconclusive=1))
        self.assertEqual(len(self.call("context.get")["records"]), 2)
        self.assertEqual(status["revision"], 4)


class VisionTests(unittest.TestCase):
    def test_capability_is_not_image_confirmation(self):
        with patch.object(vision, "_post", return_value={"capabilities": ["completion"]}):
            with self.assertRaises(ProjectError) as error:
                vision.probe("text")
            self.assertEqual(error.exception.code, "vision_unsupported")
        with patch.object(vision, "_post", return_value={"capabilities": ["vision"], "remote_host": "example"}):
            with self.assertRaises(ProjectError):
                vision.probe("remote")
        with patch.object(vision, "_post", side_effect=[{"capabilities": ["vision"]}]
                          + [{"message": {"content": "red"}}] * 3) as post:
            self.assertFalse(vision.probe("guess")["passed"])
            images = {c.args[1]["messages"][0]["images"][0] for c in post.call_args_list[1:]}
            self.assertEqual(len(images), 3)
