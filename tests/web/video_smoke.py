"""Chromium + FFmpeg smoke for M8. Uses a new local project and synthetic media."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from subtitle_translator.project.gui_host import launch_gui
from subtitle_translator.project.http_api import stop_api

SOURCE = """1
00:00:01,000 --> 00:00:02,000
Is it red?

2
00:00:04,000 --> 00:00:05,000
Look again.
"""


def fixture(root):
    subtitle = root / "Synthetic.srt"
    subtitle.write_text(SOURCE, encoding="utf-8")
    video = root / "Színpróba.mkv"
    subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=320x180:r=10:d=3",
        "-f", "lavfi", "-i", "color=blue:s=320x180:r=10:d=3",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
        "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]", "-map", "2:a",
        "-c:v", "ffv1", "-c:a", "pcm_s16le", str(video)
    ], check=True, timeout=30)
    return subtitle, video


def smoke(page, launch, subtitle, video):
    find = page.locator
    image = find("#video-image")

    def frame_color():
        return image.evaluate("""async img => {
            await img.decode();
            const ctx=new OffscreenCanvas(1,1).getContext("2d");
            ctx.drawImage(img,0,0,1,1);
            const [r,g,b]=ctx.getImageData(0,0,1,1).data;
            return r>200 && b<50 ? "red" : b>200 && r<50 ? "blue" : "unexpected";
        }""")

    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(12000)
    page.goto(json.loads(Path(launch["launch_file"]).read_text(encoding="utf-8"))["launch_url"])
    find("#import-open").click()
    find("#import-file").set_input_files(subtitle)
    find("#import-submit").click()
    expect(find("#readiness-count")).to_contain_text("0 / 2")
    find("#target-editor").fill("Piros?")
    find("#save-edit").click()
    expect(find("#save-status")).to_have_text("Mentve")
    find("[data-panel=scenes]").click()
    find("#context-new").click()
    find("#record-start").fill("1")
    find("#record-end").fill("2")
    find("#record-key").fill("Színpróba")
    find("#record-value").fill("Két egyszínű kép.")
    find("#record-source").fill("Szintetikus teszt")
    find("#record-evidence").fill("1, 2")
    find("#context-save").click()
    find("#review-commit").click()
    expect(find("#impact-title")).to_contain_text("2 / 2")
    expect(find("#translation-status")).to_contain_text("Elavult fordítás")

    find("#target-editor").fill("Tényleg piros?")
    find("#video-open").click()
    expect(find("#video-status")).to_contain_text("Nincs hozzárendelt")
    find("#video-path").fill(video.name)
    find("#video-offset").fill("250")
    find("#video-save").click()
    expect(find("#video-status")).to_contain_text("Eltolás 250 ms")
    expect(find("#target-editor")).to_have_value("Tényleg piros?")
    expect(find("#save-status")).to_have_text("Mentetlen javítás")
    find("#discard-edit").click()
    expect(find("#target-editor")).to_have_value("Piros?")
    find("#video-clip").click()
    player = find("#video-player")
    expect(player).to_be_visible()
    assert player.evaluate("""async player => {
        player.muted=true;
        await player.play();
        await new Promise(resolve=>setTimeout(resolve,500));
        return player.currentTime>0.1 && player.videoWidth>0;
    }""")
    find("#video-scene").click()
    expect(find("#video-caption")).to_contain_text("#1–2")
    expect(player).to_be_hidden()
    assert player.get_attribute("src") is None
    find("#video-time").fill("00:00:02,900")
    find("#video-at").click()
    expect(find("#video-caption")).to_contain_text("00:00:03,150")
    assert frame_color() == "blue"
    expect(find("#video-observe")).to_be_disabled()
    find("#video-time").fill("00:00:08,000")
    find("#video-at").click()
    expect(find("#video-error")).to_contain_text("kívül esik")
    expect(find("#video-image")).to_be_hidden()

    find("#video-question").fill("Milyen színű az első kép?")
    find("#video-baseline").fill("A mondat kérdés, a szín bizonytalan.")
    find("#video-cue").click()
    expect(image).to_be_visible()
    assert frame_color() == "red"
    find("#video-proof summary").click()
    ids = find("#video-ids").inner_text()
    assert "undefined" not in ids
    find("#video-observation").fill("A teljes kép piros.")
    find("#row-2 .source").click()
    expect(image).to_be_hidden()
    find("#video-cue").click()
    expect(find("#video-caption")).to_contain_text("#2")
    expect(find("#video-observe")).to_be_disabled()
    find("#video-restore").click()
    expect(find("#video-caption")).to_contain_text("Gyorsítótárból")
    expect(find("#video-ids")).to_have_text(ids)
    find("#video-answer").fill("Piros.")
    find("#video-outcome").select_option("helpful")
    find("#video-observe").click()
    find("#video-history summary").click()
    expect(find("#video-counts")).to_contain_text("Segített · 1")
    expect(find("#video-list")).to_contain_text("A teljes kép piros.")
    find("[data-panel=records]").click()
    record = find("#context-list .record-item").filter(has_text="A teljes kép piros.")
    expect(record).to_contain_text("Beszélő · ismeretlen")
    expect(record).to_contain_text("Címzett · ismeretlen")
    expect(record.get_by_text("Szerkesztés", exact=True)).to_have_count(0)
    expect(record.get_by_text("Közössé tétel", exact=True)).to_have_count(0)
    record.get_by_text("Képkocka", exact=True).click()
    expect(image).to_be_visible()
    expect(find("#video-ids")).to_have_text(ids)

    page.reload()
    find("#video-open").click()
    expect(find("#video-status")).to_contain_text("Eltolás 250 ms")
    find("#video-history summary").click()
    find("#video-list button").click()
    expect(find("#video-ids")).to_have_text(ids)
    find("#video-question").fill("Ki beszél?")
    find("#video-baseline").fill("Ismeretlen.")
    find("#video-observation").fill("Nem látható ember.")
    find("#video-answer").fill("Továbbra is ismeretlen.")
    find("#video-outcome").select_option("inconclusive")
    find("#video-observe").click()
    expect(find("#video-counts")).to_contain_text("Nem dönthető el · 1")
    expect(find("#record-count")).to_have_text("2")
    find("#video-settings summary").click()
    find("#video-offset").fill("-100")
    find("#video-save").click()
    expect(find("#video-status")).to_contain_text("Eltolás -100 ms")
    expect(image).to_be_hidden()
    find("#video-list button").first.click()
    expect(find("#video-hint")).to_contain_text("Korábbi eltolással")
    expect(find("#video-observe")).to_be_disabled()
    page.set_viewport_size({"width": 390, "height": 844})
    assert find("#video-panel").evaluate("panel => panel.scrollWidth<=panel.clientWidth")
    find("#video-settings summary").click()
    page.once("dialog", lambda dialog: dialog.accept())
    find("#video-detach").click()
    expect(find("#video-status")).to_contain_text("Nincs hozzárendelt")
    find("#video-close").click()
    find("[data-panel=records]").click()
    page.once("dialog", lambda dialog: dialog.accept())
    record.get_by_text("Eltávolítás a kontextusból").click()
    find("#review-commit").click()
    expect(find("#record-count")).to_have_text("1")
    find("#row-1 .source").click()
    expect(find("#protect-target")).to_be_checked()
    expect(find("#target-editor")).to_have_value("Piros?")
    expect(find("#start-time")).to_have_value("00:00:01,000")
    expect(find("#end-time")).to_have_value("00:00:02,000")
    assert subtitle.read_text(encoding="utf-8") == SOURCE
    assert video.is_file() and not errors, errors


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        root = Path(folder)
        subtitle, video = fixture(root)
        workspace = root / "work"
        launch = launch_gui(workspace, allowed_root=root, no_browser=True)
        try:
            browser = pw.chromium.launch(headless=True)
            try:
                smoke(browser.new_page(viewport={"width": 1180, "height": 960}), launch, subtitle, video)
            finally:
                browser.close()
        finally:
            stop_api(workspace)
            # Shutdown is asynchronous. Let the server release its Windows file locks.
            time.sleep(0.5)
    print("Video smoke OK")
