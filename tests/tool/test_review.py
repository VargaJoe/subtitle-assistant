"""Synthetic M4 review fixtures. No owner subtitles, model or external services."""

from pathlib import Path
import tempfile
import unittest
import uuid

from subtitle_translator.project.errors import ProjectError
from subtitle_translator.project.grouping import translation_units, validate_mapping
from subtitle_translator.project.review import project_quality, project_report
from subtitle_translator.project.service import ProjectService


def rid():
    return str(uuid.uuid4())


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.s = ProjectService(self.root / "work")

    def subtitle(self, lines, node=None):
        path = self.root / (rid() + ".srt")
        path.write_text("\n\n".join(f"{n+1}\n00:{n // 60:02}:{n % 60:02},000 --> "
                                   f"00:{n // 60:02}:{n % 60:02},900\n{text}"
                                   for n, text in enumerate(lines)) + "\n", encoding="utf-8")
        pid = self.s.import_project(path)["project"]["project_id"]
        if node:
            self.library("project", node_id=node, project_id=pid, expected_project_revision=1)
        return pid

    def rows(self, pid):
        return self.s.list_entries(pid, limit=500)["items"]

    def base(self, pid, **kw):
        return dict(project_id=pid, expected_project_revision=self.s.status(pid)["project"]["revision"], **kw)

    def translate(self, pid, lines):
        batch = self.s.prepare_batch(self.base(pid, request_id=rid()))["batch"]
        supplied = {e["entry_id"]: text for e, text in zip(self.rows(pid), lines)}
        request = {k: batch[k] for k in ("batch_id", "source_sha256", "expected_project_revision", "context_revision")}
        payload = [dict(unit_id=u["unit_id"], entries=[
            dict(entry_id=i, text=supplied[i], state="translated", review_state="agent_reviewed")
            for i in u["writable_entry_ids"]]) for u in batch["units"]]
        self.s.submit_batch(dict(request, request_id=rid(), translations=payload, actor="Synthetic agent"))

    def edit(self, pid, ordinal, **changes):
        return self.s.edit_entry(self.base(pid, request_id=rid(), entry_id=self.rows(pid)[ordinal-1]["entry_id"],
                                          changes=changes))

    def library(self, action, **kwargs):
        return self.s.edit_library(dict(action=action, request_id=rid(),
                                        expected_revision=self.s.get_library()["revision"], **kwargs))

    def node(self, kind, name, parent=None):
        return self.library("create", kind=kind, name=name, parent_id=parent)["node_id"]

    def failure(self, code, call, *args):
        with self.assertRaises(ProjectError) as error:
            call(*args)
        self.assertEqual(error.exception.code, code)

    def commit(self, edit):
        plan = self.s.preview_impact(edit)
        req = dict(edit, request_id=rid(), preview_token=plan["preview_token"])
        saved = self.s.review_edit(req)
        self.assertEqual(plan["projects"], saved["projects"])
        self.assertTrue(self.s.review_edit(req)["replayed"])
        return saved["result"]

    def promote(self, pid, node, ordinal, **record):
        return self.base(pid, action="promote", expected_revision=self.s.get_library()["revision"], node_id=node,
                         entry_id=self.rows(pid)[ordinal - 1]["entry_id"], actor="Agent", reason="Dialogue",
                         record=record)

    def test_live_bilingual_search_and_alias_scope_follow_placement(self):
        series = self.node("series", "Example")
        season = self.node("season", "Season", series)
        e3 = self.node("episode", "Episode 3", season)
        e5 = self.node("episode", "Episode 5", season)
        outside = self.node("film", "Film")
        pid = self.subtitle(["Hello.", "Scarlet!", "Goodbye."], e3)
        self.subtitle(["Red is coming."], e5)
        self.translate(pid, ["Szia!", "Piros!", "Viszlát!"])
        result = self.commit(self.promote(pid, series, 2, key="Red", aliases=["Scarlet"], kind="nickname", value="Piros"))
        self.assertTrue(result["record_id"])
        matches = self.s.search_work(dict(node_id=season, query="red", limit=1))
        self.assertEqual(matches["total"], 2)
        hit = matches["items"][0]
        self.assertEqual(hit["path"], ["Example", "Season", "Episode 3"])
        self.assertEqual(hit["target_text"], "Piros!")
        self.assertEqual(hit["previous"]["ordinal"], 1)
        self.assertEqual(hit["next"]["ordinal"], 3)
        self.assertEqual(hit["start_ms"], 1000)
        self.assertEqual(hit["stale_reasons"], ["context"])
        self.assertEqual(self.s.search_work(dict(node_id=series, query="Piros", field="target"))["total"], 1)
        self.edit(pid, 2, target_text="Ő!")
        self.assertEqual(self.s.search_work(dict(node_id=series, query="Piros", field="target"))["total"], 0)
        self.library("project", **self.base(pid, node_id=outside))
        self.assertEqual(self.s.search_work(dict(node_id=season, query="Scarlet"))["total"], 1)
        self.assertEqual(self.s.search_work(dict(node_id=outside, query="Red"))["total"], 0)
        self.library("trash", project_id=pid)
        self.assertEqual(self.s.search_work(dict(node_id=outside, query="Ő"))["total"], 0)
        self.failure("project_not_found", self.s.search_work, dict(project_id=pid, query="Ő"))

    def test_dated_register_preserves_prior_and_reverse_direction_then_reorders(self):
        series = self.node("series", "Series")
        episodes = [self.node("episode", "Episode " + str(i), series) for i in range(3)]
        first, current, last = [self.subtitle(["Hello.", "How are you?", "Thank you!"], n) for n in episodes]
        for a, b in (("Jo", "Pat"), ("Pat", "Jo")):
            self.commit(self.promote(first, series, 1, key="pair", kind="address", speaker=a, addressee=b,
                                     value="magázás"))
        self.s.edit_context(self.base(current, request_id=rid(), record=dict(
            kind="speaker", scope="scene", start=3, end=3, speaker="Pat", addressee="Jo",
            key="Reply", value="Pat", source="Labels", origin="observation")))
        change = self.promote(current, series, 2, key="pair", kind="address", speaker="Jo", addressee="Pat",
                              value="tegezés")
        change["effective_from"] = True
        impact = self.s.preview_impact(change)["projects"]
        self.assertEqual({p["project_id"]: p["ordinals"] for p in impact}, {current: [2], last: [1, 2, 3]})
        self.commit(change)
        self.assertTrue(all(r["value"] == "magázás" for r in self.s.get_context(first)["records"]))
        records = self.s.get_context(current)["records"]
        dated = next(r for r in records if r["value"] == "tegezés")
        self.assertEqual(dated["affected"], [2])
        self.assertEqual(dated["citation"]["entry_id"], change["entry_id"])
        self.assertEqual(next(r for r in records if r["speaker"] == "Pat" and r["kind"] == "address")
                         ["affected"], [1, 2, 3])
        prepared = self.s.prepare_batch(self.base(last, request_id=rid()))["batch"]
        self.assertTrue(any(r["value"] == "tegezés" for r in prepared["context"]["records"]))
        self.library("update", node_id=episodes[2], position=1)
        self.assertFalse(any(r["value"] == "tegezés" for r in self.s.get_context(last)["records"]))

    def test_preview_73_cues_active_batch_and_stale_commit(self):
        pid = self.subtitle(["Next."] * 74)
        self.edit(pid, 7, target_text="Következő.", review_state="human_reviewed")
        record = dict(kind="scene", scope="scene", key="Start", start=1, end=73, value="An arrival.",
                      source="Dialogue", origin="observation")
        change = dict(action="context", change=self.base(pid, record=record))
        before = self.s.preview_impact(change)
        self.assertEqual(before["projects"][0]["ordinals"], list(range(1, 74)))
        self.assertEqual(self.s.get_context(pid)["records"], [])
        batch = self.s.prepare_batch(self.base(pid, request_id=rid()))["batch"]
        self.failure("preview_stale", self.s.review_edit, dict(change, request_id=rid(),
                                                                preview_token=before["preview_token"]))
        preview = self.s.preview_impact(change)["projects"][0]
        self.assertEqual(preview["batch_ids"], [batch["batch_id"]])
        self.assertEqual(len(preview["unit_ids"]), 73)
        self.assertEqual(preview["protected_ids"], [self.rows(pid)[6]["entry_id"]])
        result = self.commit(change)
        self.assertEqual(result["affected"], preview["ordinals"])
        self.assertTrue(self.rows(pid)[6]["target"]["protected"])
        self.assertEqual(self.s.get_batch(batch["batch_id"])["batch"]["state"], "stale")
        record.update(id=result["record_ids"][0], value="The arrival.")
        changed = dict(action="context", change=self.base(pid, record=record))
        self.assertEqual(self.commit(changed)["affected"], preview["ordinals"])

    def test_qualified_glossary_forms_and_decisions_are_evidence_bound(self):
        pid = self.subtitle(["Red.", "Scarlet!", "New York.", "Captain!", "Captain!", "Red."])
        self.s.edit_context(self.base(pid, request_id=rid(), records=[
            dict(kind="name", scope="episode", key="Red", aliases=["Scarlet"], value="Piros",
                 source="Cast", origin="human"),
            dict(kind="name", scope="episode", key="New York", value="New York", forms=["New York-i"],
                 source="Map", origin="human"),
            dict(kind="rank", scope="episode", key="Captain", value="kapitány", source="Ship", origin="human"),
            dict(kind="rank", scope="scene", start=5, end=5, key="Captain", value="százados",
                 source="Fire station", origin="human")]))
        self.translate(pid, ["Pirossal.", "Piros-t!", "New York-i.", "Kapitány!", "Százados!", "Piroska."])
        req = dict(project_id=pid, code="glossary_review")
        findings = self.s.quality_report(req)["items"]
        self.assertEqual([i["ordinal"] for i in findings], [1, 2, 6])
        self.assertEqual(self.s.translation_issues(pid)["total"], 0)
        self.s.review_edit(self.base(pid, action="decide", request_id=rid(), actor="Agent", reason="Local spelling",
                                     finding_id=findings[1]["finding_id"], decision="accept_once"))
        self.assertEqual(len(self.s.get_context(pid)["glossary_reviews"]), 2)
        self.edit(pid, 4, target_text="Kapitány!!", review_state="human_reviewed")
        self.assertEqual(self.s.quality_report(req)["total"], 2)
        audit = self.s.quality_report(dict(req, include_resolved=True))["items"][1]["decision"]
        self.assertEqual(audit["reason"], "Local spelling")
        self.edit(pid, 2, target_text="Pirozzal!", review_state="human_reviewed")
        self.assertEqual(self.s.quality_report(req)["total"], 3)
        self.commit(self.base(pid, action="add_form", actor="Agent", reason="Combination of stem and suffix",
                              finding_id=findings[0]["finding_id"], form="Pirossal"))
        self.assertEqual([i["ordinal"] for i in self.s.quality_report(req)["items"]], [2, 6])

    def test_report_uses_rendered_text_and_records_optional_uncertainty(self):
        text = "<i>Rock &amp; roll.</i>"
        pid = self.subtitle([text, "The <i>same</i> name.", "Good day.", "Good day."])
        target = "<i>" + "hosszú " * 12 + "szöveg.</i>"
        self.translate(pid, [target, "Ugyanaz a <i>név</i>.", "Jó napot.", "Üdv."])
        req = dict(project_id=pid, thresholds=dict(cps=10, high_cps=30, line_length=12, lines=2))
        findings = self.s.quality_report(req)["items"]
        hit = next(i for i in findings if i["code"] == "target_readability" and i["ordinal"] == 1)
        self.assertEqual(hit["source_metrics"]["characters"], len("Rock & roll."))
        self.assertEqual(hit["target_metrics"]["duration_ms"], 900)
        self.assertIn("high_cps", hit["evidence"]["exceeded"])
        self.assertNotEqual(hit["export_text"], hit["target_text"])
        self.assertEqual(hit["target_metrics"]["characters"], sum(hit["target_metrics"]["line_lengths"]))
        self.assertTrue(any(i["code"] == "partial_formatting_review" for i in findings))
        self.assertTrue(any(i["code"] == "repeated_dialogue" for i in findings))
        self.s.review_edit(self.base(pid, action="note", request_id=rid(), actor="Agent", reason="Voice off screen",
                                     code="unknown_speaker", entry_id=hit["entry_id"], evidence="No label",
                                     severity="video"))
        optional = self.s.quality_report(dict(req, severity="video", entry_id=hit["entry_id"]))
        self.assertEqual(optional["items"][0]["code"], "unknown_speaker")
        with self.s.store.connect() as db:
            self.assertEqual(project_quality(db, pid), project_report(db, pid, limit=1)["summary"])
        self.failure("invalid_request", self.s.quality_report, dict(req, thresholds={"cps": 50}))

    def test_markers_and_color_blockers_cannot_be_hidden(self):
        pairs = [("(door slams)", "Ajtócsapódás"), ("* We are here *", "Itt vagyunk"),
                 ("JO: Hi!", "Szia!"), ('<font color="red">Joe</font>', '<font color="blue">Joe</font>'),
                 ("A <i>red</i> key.", "<i>Piros kulcs.</i>")]
        pid = self.subtitle([a for a, _ in pairs])
        for ordinal, (_, target) in enumerate(pairs, 1):
            self.edit(pid, ordinal, target_text=target, review_state="human_reviewed")
        result = self.s.quality_report(dict(project_id=pid, severity="blocking"))
        self.assertEqual(result["total"], len(pairs))
        self.failure("blocking_finding", self.s.review_edit,
                     self.base(pid, action="decide", request_id=rid(), actor="Agent", reason="Incorrect",
                               finding_id=result["items"][0]["finding_id"], decision="accept_once"))
        ordinary = translation_units("demo", [dict(entry_id="cue", source_text="Maybe (tomorrow) * 2.",
                                   start_ms=1, end_ms=5, source_revision=1, timing_revision=1)])
        self.assertEqual(validate_mapping(ordinary[0], [dict(entry_id="cue", text="Talán holnap kétszer.")]), [])

    def test_corrections_atomic_reversible_and_protected_suggestion(self):
        pid = self.subtitle(["One.", "Two.", "Three."])
        self.translate(pid, ["Első.", "Második.", "Harmadik."])
        rows = self.rows(pid)
        corrections = [dict(correction_id=str(i), entry_id=row["entry_id"], before=row["target"]["text"],
                            after=f"{i}.", reason="Shorter") for i, row in enumerate(rows, 1)]
        action = self.base(pid, action="corrections", actor="Agent", corrections=corrections)
        plan = self.s.preview_impact(action)
        self.edit(pid, 2, target_text="Kettes.", review_state="human_reviewed")
        self.failure("revision_conflict", self.s.review_edit, dict(action, request_id=rid(),
                                                                  preview_token=plan["preview_token"]))
        self.assertEqual(self.rows(pid)[0]["target"]["text"], "Első.")
        action.update(self.base(pid))
        self.failure("correction_conflict", self.s.preview_impact, action)
        corrections[1]["before"] = "Kettes."
        saved = self.commit(action)
        changed = saved["corrections"]
        self.assertEqual([x["mode"] for x in changed], ["replace", "proposal", "replace"])
        self.assertEqual(self.rows(pid)[1]["target"]["text"], "Kettes.")
        comparison = self.s.get_context(pid)["proposals"][0]
        self.assertEqual(comparison["state"], "pending")
        self.assertEqual(comparison["entries"][0]["text"], "2.")
        self.assertEqual(self.s.translation_issues(pid)["total"], 2)
        self.s.restore_entry(self.base(pid, request_id=rid(), change_id=changed[0]["change_id"]))
        self.assertEqual(self.rows(pid)[0]["target"]["text"], "Első.")
        self.assertEqual(self.s.translation_issues(pid)["total"], 1)
        self.failure("correction_conflict", self.s.preview_impact, dict(action, **self.base(pid)))


    def test_protected_correction_acceptance_leaves_neighbor_status_intact(self):
        pid = self.subtitle(["The little", "red key."])
        self.translate(pid, ["A kicsi", "piros kulcs."])
        self.edit(pid, 2, target_text="vörös kulcs.", review_state="human_reviewed")
        neighbor, row = self.rows(pid)
        item = dict(correction_id="repair", entry_id=row["entry_id"], before="vörös kulcs.",
                    after="piros kulcs.", reason="Glossary")
        result = self.commit(self.base(pid, action="corrections", actor="Agent", corrections=[item]))
        approval = self.base(pid, request_id=rid(), proposal_id=result["corrections"][0]["proposal_id"],
                             decision="accept")
        self.failure("manual_edit_protected", self.s.decide_proposal, approval)
        self.s.decide_proposal(dict(approval, request_id=rid(), confirm_protected=True))
        self.assertEqual(self.rows(pid)[0], neighbor)
        self.assertEqual(len(self.s.entry_history(pid, neighbor["entry_id"])["items"]), 1)
        history = self.s.entry_history(pid, row["entry_id"])["items"][-1]
        self.assertEqual(history["correction_id"], "repair")
        self.assertEqual(history["reason"], "Glossary")
        self.assertEqual(history["before"]["target_text"], "vörös kulcs.")

    def test_film_exception_shared_form_and_download_impact(self):
        collection = self.node("collection", "Films")
        a, b = [self.node("film", name, collection) for name in ("A", "B")]
        first = self.subtitle(["Captain!"], a)
        other = self.subtitle(["Captain!"], b)
        self.commit(self.promote(first, collection, 1, kind="rank", key="Captain", value="kapitány"))
        self.s.edit_context(self.base(other, request_id=rid(), record=dict(
            kind="rank", scope="film", key="Captain", value="százados", origin="observation", source="Fire station")))
        self.translate(first, ["Kapitányom!"])
        self.translate(other, ["Százados!"])
        flags = self.s.quality_report(dict(node_id=collection, code="glossary_review"))["items"]
        self.assertEqual([i["project_id"] for i in flags], [first])
        action = self.base(first, action="add_form", actor="Agent", reason="Possessive",
                           finding_id=flags[0]["finding_id"], form="kapitányom")
        stale = self.s.preview_impact(action)
        selection = dict(project_ids=[first, other])
        latest = self.s.delivery_status(selection)
        self.s.publish_delivery(dict(selection, snapshot=latest["snapshot"], request_id=rid()))
        self.failure("preview_stale", self.s.review_edit, dict(action, preview_token=stale["preview_token"],
                                                                request_id=rid()))
        impact = {p["project_id"]: p for p in self.s.preview_impact(action)["projects"]}
        self.assertEqual(len(impact[first]["downloads"]), 2)
        self.assertEqual(impact[first]["ordinals"], [1])
        self.assertEqual(impact[other]["ordinals"], [])
        self.commit(action)
        self.assertEqual(self.s.quality_report(dict(node_id=collection, code="glossary_review"))["total"], 0)
        self.assertEqual(self.rows(other)[0]["stale_reasons"], [])

    def test_wrapped_speaker_label_survives_reflow_but_cannot_be_removed(self):
        for newline in ("\n", "\r\n"):
            source = f"- Mm.{newline}- MIRA:{newline}What's new?"
            unit = translation_units("demo", [dict(entry_id="cue", source_text=source,
                                     start_ms=1, end_ms=5, source_revision=1, timing_revision=1)])[0]
            validate_mapping(unit, [dict(entry_id="cue", text="- Hm.\n- MIRA: Mi újság?")])
            with self.assertRaises(ProjectError) as caught:
                validate_mapping(unit, [dict(entry_id="cue", text="- Hm.\n- Mi újság?")])
            self.assertEqual("accessibility_markers_changed", caught.exception.code)

    def test_comparisons_labels_scene_evidence_and_untranslated_exceptions(self):
        pid = self.subtitle(["JOE: Hello!", "Do you agree?", "Jane Smith", "Music by Bill Smith",
                             "We should go.", "We should go.", "Previously on Harbor..."])
        self.s.edit_context(self.base(pid, request_id=rid(), records=[
            dict(kind="scene", scope="scene", key="Greeting", value="Jo greets her friend",
                 evidence_ids=[self.rows(pid)[0]["entry_id"]], origin="observation", source="Label", start=1, end=2),
            dict(kind="address", scope="scene", key="Direction", value="tegezés",
                 speaker="Joe", addressee="Jo", origin="human", source="Guide", start=1, end=2)]))
        self.translate(pid, ["JON: Helló!", "Ön egyetért?", "Jane Smith", "Music by Bill Smith",
                             "We should go.", "Mennünk kell.", "Korábban a Kikötőben…"])
        report = self.s.quality_report(dict(project_id=pid))
        codes = report["by_code"]
        self.assertEqual(codes["identical_dialogue"], 1)
        for key in ("speaker_mismatch", "address_review", "context_evidence", "repeated_dialogue", "recap"):
            self.assertEqual(codes[key], 1)
        for key in ("speaker", "unknown_speaker", "relationship", "misheard", "scene_claim"):
            self.s.review_edit(self.base(pid, action="note", request_id=rid(), actor="Agent", reason="Check context",
                                         code=key, entry_id=self.rows(pid)[0]["entry_id"], evidence="Label"))
            self.assertEqual(self.s.quality_report(dict(project_id=pid, code=key))["total"], 1)

    def test_library_preview_detects_intervening_edit_in_another_episode(self):
        series = self.node("series", "Show")
        first, second = [self.subtitle(["Red!"], self.node("episode", title, series)) for title in ("One", "Two")]
        change = dict(action="library", change=dict(
            action="context", expected_revision=self.s.get_library()["revision"], node_id=series,
            source_language="en", target_language="hu",
            record=dict(kind="name", key="Red", value="Piros", source="Guide", origin="human")))
        plan = self.s.preview_impact(change)
        self.assertEqual(len(plan["projects"]), 2)
        self.edit(second, 1, target_text="Vörös!", review_state="human_reviewed")
        self.failure("preview_stale", self.s.review_edit, dict(change, request_id=rid(),
                                                                preview_token=plan["preview_token"]))
        self.assertEqual(self.s.get_context(first)["records"], [])
        self.assertEqual(self.s.get_context(second)["records"], [])
        self.commit(change)
        self.assertEqual(self.rows(second)[0]["target"]["text"], "Vörös!")


    def test_synthetic_pilot_scale_glossary_and_partial_emphasis_paging(self):
        forms = ["Taylorral", "Taylort", "Taylornak", "Taylortól", "Taylornál", "Taylorért",
                 "Taylorhoz", "Taylorról", "Taylorék", "Taylorékhoz", "Tayloréktól", "Tayloréknál",
                 "Tayloré", "Tayloréra", "Tayloréban", "Taylorékra", "Taylor-féle", "Taylor-szerű"]
        self.assertEqual(len(forms), 18)
        pid = self.subtitle(["Taylor!"] * 19 + ["A <i>red</i> key."] * 139)
        rule = dict(kind="name", scope="episode", key="Taylor", value="Taylor", origin="human", source="Guide")
        rid_name = self.s.edit_context(self.base(pid, request_id=rid(), record=rule))["record_ids"][0]
        self.translate(pid, [name + "!" for name in forms + ["Tyalor"]] + ["Egy <i>piros</i> kulcs."] * 139)
        base = dict(project_id=pid, limit=17)
        summary = self.s.quality_report(dict(base, summary_only=True))
        self.assertEqual(summary["by_code"]["glossary_review"], 19)
        self.assertEqual(summary["by_code"]["partial_formatting_review"], 139)
        self.assertEqual(self.s.translation_issues(pid)["total"], 0)
        first = self.s.quality_report(dict(base, code="glossary_review"))
        rest = self.s.quality_report(dict(base, cursor=first["next_cursor"], code="glossary_review"))
        self.assertEqual([x["ordinal"] for x in rest["items"]], [18, 19])
        self.assertIsNone(rest["next_cursor"])
        self.commit(dict(action="context", change=self.base(pid, record=dict(rule, forms=forms, id=rid_name))))
        typo = self.s.quality_report(dict(base, code="glossary_review"))
        self.assertEqual(typo["total"], 1)
        self.assertEqual(typo["items"][0]["target_text"], "Tyalor!")


    def test_scoped_repeated_dialogue_decision_follows_its_exact_reference(self):
        series = self.node("series", "Show")
        older, season = [self.node("season", name, series) for name in ("One", "Two")]
        for n, (parent, text) in enumerate([(older, "Várj!"), (season, "Egy pillanat!"), (season, "Állj!")]):
            pid = self.subtitle(["Please wait."], self.node("episode", str(n), parent))
            self.translate(pid, [text])
        req = dict(node_id=season, code="repeated_dialogue")
        finding = self.s.quality_report(req)["items"][0]
        self.assertEqual(finding["evidence"]["comparison"]["target_text"], "Egy pillanat!")
        self.s.review_edit(self.base(pid, action="decide", request_id=rid(), actor="Agent", reason="Register",
                                     finding_id=finding["finding_id"], decision="accept_once"))
        self.assertEqual(self.s.quality_report(req)["total"], 0)
        self.assertEqual(self.s.quality_report(dict(node_id=series, code="repeated_dialogue"))["total"], 2)
