"""Playwright demo. Uses only synthetic dialogue and an isolated local workspace."""

import hashlib
import io
import json
from pathlib import Path
import sys
import uuid
import zipfile

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from subtitle_translator.project.gui_host import launch_gui
from subtitle_translator.project.http_api import api_request, stop_api


def smoke():
    root = ROOT / ".local" / "season-demo" / ("browser-" + uuid.uuid4().hex[:8])
    folder = root / "synthetic"
    folder.mkdir(parents=True)
    workspace = root / "work"
    print(root, flush=True)
    for episode in range(20, 0, -1):
        source = (f"1\n00:00:01,000 --> 00:00:04,000\nWhere is the blue kite {episode}?\n\n"
                  "2\n00:00:05,000 --> 00:00:08,000\nIt is on the roof!\n")
        (folder / f"Sárkány.S01E{episode:02d}.en.srt").write_text(source, encoding="utf-8")
    (folder / "ignore.txt").write_text("Ignored by the SRT folder picker.", encoding="utf-8")
    launch = launch_gui(workspace, allowed_root=root, no_browser=True)

    def call(op, **payload):
        if op == "entry.edit":
            payload.update(request_id=str(uuid.uuid4()), actor="Synthetic demo")
            (root / (payload["request_id"] + ".json")).write_text(json.dumps(payload), encoding="utf-8")
        response = api_request(workspace, op, payload)
        assert response["ok"], response
        if op == "entry.edit":
            assert response["request_id"] == payload["request_id"]
        return response["data"]

    def change(pid, cue, text, protected, review="human_reviewed"):
        current = call("project.status", project_id=pid)["project"]
        call("entry.edit", project_id=pid, entry_id=cue["entry_id"], expected_project_revision=current["revision"],
             changes={"target_text": text, "review_state": review, "protected": protected})

    try:
        assert call("doctor")["ready"]
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 960}, accept_downloads=True)
            page.set_default_timeout(12000)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            find = page.locator
            panel = find("#season-dialog")

            def button(name):
                return panel.get_by_role("button", name=name, exact=True)

            def capture(name):
                page.screenshot(path=root / (name + ".png"), full_page=True)

            def close():
                panel.locator("[data-close]").click()

            def fetch_download(locator):
                with page.expect_download(timeout=30000) as item:
                    locator.click()
                download = item.value
                assert download.failure() is None
                return download.path().read_bytes(), download.url

            try:
                page.goto(json.loads(Path(launch["launch_file"]).read_text(encoding="utf-8"))["launch_url"])
                find("#import-open").click()
                find("#import-folder").set_input_files(folder)
                find("#import-destination").select_option("new:season")
                find("#import-count").fill("21")
                find("#import-submit").click()
                expect(find("#import-progress")).to_contain_text("Hiányzó részek · 21")
                expect(find("#import-preview .import-row")).to_have_count(20)
                assert not call("library.get")["projects"]
                find("#import-count").fill("20")
                find("#import-submit").click()
                expect(find("#import-submit")).to_have_text("20 felirat felvétele")
                capture("plan")
                # Lose the successful response and reload. The exact persisted
                # request is reconciled by its receipt without a second apply.
                applied = []

                def lose_response(route):
                    if route.request.post_data_json["operation"] != "collection.apply":
                        return route.continue_()
                    result = route.fetch()
                    applied.append(result.json()["request_id"])
                    route.fulfill(status=200, content_type="application/json", body="{}")

                page.route("**/api/v1/operations", lose_response)
                find("#import-submit").click()
                expect(find("#pending-panel")).to_be_visible()
                page.reload()
                expect(find("#pending-panel")).to_be_visible()
                find("#pending-retry").click()
                expect(find("#pending-panel")).to_be_hidden()
                assert len(applied) == 1 and len(call("library.get")["projects"]) == 20
                page.unroute("**/api/v1/operations", lose_response)
                expect(find("#project-title")).to_have_text("Sárkány.S01E01.en")
                find("#season-open").click()
                expect(find("#deliver-zip")).to_be_disabled()
                expect(find("#require-proofread")).not_to_be_checked()
                button("Futás indítása a kijelöléssel").click()
                expect(find("#season-activity")).to_contain_text("Külső agentre vár")
                active = call("workflow.status")
                assert active["phase"] == "context" and len(active["project_ids"]) == 20
                pids = active["project_ids"]
                capture("progress")
                button("Munkaszakaszok").click()
                expect(panel).to_contain_text("Szomszédos párbeszéd")
                button("Következő szakasz").click()
                expect(panel).to_contain_text("2. szakasz")
                button("Vissza a futáshoz").click()
                close()
                # External edits use the same public service as a supervised agent.
                for episode, pid in enumerate(pids, 1):
                    one, two = call("entry.list", project_id=pid)["items"]
                    change(pid, one, f"Hol van a {episode}. kék sárkány?", True)
                    change(pid, two, "A tetőn van!", False, "agent_reviewed" if episode == 20 else "human_reviewed")
                find("#refresh-projects").click()
                expect(find("#target-editor")).to_have_value("Hol van a 1. kék sárkány?")
                find("#season-open").click()
                expect(find("#deliver-zip")).to_be_enabled()
                archive, url = fetch_download(find("#deliver-zip"))
                http = page.request.get(url)
                assert http.ok and http.body() == archive and http.headers["content-type"].startswith("application/zip")
                manifest, _ = fetch_download(panel.get_by_role("link", name="Jegyzék (JSON)"))
                summary, _ = fetch_download(panel.get_by_role("link", name="Összefoglaló"))
                receipt = json.loads(manifest)
                assert receipt["project_ids"] == pids and receipt["entry_count"] == 40
                assert hashlib.sha256(archive).hexdigest() == receipt["zip_sha256"]
                assert b"20 " in summary and b"40 " in summary
                with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
                    assert bundle.testzip() is None
                    assert bundle.namelist() == [i["filename"] for i in receipt["items"]]
                    for index, entry in enumerate(receipt["items"], 1):
                        data = bundle.read(entry["filename"])
                        assert hashlib.sha256(data).hexdigest() == entry["sha256"]
                        assert f"Hol van a {index}. kék sárkány?".encode() in data
                    first = bundle.read(bundle.namelist()[0])
                alone, _ = fetch_download(button("SRT letöltése").first)
                assert alone == first
                capture("delivery")
                close()
                # A stale download must also fail when a user still has its link.
                one, two = call("entry.list", project_id=pids[0])["items"]
                change(pids[0], two, "Fenn van a tetőn!", False)
                assert not page.request.get(url).ok
                find("#season-open").click()
                expect(find("#season-downloads")).to_contain_text("19 aktuális célfájl")
                button("Kétnyelvű kereső").click()
                find("#review-query").fill("blue kite")
                button("Keresés").click()
                expect(panel).to_contain_text("20 találat")
                button("Ugrás a jelzésre").first.click()
                find("#target-editor").fill("Mentetlen kézi szöveg")
                find("#season-open").click()
                button("Ugrás a jelzésre").nth(1).click()
                expect(find("#target-editor")).to_have_value("Hol van a 2. kék sárkány?")
                find("#season-open").click()
                button("Ugrás a jelzésre").first.click()
                expect(find("#target-editor")).to_have_value("Mentetlen kézi szöveg")
                find("#discard-edit").click()
                find("#season-open").click()
                find("#season-scope").select_option(pids[0])
                find("#review-query").fill("a")
                button("Keresés").click()
                expect(panel).to_contain_text("2 találat")
                for index, text in enumerate(["Merre van a kék sárkány?", "A háztetőn van!"]):
                    button("Javítás felvétele").nth(index).click()
                    panel.locator("textarea").nth(index).fill(text)
                    panel.locator("input[id^=reason-]").nth(index).fill("Rövidebb változat")
                    if not index:
                        button("Kétnyelvű kereső").click()
                button("2 javítás ellenőrzése").click()
                expect(find("#review-body")).to_contain_text("Javaslat")
                expect(find("#review-body")).to_contain_text("újra ellenőrizendő")
                capture("impact")
                # Another client edits between preview and commit. The user
                # keeps both draft corrections, then reviews the fresh basis.
                change(pids[0], two, "Ott van a tetőn!", False)
                find("#review-commit").click()
                expect(find("#review-error")).to_be_visible()
                find("#review-dialog").get_by_role("button", name="Vissza", exact=True).click()
                button("Aktuális változat összehasonlítása").click()
                expect(panel).to_contain_text("Ott van a tetőn!")
                assert panel.locator("textarea").last.input_value() == "A háztetőn van!"
                button("Javítás megtartása az új változathoz").first.click()
                button("Javítás megtartása az új változathoz").first.click()
                button("2 javítás ellenőrzése").click()
                expect(find("#review-body")).to_contain_text("Ott van a tetőn!")
                find("#review-commit").click()
                expect(find("#season-message")).to_contain_text("1 javaslat")
                items = call("entry.list", project_id=pids[0])["items"]
                assert items[0]["target"]["text"] == "Hol van a 1. kék sárkány?"
                assert items[1]["target"]["text"] == "A háztetőn van!"
                button("Ellenőrzési lista").click()
                find("#review-severity").select_option("blocking")
                button("Szűrés").click()
                expect(panel.locator(".review-card").first).to_contain_text("Blokkoló hiba")
                page.set_viewport_size({"width": 390, "height": 844})
                assert panel.evaluate("el => el.scrollWidth <= el.clientWidth")
                capture("mobile")
                page.set_viewport_size({"width": 1440, "height": 960})
                # Save a cited shared rule from a search hit. A Hungarian case
                # ending requires an explicit form, never a prefix match.
                find("#season-scope").select_option(pids[1])
                button("Kétnyelvű kereső").click()
                find("#review-query").fill("roof")
                button("Keresés").click()
                expect(panel).to_contain_text("1 találat")
                button("Közös szabály").click()
                form = panel.locator(".review-form")
                form.locator("[name=kind]").select_option("term")
                form.locator("[name=key]").fill("roof")
                form.locator("[name=value]").fill("tető")
                form.locator("[name=reason]").fill("A ház tetejére utal.")
                button("Hatásvizsgálat").click()
                find("#review-commit").click()
                expect(find("#review-dialog")).to_be_hidden()
                button("Ellenőrzési lista").click()
                find("#review-severity").select_option("advisory")
                find("#review-code").fill("glossary_review")
                button("Szűrés").click()
                button("Ragozott alak felvétele").click()
                form.locator("[name=form]").fill("tetőn")
                form.locator("[name=reason]").fill("Helyhatározórag")
                button("Hatásvizsgálat").click()
                find("#review-commit").click()
                expect(find("#review-dialog")).to_be_hidden()
                expect(panel).to_contain_text("0 találat")
                button("Kétnyelvű kereső").click()
                button("Feljegyzés").click()
                form.locator("[name=code]").select_option("unknown_speaker")
                form.locator("[name=evidence]").fill("A sorban nincs név.")
                form.locator("[name=reason]").fill("A beszélő azonosítása bizonytalan.")
                button("Mentés").click()
                expect(form).to_have_count(0)
                button("Ellenőrzési lista").click()
                find("#review-code").fill("unknown_speaker")
                button("Szűrés").click()
                button("Egyszeri elfogadás").click()
                form.locator("[name=reason]").fill("A név elhagyása indokolt.")
                button("Mentés").click()
                expect(panel).to_contain_text("0 találat")
                find("#review-resolved").check()
                button("Szűrés").click()
                expect(panel).to_contain_text("A név elhagyása indokolt.")
                find("#season-scope").select_option("queue")
                panel.locator('[data-view="delivery"]').click()
                find("#start-proofread").click()
                expect(find("#season-activity")).to_contain_text("Független lektorálás · 0 / 20")
                expect(find("#deliver-zip")).to_be_disabled()
                for part in (1, 2):
                    options = dict(index=20, part=part, actor="Synthetic independent reader")
                    packet = call("proofread.packet", **options)
                    call("proofread.submit", **options, reviewed=True, ticket=packet["ticket"],
                         answer="2 speed A tetőn!" if part == 2 else "", request_id=str(uuid.uuid4()))
                button("Frissítés").click()
                expect(find("#season-activity")).to_contain_text("Független lektorálás · 1 / 20")
                expect(find("#season-downloads")).to_contain_text("Lektorálva · 2 jelzés · 1 javítás")
                button("Lektori javítások").click()
                expect(panel).to_contain_text("Lektorálás előtt")
                expect(panel).to_contain_text("A tetőn van!")
                expect(panel).to_contain_text("A tetőn!")
                capture("proofreading")
                assert not errors, errors
                print("PASS 20-project browser plan, workflow, ZIP/HTTP, manifest, SRT, stale link, search and corrections")
            except Exception:
                print(errors)
                for selector in ("#season-error", "#review-error", "#import-error", "#global-message"):
                    if find(selector).is_visible():
                        print(selector, find(selector).inner_text())
                capture("failure")
                raise
            finally:
                browser.close()
    finally:
        stop_api(workspace)


if __name__ == "__main__":
    smoke()
