"""Replay the Felhőposta tutorial through the local API, without a model."""

import hashlib
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from subtitle_translator.project.gui_host import launch_gui
from subtitle_translator.project.http_api import api_request
from subtitle_translator.project.srt import parse_source


SAMPLE = Path(__file__).with_name("cloud-mail.en.srt")
ACTOR = "Felhőposta · demó"
HU = {
    1: "[Csengetés]",
    2: "Csomag a Holdnak?",
    3: "A címkén nincs cím.",
    4: "Ha lekéssük az utolsó felhőt,",
    5: "hajnalig várhatunk.",
    6: "Pip, eléred a csengőt?",
    7: "[Két csengetés]",
    8: "<i>Következő megálló: a Hold!</i>",
}


def run():
    workspace = ROOT / ".local" / "cloud-mail" / uuid.uuid4().hex[:12]
    workspace.mkdir(parents=True)
    print(f"Munkatér: {workspace}\nA böngészőben ezt a fájlt nyisd meg:\n{SAMPLE}")
    launch_gui(workspace, allowed_root=workspace)

    def call(op, **args):
        # The API client assigns the UUID and journals each mutation before sending.
        reply = api_request(workspace, op, args)
        if not reply["ok"]:
            raise SystemExit(f"{op}: {reply['error']['code']} · {reply.get('request_id') or ''}")
        return reply["data"]

    def wait(message, ready):
        while True:
            input(message + " Utána itt nyomj Entert. ")
            if ready():
                return
            print("A várt állapot még nem látszik. Ellenőrizd a böngészőben a mentést.")

    wait("Hozd létre az angol → magyar projektet.", lambda: call("project.list")["total"])
    projects = call("project.list")
    project = projects["items"][0]
    raw = SAMPLE.read_bytes()
    if (projects["total"] != 1 or project["revision"] != 1
            or project["source_sha256"] != hashlib.sha256(raw).hexdigest()
            or (project["source_language"], project["target_language"]) != ("en", "hu")):
        raise SystemExit("A demó csak a frissen importált angol → magyar mintával indul.")
    pid = project["project_id"]
    source = {e.ordinal: e.text for e in parse_source(raw).entries}

    def status():
        return call("job.status", project_id=pid)

    def activity(phase, ttl=120):
        call("job.activity", project_id=pid, agent_label=ACTOR, phase=phase, ttl_seconds=ttl)

    def prepare(max_chars=6000):
        job = status()
        if job["state"] in {"paused", "pause_requested", "cancelled"}:
            raise SystemExit("A demó leállt. A mentett munka megmaradt.")
        batch = call("batch.prepare", project_id=pid, actor=ACTOR, max_chars=max_chars,
                     expected_project_revision=job["project_revision"])["batch"]
        if not batch:
            raise SystemExit("Nincs fordítható bejegyzés. A mentett munka megmaradt.")
        return batch

    def submit(batch, proposal=False):
        translations = []
        for unit in batch["units"]:
            entries = []
            for cue in unit["source_entries"]:
                if cue["entry_id"] not in unit["writable_entry_ids"]:
                    continue
                n = cue["ordinal"]
                expected = source[n]
                if cue["source_text"] != expected and not (
                        n == 3 and cue["source_text"] == expected.replace("adress", "address")):
                    raise SystemExit(f"A(z) {n}. forrássor eltér a gyakorlattól. Nem írtam át.")
                entries.append(dict(entry_id=cue["entry_id"],
                                    text="Pötty, eléred a csengőt?" if proposal else HU[n],
                                    state="draft" if proposal else "translated",
                                    review_state="unchecked" if proposal else "agent_reviewed"))
            translations.append(dict(unit_id=unit["unit_id"], entries=entries))
        job = status()
        if job["state"] == "pause_requested":
            activity("paused")
        if job["state"] in {"paused", "pause_requested", "cancelled"} or job["batch_id"] != batch["batch_id"]:
            raise SystemExit("Megállt a munka vagy új változat érkezett. Nem küldtem be a csomagot.")
        fields = ("batch_id", "expected_project_revision", "context_revision", "source_sha256")
        call("batch.submit", actor=ACTOR, translations=translations, **{k: batch[k] for k in fields})

    # Fit the first three cues, leaving the two-part sentence (4–5) together.
    submit(prepare(max_chars=100))
    # Editing while paused makes this batch obsolete. Fetch fresh units on resume.
    prepare()
    wait("3/8 · Kattints a Szünet kérése gombra.", lambda: status()["state"] == "pause_requested")
    activity("paused")
    wait("Javítsd a 2., 3. és 1. sort az útmutató szerint, majd kattints a Folytatásra.",
         lambda: status()["state"] == "pending")
    job = status()
    batch = call("batch.get", batch_id=job["batch_id"])["batch"] if job["batch_id"] else prepare()
    activity("translating", ttl=12)
    input("Figyeld az életjelet. Az Elavult munkajelzés után itt nyomj Entert. ")
    submit(batch)
    activity("finished")
    wait("Mentsd a Pip → Pötty névhasználatot, majd készíts célzott újrafordítást.",
         lambda: status()["batch_id"])
    batch = call("batch.get", batch_id=status()["batch_id"])["batch"]
    selection = [e["ordinal"] for u in batch["units"] for e in u["source_entries"]]
    if (batch["mode"] != "proposal" or selection != [6] or not any(
            r["kind"] == "name" and r["key"] == "Pip" and r["value"] == "Pötty"
            for r in batch["context"]["records"])):
        raise SystemExit("Csak a 6. sorhoz és a Pip → Pötty döntéshez van mintajavaslat.")
    submit(batch, proposal=True)
    print("A Javaslatok lapon hasonlítsd össze a két szöveget. A döntés a tiéd.")


if __name__ == "__main__":
    try:
        run()
    except (KeyboardInterrupt, EOFError):
        print("\nA demó megszakadt. A böngészőben mentett változatok megmaradtak.")
