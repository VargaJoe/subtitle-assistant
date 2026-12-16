"""Optional Chromium smoke. Run from repository root with Python Playwright installed."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import uuid

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from subtitle_translator.project.gui_host import launch_gui
from subtitle_translator.project.http_api import api_request, stop_api
from subtitle_translator.project.store import APPLICATION_ID, SCHEMA, TRANSLATION_SCHEMA

SOURCE = """1
00:00:01,000 --> 00:00:03,000
Doctor, will you wait?

2
00:00:04,000 --> 00:00:06,000
Will you stay?

3
00:00:15,000 --> 00:00:18,000
[DOOR CLOSES]
"""


def smoke():
    root = ROOT / ".local" / "m3-m7b" / ("browser-" + uuid.uuid4().hex[:8])
    root.mkdir(parents=True)
    workspace = root / "work"
    source = root / "Harbor.S02E03.srt"
    source.write_text(SOURCE, encoding="utf-8")
    print(root, flush=True)

    def call(op, **args):
        if op in ("project.import", "entry.edit", "batch.submit", "context.edit"):
            args["request_id"] = str(uuid.uuid4())
            (root / (args["request_id"] + ".json")).write_text(json.dumps({"operation": op, "arguments": args}))
        envelope = api_request(workspace, op, args)
        assert envelope["ok"], envelope.get("error")
        return envelope["data"]

    def capture(name):
        page.screenshot(path=root / (name + ".png"), full_page=True)

    # A new empty v2 database tests the GUI migration prompt without touching an owner workspace.
    workspace.mkdir()
    with closing(sqlite3.connect(workspace / "workspace.sqlite3")) as connection, connection:
        for statement in SCHEMA + TRANSLATION_SCHEMA:
            connection.execute(statement)
        connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
        connection.execute("PRAGMA user_version=2")
    launch = launch_gui(workspace, allowed_root=root, no_browser=True)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(json.loads(Path(launch["launch_file"]).read_text(encoding="utf-8"))["launch_url"])
            page.get_by_role("button", name="Munkatér frissítése").click(timeout=7000)
            expect(page.locator("#global-message")).to_contain_text("munkatér frissítve")
            browser.close()
        assert call("doctor")["schema_version"] == 5 and (workspace / "before-schema-v2.sqlite3").is_file()
        launch = launch_gui(workspace, allowed_root=root, no_browser=True)
        pid = call("project.import", input_path=str(source))["project"]["project_id"]
        ids = [e["entry_id"] for e in call("entry.list", project_id=pid)["items"]]
        for revision, text in enumerate(["Doktor úr, megvárna?", "Itt maradna?"], 1):
            call("entry.edit", project_id=pid, entry_id=ids[revision-1], expected_project_revision=revision,
                 changes=dict(target_text=text, review_state="human_reviewed", protected=revision == 1))

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 960})
            page.set_default_timeout(7000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            find = page.locator
            try:
                page.goto(json.loads(Path(launch["launch_file"]).read_text(encoding="utf-8"))["launch_url"])
                expect(find("#context")).to_be_visible()
                find("#row-1 .source").click()
                expect(find("#source-editor")).to_be_focused()
                find("#row-1 .cue-text:not(.source)").click()
                expect(find("#target-editor")).to_be_focused()
                find("[data-panel=records]").click()
                find("#context-new").click()
                find("#record-kind").select_option("address")
                find("#record-scope").select_option("scene")
                find("#record-start").fill("1")
                find("#record-end").fill("2")
                find("#record-key").fill("Anna és a régi barátja")
                find("#record-value").fill("Tegezik egymást.")
                find("#record-source").fill("Rendezői jegyzet")
                find("#record-evidence").fill("1, 2")
                capture("edit")
                find("#context-save").click()
                expect(find("#review-body")).to_contain_text("2 jelzés")
                find("#review-commit").click()
                expect(find("#impact-title")).to_contain_text("2 / 2")
                expect(find("#impact-prepare")).to_be_enabled()
                capture("impact")
                find("#impact-prepare").click()
                expect(find("#context-list")).to_contain_text("batch_")
                job = call("job.status", project_id=pid)
                assert job["batch_id"] and job["freshness"] == "unknown"
                batch = call("batch.get", batch_id=job["batch_id"])["batch"]
                assert batch["context"]["version"] == 1 and batch["mode"] == "proposal"
                assert batch["context"]["records"][0]["value"] == "Tegezik egymást."
                assert batch["context"]["records"][0]["evidence_ids"] == ids[:2]
                assert [u["entry_ids"] for u in batch["units"]] == [[ids[0]], [ids[1]]]
                call("batch.submit", actor="Tesztagent",
                     **{k: batch[k] for k in ("batch_id", "expected_project_revision", "context_revision", "source_sha256")},
                     translations=[{"unit_id": u["unit_id"], "entries": [
                         {"entry_id": u["entry_ids"][0], "text": text, "state": "draft", "review_state": "unchecked"}]}
                         for u, text in zip(batch["units"], ["Doki, megvársz?", "Itt maradsz?"])])
                expect(find(".proposal")).to_have_count(2)
                expect(find(".proposal").first).to_contain_text("Doktor úr, megvárna?")
                expect(find(".proposal").first).to_contain_text("Doki, megvársz?")
                capture("comparison")
                assert stop_api(workspace)["ok"]
                launch = launch_gui(workspace, allowed_root=root, no_browser=True)
                assert launch["server_started"]
                page.goto(json.loads(Path(launch["launch_file"]).read_text(encoding="utf-8"))["launch_url"])
                find("[data-panel=proposals]").click()
                expect(find(".proposal")).to_have_count(2)
                page.once("dialog", lambda dialog: dialog.accept())
                find("[data-decision=accept]").first.click()
                expect(find(".proposal")).to_have_count(1)
                find("[data-decision=reject]").click()
                expect(find(".proposal")).to_have_count(0)
                data = call("entry.list", project_id=pid)["items"]
                assert data[0]["target"]["text"] == "Doki, megvársz?" and data[0]["target"]["protected"]
                assert data[1]["target"]["text"] == "Itt maradna?" and data[1]["stale_reasons"] == ["context"]
                assert data[2]["target"] is None
                page.reload()
                expect(find("#target-editor")).to_have_value("Doki, megvársz?")
                capture("reopened")
                find("[data-panel=records]").click()
                find("#context-list").get_by_role("button", name="Szerkesztés", exact=True).click()
                find("#record-value").fill("Még mentetlen próba")
                call("entry.edit", project_id=pid, entry_id=ids[1], changes={"end_ms": 6100},
                     expected_project_revision=call("project.status", project_id=pid)["project"]["revision"])
                expect(find("#context-conflict")).to_be_visible()
                expect(find("#context-save")).to_be_disabled()
                expect(find("#record-value")).to_have_value("Még mentetlen próba")
                find("#context-cancel").click()
                # Save an actual series term and import a different episode through the browser.
                find("#context-new").click()
                find("#record-kind").select_option("nickname")
                find("#record-scope").select_option("series")
                find("#record-key").fill("Red")
                find("#record-aliases").fill("Scarlet")
                find("#record-forms").fill("Pirossal")
                find("#record-value").fill("Piros")
                find("#record-source").fill("Próbaszótár")
                find("#context-save").click()
                find("#review-commit").click()
                expect(find("#context-form")).to_be_hidden()
                find("#import-open").click()
                find("#import-file").set_input_files({
                    "name": "Harbor.S02E04.srt", "mimeType": "text/plain",
                    "buffer": SOURCE.replace("Doctor", "Scarlet").encode("utf-8")})
                find("#import-name").fill("Második részlet")
                find("#import-submit").click()
                expect(find("#project-title")).to_have_text("Második részlet")
                find("[data-panel=records]").click()
                find("#context-inherit").click()
                find("#inherit-project").select_option(pid)
                find("#context-save").click()
                find("#review-commit").click()
                expect(find("#impact-title")).to_contain_text("1 / 1")
                pid2 = next(p["project_id"] for p in call("project.list")["items"] if p["project_id"] != pid)
                inherited = call("context.get", project_id=pid2)["records"]
                assert len(inherited) == 1 and inherited[0]["value"] == "Piros"
                assert inherited[0]["affected"] == [1] and inherited[0]["inherited_from"]["project_id"] == pid
                find("[data-panel=scenes]").click()
                find("#context-list").get_by_role("button", name="Határok szerkesztése").first.click()
                find("#record-value").fill("Az első találkozás")
                find("#context-save").click()
                find("#review-commit").click()
                expect(find("#impact-title")).to_contain_text("2 / 2")
                assert len(call("context.get", project_id=pid2)["records"]) == 2
                print("PASS GUI import → second episode inherits only glossary → edit scene")
                assert not errors, errors
                print("PASS v2 migration → GUI → context → API proposals → server restart → accept/reject → F5 → edit conflict")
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
