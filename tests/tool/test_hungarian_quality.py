"""Synthetic bilingual review cases, exercised through the project service."""

from pathlib import Path
import tempfile
import unittest
import uuid

from subtitle_translator.project.service import ProjectService


class HungarianQualityTests(unittest.TestCase):
    def report(self, pairs, rules=(), source="en", target="hu"):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "example.srt"
            path.write_text("\n\n".join(
                f"{i + 1}\n00:00:{i:02},000 --> 00:00:{i:02},950\n{text}"
                for i, (text, _) in enumerate(pairs)) + "\n", encoding="utf-8")
            service = ProjectService(Path(root) / "work")
            pid = service.import_project(path, source, target)["project"]["project_id"]

            def request(**fields):
                revision = service.status(pid)["project"]["revision"]
                return dict(project_id=pid, expected_project_revision=revision, request_id=str(uuid.uuid4()), **fields)

            if rules:
                service.edit_context(request(records=[
                    dict(kind=kind, key=key, value=value, scope="episode", source="Guide", origin="human")
                    for kind, key, value in rules]))
            rows = service.list_entries(pid)["items"]
            for entry, (_, text) in zip(rows, pairs):
                service.edit_entry(request(entry_id=entry["entry_id"],
                                           changes=dict(target_text=text, review_state="human_reviewed")))
            report = service.quality_report(dict(project_id=pid, limit=500))
            return [(item["ordinal"], item["code"]) for item in report["items"]
                    if item["code"] in ("glossary_review", "speaker_mismatch", "accessibility_markers_changed")]

    def test_bounded_case_endings_and_role_compounds(self):
        names = ["Three Rock", "Edgewater", "Greencrest"]
        rules = [("name", name, name) for name in names] + [("term", "Cal Fire", "Cal Fire")]
        pairs = [
            ("With Three Rock.", "A <i>Three\nRockkal</i>."),
            ("Save Three Rock.", "Mentsd meg a Three Rockot!"),
            ("To Edgewater.", "Edgewaterre."),
            ("As far as Edgewater.", "Edgewaterig."),
            ("From Edgewater.", "Edgewatertől."),
            ("With Greencrest.", "GREENCRESTTEL."),
            ("Cal Fire commander.", "Cal Fire-parancsnok."),
            ("Cal Fire firefighter.", "Cal Fire‑tűzoltó."),
        ]
        self.assertEqual(self.report(pairs, rules, target="hu-HU"), [])

    def test_different_names_endings_and_compounds_still_need_review(self):
        rules = [("name", name, name) for name in ("Three Rock", "Greencrest", "Edgewater", "Cal Fire")]
        pairs = [
            ("With Three Rock.", "A Three Rockforddal."),
            ("With Greencrest.", "Greencrestkel."),
            ("With Greencrest.", "Greencresttal."),
            ("To Greencrest.", "Greencresthöz."),
            ("To Edgewater.", "Edgewaterréhez."),
            ("From Edgewater.", "Észak-Edgewatertől."),
            ("To Edgewater.", "Edgewaterre-más."),
            ("From Edgewater.", "Edgewtaertől."),
            ("Cal Fire commander.", "Cal Fire-parancsnokság."),
            ("With Cal Fire.", "Cal Fire-ismeretlen."),
        ]
        self.assertEqual(self.report(pairs, rules), [(i + 1, "glossary_review") for i in range(len(pairs))])

    def test_exact_roles_numbers_and_order(self):
        pairs = [
            ("WOMAN 2: Go!", "NŐ 2: Rajta!"),
            ("STATION 57 CAPTAIN: Go!", "AZ 57-ES ŐRS SZÁZADOSA: Rajta!"),
            ("- MAN: Go!\n- DOCTOR: Wait!", "- FÉRFI: Rajta!\n- ORVOS: Várj!"),
            ("WOMAN 2: Stop!", "NŐ 3: Állj!"),
            ("WOMAN 2: Stop!", "NŐ: Állj!"),
            ("CAPTAIN 57: Go!", "AZ 58-AS ŐRS SZÁZADOSA: Rajta!"),
            ("- MAN: Go!\n- WOMAN: Wait!", "- NŐ: Rajta!\n- FÉRFI: Várj!"),
            ("JOE: Hello!", "JON: Helló!"),
            ("WOMAN SMITH: Go!", "NŐ SMITH: Rajta!"),
            ("MAN: Stop!", "Állj!"),
        ]
        self.assertEqual(self.report(pairs), [(i, "speaker_mismatch") for i in range(4, 10)]
                         + [(10, "accessibility_markers_changed")])

    def test_explicit_decision_takes_precedence_over_default_role(self):
        rules = [("rank", "Captain", "kapitány")]
        pairs = [("CAPTAIN: Stop!", "SZÁZADOS: Állj!"), ("CAPTAIN: Go!", "KAPITÁNY: Rajta!")]
        self.assertCountEqual(self.report(pairs, rules), [(1, "speaker_mismatch"), (1, "glossary_review")])

    def test_role_synonyms_preserve_number_and_personal_names(self):
        labels = [("C.O.", "ŐR"), ("DISPATCH", "KÖZPONT"), ("SAILOR 2", "HAJÓS 2"),
                  ("BOTH", "MINDKETTEN"), ("EMT", "MENTŐS"), ("PILOT", "PILÓTA"),
                  ("SAILOR 1", "HAJÓS 2"), ("HENRY", "ŐR")]
        self.assertEqual(self.report([(a + ": Yes.", b + ": Igen.") for a,b in labels]),
                         [(7, "speaker_mismatch"), (8, "speaker_mismatch")])

    def test_other_language_pairs_keep_their_own_checks(self):
        pairs = [("To Edgewater.", "Edgewaterre."), ("WOMAN 2: Go!", "NŐ 2: Rajta!")]
        rules = [("name", "Edgewater", "Edgewater")]
        self.assertEqual(self.report(pairs, rules, target="de"),
                         [(1, "glossary_review"), (2, "speaker_mismatch")])
        self.assertEqual(self.report(pairs, rules, source="fr"), [(2, "speaker_mismatch")])
