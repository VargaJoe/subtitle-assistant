"""Optional real-browser test of the Hungarian tutorial. Requires Playwright and Chromium."""

import json
from pathlib import Path
import sys
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "examples" / "cloud-mail"))
import demo
from subtitle_translator.project.http_api import stop_api
from subtitle_translator.project.srt import parse_source


def smoke(page):
    find = page.locator
    count = find("#readiness-count")
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    launch = demo.launch_gui
    workspace = None

    def open_tutorial(path, **args):
        nonlocal workspace
        workspace = path
        started = launch(path, no_browser=True, **args)
        ticket = json.loads(Path(started["launch_file"]).read_text(encoding="utf-8"))
        page.goto(ticket["launch_url"])
        return started

    def save():
        find("#save-edit").click()
        expect(find("#save-status")).to_have_text("Mentve")

    def download(button):
        with page.expect_download() as event:
            button.click()
        return event.value.path().read_bytes()

    def walkthrough():
        # Each yield hands control back to the demo at a terminal prompt.
        find("#import-open").click()
        find("#import-file").set_input_files(demo.SAMPLE)
        find("#import-name").fill("Felhőposta")
        expect(find("#import-source")).to_have_value("en")
        expect(find("#import-target")).to_have_value("hu")
        find("#import-submit").click()
        expect(count).to_contain_text("0 / 8")
        yield
        expect(count).to_contain_text("3 / 8")
        expect(find("#agent-name")).to_have_text(demo.ACTOR)
        expect(find("#job-state")).to_have_text("Dolgozik")
        find("#job-pause").click()
        expect(find("#job-state")).to_have_text("Szünet kérve")
        yield
        expect(find("#job-state")).to_have_text("Szünetel")
        find("#row-2 .cue-text:not(.source)").click()
        expect(find("#target-editor")).to_be_focused()
        find("#target-editor").fill("Küldemény a Holdnak?")
        expect(find("#protect-target")).to_be_checked()
        expect(find("#review-target")).not_to_be_checked()
        save()
        expect(count).to_contain_text("2 / 8")
        expect(find("#row-2")).to_contain_text("Ellenőrizendő")
        expect(find("#row-2")).to_contain_text("Kézi védelem")
        find("#export-target").click()
        expect(find("#draft-confirm-count")).to_contain_text("6 bejegyzés")
        expect(find("#draft-confirm-count")).to_contain_text("5 fordítás nélkül")
        draft = download(find("button[value=download]")).decode("utf-8-sig")
        assert draft.count("[NINCS FORDÍTÁS]") == 5 and draft.count("[ELLENŐRIZENDŐ]") == 1
        assert "Küldemény a Holdnak?" in draft and "If we miss the last cloud," in draft
        report = download(find("#draft-review-download")).decode("utf-8-sig")
        assert "#2 " in report and "#8 " in report
        page.reload()
        expect(find("#job-state")).to_have_text("Szünetel")
        find("#row-2 .cue-text:not(.source)").click()
        expect(find("#target-editor")).to_have_value("Küldemény a Holdnak?")
        find("#review-target").check()
        save()
        expect(count).to_contain_text("3 / 8")
        expect(find("#row-2")).to_contain_text("Átnézve")
        expect(find("#row-2")).to_contain_text("Kézi védelem")
        find("#row-3 .source").click()
        expect(find("#source-editor")).to_be_focused()
        find("#source-editor").fill("There's no address on the label.")
        save()
        expect(count).to_contain_text("2 / 8")
        find("#row-1 .cue-number").click()
        find("#end-time").fill("00:00:02,800")
        save()
        expect(count).to_contain_text("1 / 8")
        find("#job-resume").click()
        expect(find("#job-state")).to_have_text("Várakozik")
        yield
        expect(find("#job-state")).to_have_text("Elavult munkajelzés", timeout=20000)
        yield
        expect(count).to_contain_text("8 / 8")
        expect(find("#row-2")).to_contain_text("Kézi védelem")
        find("[data-panel=records]").click()
        find("#context-new").click()
        find("#record-kind").select_option(label="Névhasználat")
        find("#record-scope").select_option(label="Film")
        find("#record-key").fill("Pip")
        find("#record-value").fill("Pötty")
        find("#record-origin").select_option(label="Emberi döntés")
        find("#record-source").fill("Felhőposta névjegyzék")
        find("#context-save").click()
        expect(find("#review-body")).to_contain_text("1 jelzés · 1 egység")
        find("#review-commit").click()
        expect(find("#impact-title")).to_contain_text("1 / 1")
        expect(count).to_contain_text("7 / 8")
        find("#impact-prepare").click()
        expect(find("#context-list")).to_contain_text("batch_")
        yield
        expect(find(".proposal")).to_contain_text("Pip, eléred a csengőt?")
        expect(find(".proposal")).to_contain_text("Pötty, eléred a csengőt?")
        expect(count).to_contain_text("7 / 8")
        find("[data-decision=accept]").click()
        expect(count).to_contain_text("8 / 8")
        expect(find("#export-target")).to_contain_text("Fordítás letöltése")
        result = parse_source(download(find("#export-target")))
        source = parse_source(download(find("#export-source")))
        original = parse_source(demo.SAMPLE.read_bytes())
        assert not source.errors and not result.errors
        assert len(source.entries) == len(result.entries) == 8
        assert source.entries[2].text == "There's no address on the label."
        assert "adress" in original.entries[2].text and original.entries[0].end_ms == 2500
        edits = {2: "Küldemény a Holdnak?", 6: "Pötty, eléred a csengőt?"}
        for i, (src, hu, old) in enumerate(zip(source.entries, result.entries, original.entries), 1):
            assert src.start_ms == hu.start_ms == old.start_ms
            assert src.end_ms == hu.end_ms == (2800 if i == 1 else old.end_ms)
            assert src.source_index == hu.source_index == i
            assert hu.text == edits.get(i, demo.HU[i])
        assert not errors

    steps = walkthrough()

    def enter(message):
        print(message, flush=True)
        next(steps)
        return ""

    try:
        with patch.object(demo, "launch_gui", open_tutorial), patch("builtins.input", enter):
            demo.run()
        assert next(steps, "done") == "done"
        print("Tutorial OK")
    finally:
        if workspace is not None:
            stop_api(workspace)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            smoke(browser.new_page(viewport={"width": 1180, "height": 960}))
        finally:
            browser.close()
