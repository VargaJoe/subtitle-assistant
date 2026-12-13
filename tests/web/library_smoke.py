"""Optional Playwright smoke for a new, isolated project library."""

import json
from pathlib import Path
import sys
import uuid

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from subtitle_translator.project.gui_host import launch_gui
from subtitle_translator.project.http_api import api_request, stop_api


def subtitle(name, text="Hello, Red!"):
    return {"name": name, "mimeType": "text/plain",
            "buffer": f"1\n00:00:01,000 --> 00:00:03,000\n{text}\n".encode()}


def smoke():
    root = ROOT / ".local" / "project-library" / ("browser-" + uuid.uuid4().hex[:8])
    root.mkdir(parents=True)
    workspace = root / "work"
    print(root, flush=True)
    launch = launch_gui(workspace, allowed_root=root, no_browser=True)

    def read(operation="library.get", **args):
        response = api_request(workspace, operation, args)
        assert response["ok"], response
        return response["data"]

    try:
        assert read("doctor")["ready"]
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 960})
            page.set_default_timeout(6000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            find = page.locator

            def button(text):
                return page.get_by_role("button", name=text, exact=True)

            def edit(name):
                button(name + " szerkesztése").click()

            def save(*, preview=False):
                find("#library-save").click()
                if preview:
                    find("#review-commit").click()
                expect(find("#library-dialog")).to_be_hidden()
                expect(find("#library-new")).to_be_enabled()

            def capture(name):
                page.screenshot(path=root / (name + ".png"), full_page=True)

            try:
                page.goto(json.loads(Path(launch["launch_file"]).read_text(encoding="utf-8"))["launch_url"])
                find("#library-new").click()
                find("#library-kind").select_option("series")
                find("#library-name").fill("Kikötő")
                save()
                edit("Kikötő")
                button("＋ Évad vagy epizód").click()
                find("#library-name").fill("Első évad")
                save()
                edit("Kikötő")
                button("＋ Új szabály").click()
                find("#shared-kind").select_option("nickname")
                find("#shared-key").fill("Red")
                find("#shared-value").fill("Piros")
                find("#shared-source").fill("Szereplőlista")
                save(preview=True)
                edit("Első évad")
                find("#library-dialog").get_by_role("button", name="Felirat megnyitása").click()
                find("#import-file").set_input_files([subtitle("Kikötő.S01E02.srt", "Good morning, Red!"), subtitle("Kikötő.S01E01.srt")])
                expect(find("#preview-name-0")).to_have_value("Kikötő.S01E01")
                find("#preview-name-0").fill("Első")
                find("#preview-name-1").fill("Második")
                button("Feljebb · Kikötő.S01E02.srt").click()
                expect(find("#preview-name-0")).to_have_value("Második")
                button("Feljebb · Kikötő.S01E01.srt").click()
                expect(find("#preview-name-0")).to_have_value("Első")
                expect(find("#preview-episode-0")).to_have_value("1")
                capture("import")
                find("#import-submit").click()
                expect(find("#import-progress")).to_contain_text("2 kijelölt felirat")
                assert not read()["projects"]
                find("#import-submit").click()
                expect(find("#project-title")).to_have_text("Első")
                data = read()
                episodes = sorted((n for n in data["nodes"] if n["kind"] == "episode"), key=lambda n: n["position"])
                assert [n["name"] for n in episodes] == ["Első", "Második"]
                pids = [next(p["project_id"] for p in data["projects"] if p["node_id"] == n["id"]) for n in episodes]
                find("[data-panel=records]").click()
                expect(find("#context-list")).to_contain_text("Közös · Kikötő")
                expect(find("#context-list").get_by_role("button", name="Szerkesztés", exact=True)).to_have_count(0)
                button("Helyi kivétel").click()
                find("#record-value").fill("Vörös")
                find("#context-save").click()
                find("#review-commit").click()
                expect(find("#context-form")).to_be_hidden()
                assert [r["value"] for r in read("context.get", project_id=pids[1])["records"]] == ["Piros"]
                find("[data-panel=records]").click()
                button("Közössé tétel").click()
                page.once("dialog", lambda dialog: dialog.accept())
                save(preview=True)
                assert any(n["id"] == episodes[0]["id"] and n["records"][0]["value"] == "Vörös"
                           for n in read()["nodes"])
                expect(find("#row-1")).to_be_visible()
                capture("library")
                find("#queue-open").click()
                button("Mindet kijelölöm").click()
                save()
                assert read()["queue"]["project_ids"] == pids
                find("#queue-open").click()
                button("Sor szüneteltetése").click()
                expect(find("#queue-summary")).to_contain_text("Szünetel")
                page.reload()
                expect(find("#queue-summary")).to_contain_text("Szünetel")
                find("#queue-open").click()
                button("Sor folytatása").click()
                expect(find("#queue-summary")).to_contain_text("Folyamatban")
                find("#queue-open").click()
                page.once("dialog", lambda dialog: dialog.accept())
                button("Sor leállítása").click()
                expect(find("#queue-summary")).to_contain_text("Feliratok kiválasztása")
                edit("2. Második")
                find("#library-name").fill("Következő")
                find("#library-position").fill("1")
                save(preview=True)
                assert next(n for n in read()["nodes"] if n["name"] == "Következő")["position"] == 1
                edit("2. Következő")
                page.once("dialog", lambda dialog: dialog.accept())
                button("Lomtárba helyezés").click()
                expect(find("#trash-count")).to_have_text("1")
                find("#trash-open").click()
                button("Visszaállítás").click()
                expect(find("#trash-count")).to_have_text("0")
                edit("Kikötő")
                page.once("dialog", lambda dialog: dialog.accept())
                button("Csoport felbontása").click()
                find("#review-commit").click()
                expect(find("#trash-count")).to_have_text("1")
                assert all(not p["deleted"] and p["node_id"] is None for p in read()["projects"])
                # The common plan must reject a malformed file before the first write.
                find("#import-open").click()
                broken = {**subtitle("Broken.srt"), "buffer": b"not an SRT"}
                find("#import-file").set_input_files([subtitle("Dél.srt", "South."), broken, subtitle("Észak.srt", "North.")])
                find("#import-create").click()
                find("#library-name").fill("Filmek")
                save()
                find("#import-submit").click()
                expect(find("#import-preview")).to_contain_text("Hibás SRT")
                assert len(read()["projects"]) == 2
                expect(find("#preview-name-1")).to_have_value("Broken")
                button("Kihagyás").nth(1).click()
                find("#import-submit").click()
                expect(find("#import-submit")).to_have_text("2 felirat felvétele")
                find("#import-submit").click()
                expect(find("#project-title")).to_have_text("Dél")
                data = read()
                films = sorted((n for n in data["nodes"] if n["kind"] == "film"), key=lambda n: n["position"])
                assert [n["name"] for n in films] == ["Dél", "Észak"]
                assert len(data["projects"]) == 4
                edit("Második")
                find("#library-parent").select_option(films[0]["id"])
                save(preview=True)
                assert sum(p["node_id"] == films[0]["id"] for p in read()["projects"]) == 2
                capture("variants")
                page.set_viewport_size({"width": 390, "height": 844})
                find("#sidebar-toggle").click()
                edit("Második")
                find("#library-name").fill("Önálló")
                find("#library-target").fill("de")
                capture("mobile")
                assert find("#library-dialog").evaluate("el => el.scrollWidth <= el.clientWidth")
                save(preview=True)
                assert any(p["name"] == "Önálló" and p["target_language"] == "de" for p in read()["projects"])
                assert not errors, errors
                print("PASS library / ordered season import / shared and local rules / queue / trash / mobile editing")
            except Exception:
                print(errors)
                capture("failure")
                raise
            finally:
                browser.close()
    finally:
        stop_api(workspace)


if __name__ == "__main__":
    smoke()
