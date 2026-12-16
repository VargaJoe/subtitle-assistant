"""Synthetic display, export and source-preservation checks for two-row cues."""

from pathlib import Path
import tempfile
import unittest
import uuid

from subtitle_translator.formatting import format_subtitle_texts, split_subtitle_text
from subtitle_translator.project.grouping import profiles, speaker_labels
from subtitle_translator.project.service import ProjectService
from subtitle_translator.project.srt import parse_source


class TwoLineLayoutTests(unittest.TestCase):
    def assert_fits(self, text):
        rendered = split_subtitle_text(text)
        before, after = [profiles([value])[0]["plain"] for value in (text, rendered)]
        self.assertEqual(before.split(), after.split())
        self.assertEqual(speaker_labels(before), speaker_labels(after))
        self.assertEqual(len(after.splitlines()), 2)
        self.assertLessEqual(max(map(len, after.splitlines())), 42)
        self.assertEqual(split_subtitle_text(rendered), rendered)
        return rendered

    def test_existing_short_rows_and_explicit_modes_keep_their_boundaries(self):
        for text in ("Minden rendben.", "Már késő.\nIndulok.", "[MIRA]\nIgen?", "Igen.\n\nNem."):
            self.assertEqual(split_subtitle_text(text), text)
        text = "Első\nmásodik\nharmadik"
        for method in ("char", "word"):
            self.assertEqual(split_subtitle_text(text, method=method), text)
        self.assertEqual(split_subtitle_text(text, target_line_count=3), text)

    def test_rebalances_overwide_row_without_losing_words(self):
        self.assert_fits("Azt gondoltam, hogy még bőven van időnk hazaérni\na vacsorára.")
        self.assert_fits("MIRA:\r\nSzerinted holnap már visszamehetünk a könyvtárba?")
        self.assert_fits("[ajtó csapódik]\nAz utolsó pillanatban mégis meggondoltam magam.")

    def test_credits_keep_a_break_between_names(self):
        text = "Fordította: Kiss Annamária\nés Nagy\nBenedek"
        self.assertEqual(self.assert_fits(text), "Fordította: Kiss Annamária\nés Nagy Benedek")

    def test_sounds_and_multiword_names_do_not_break_at_the_midpoint(self):
        for text, phrase in (
                ("A világ legjobb híre! [halk kopogás] Mindjárt jövök!", "[halk kopogás]"),
                ("KISS ANNAMÁRIA ZSUZSANNA: Sokáig maradsz még?", "KISS ANNAMÁRIA ZSUZSANNA:")):
            self.assertIn(phrase, self.assert_fits(text))

    def test_distinct_speakers_and_standalone_labels(self):
        for first, second, speech in (
                ("- Jó reggelt!", "- MIRA:", "Szia!"),
                ("– Jó reggelt!", "–", "Szia!"),
                ("ÉVA: Induljunk!", "KISS ANNA:", "Hová megyünk?"),
                ("Valóban?", "[ANNA]", "Már az állomáson vagyok."),
                ("<i>Rendben.</i>", "<b>— MIRA:</b>", "Köszönöm.")):
            with self.subTest(second=second):
                text = "\n".join([first, second, speech])
                self.assertEqual(self.assert_fits(text), f"{first}\n{second} {speech}")

    def test_entities_and_cross_cue_styles_count_only_visible_columns(self):
        left, right = "Á" * 40 + " &amp;", "Ő" * 42
        # Two complete 42-column rows, with a soft break before the ampersand.
        texts = ["<i>Először", f'<font title="a>b">{"Á" * 40}\n&amp;\n{right}</font>',
                 "azután</i>"]
        rendered = format_subtitle_texts(texts)
        self.assertEqual(rendered[0], "<i>Először</i>")
        self.assertEqual(rendered[2], "<i>azután</i>")
        self.assertEqual(rendered[1], "\n".join(
            f'<i><font title="a>b">{part}</font></i>' for part in (left, right)))

    def test_keep_overflow_when_two_rows_would_damage_structure(self):
        for text in ("- Egy.\n- Kettő.\n- Három.",
                     "MIRA: Egy.\nÉVA: Kettő.\nJÁNOS: Három.",
                     "♪ Egy ♪\n♪ Kettő ♪\n♪ Három ♪",
                     "* Egy *\n* Kettő *\n* Három *",
                     "A" * 43 + "\nB\nC",
                     "\n".join(["a" * 31, "b" * 31, "c" * 31])):
            self.assertEqual(split_subtitle_text(text), text)
        text = "- Azt hiszem, most már egészen biztosan indulnunk kell.\n- Igen."
        output = split_subtitle_text(text)
        self.assertTrue(output.endswith("\n- Igen."))
        self.assertEqual(len(output.splitlines()), 3)

    def test_export_and_search_agree_without_mutating_manual_text_or_archives(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            service = ProjectService(root / "work")
            source = root / "in.srt"
            original = b"8\r\n00:00:02,002 --> 00:00:05,005\r\nWe\r\ncan\r\nleave.\r\n"
            source.write_bytes(original)
            project = service.import_project(source)["project"]
            pid = project["project_id"]
            entry = service.list_entries(pid)["items"][0]
            draft = root / "pending.srt"
            service.export_project(pid, draft, variant="draft")
            pending = parse_source(draft.read_bytes()).entries[0]
            self.assertEqual(pending.text, "[NINCS FORDÍTÁS]\n" + self.assert_fits("We\ncan\nleave."))
            saved = "Most\nmár\nindulhatunk."
            service.edit_entry(dict(request_id=str(uuid.uuid4()), project_id=pid,
                                    entry_id=entry["entry_id"], expected_project_revision=project["revision"],
                                    changes=dict(target_text=saved, review_state="human_reviewed")))
            before = service.list_entries(pid)
            hit = service.search_work(dict(project_id=pid, query="indulhatunk"))["items"][0]
            self.assertEqual(hit["target_text"], saved)
            self.assertEqual(hit["export_text"], self.assert_fits(saved))
            for variant in ("source", "original", "target", "draft"):
                path = root / f"{variant}.srt"
                service.export_project(pid, path, variant=variant)
                parsed = parse_source(path.read_bytes()).entries[0]
                self.assertEqual((parsed.source_index, parsed.start_ms, parsed.end_ms), (8, 2002, 5005))
                expected = "We\ncan\nleave." if variant in ("source", "original") else hit["export_text"]
                self.assertEqual(parsed.text, expected)
            self.assertEqual((root / "original.srt").read_bytes(), original)
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual(service.list_entries(pid), before)
