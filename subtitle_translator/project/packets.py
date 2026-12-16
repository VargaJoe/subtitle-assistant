"""Whole-unit agent packets and lossless text exchange for CLI clients."""

from collections import Counter
import json
import re

from .common import _hash, _json, _now
from .errors import ProjectError
from .grouping import validate_mapping
from .library import _check
from .story import glossary_notes
from .translation import _safe_text


def key(unit):
    return unit["source_entries"][0]["ordinal"]


def partition(units, parts, number):
    parts = min(parts, len(units))
    _check(type(number) is int and 1 <= number <= parts, "Choose an existing packet part")
    start = len(units) * (number - 1) // parts
    end = len(units) * number // parts
    return units[start:end], units[max(0, start-2):start], units[end:end+2]


def _effective(record):
    if "shared_from" not in record:
        return record
    # Which units are in scope is already encoded by context membership.
    # Shared versions come from the authoring node, not materialization.
    return {k: v for k, v in record.items() if k not in ("version", "start", "end")}


def _signature(unit, records):
    # Include effective decisions, protected targets, timing/version and all
    # unit boundaries. A global project revision alone is too coarse.
    stamp = {"id": unit["unit_id"], "members": unit["source_entries"],
             "writable": unit["writable_entry_ids"],
             "context": [_effective(records[k]) for k in sorted(unit["context_ids"])]}
    return _hash(_json(stamp).encode())


def drafts(db, run, batch, units):
    records = {r["id"]: r for r in batch["context"]["records"]}
    rows = list(db.execute("SELECT * FROM workflow_drafts WHERE run_id=? AND project_id=?",
                           (run, batch["project_id"])))
    saved = {row["unit_id"]: row for row in rows}
    previous_by_id = {entry["entry_id"]: row for row in rows for entry in json.loads(row["targets_json"])}
    result = {}
    for unit in units:
        row = saved.get(unit["unit_id"])
        if row is None:
            row = next((previous_by_id[i] for i in unit["entry_ids"] if i in previous_by_id), None)
        fingerprint = _signature(unit, records)
        info = {"fingerprint": fingerprint, "state": "new"}
        if row:
            info.update(previous_batch_id=row["batch_id"], targets=json.loads(row["targets_json"]))
            if row["fingerprint"] == fingerprint:
                info["state"] = "reusable"
            else:
                info["state"] = "changed"
                info["current_context_ids"] = unit["context_ids"]
        result[key(unit)] = info
    return result


def describe_changes(db, units, saved):
    previous = {}
    for unit in units:
        info = saved[key(unit)]
        if info["state"] != "changed":
            continue
        bid = info["previous_batch_id"]
        if bid not in previous:
            old = json.loads(db.execute("SELECT payload_json FROM batches WHERE batch_id=?", (bid,)).fetchone()[0])
            previous[bid] = ({eid: u for u in old["units"] for eid in u["entry_ids"]},
                             {r["id"]: r for r in old["context"]["records"]})
        lookup, records = previous[bid]
        old_unit = next(lookup[i] for i in unit["entry_ids"] if i in lookup)
        info["previous"] = {"members": old_unit["source_entries"], "writable": old_unit["writable_entry_ids"],
                            "context": [records[i] for i in old_unit["context_ids"]]}


def _encode(text):
    return text.replace("\\", "\\\\").replace("~", "\\~").replace("|", "\\|").replace("\n", "~")


def _decode(text):
    pieces = [""]
    escaped = False
    for char in text:
        if escaped:
            _check(char in "\\|~", "Unsupported escape in answer")
            pieces[-1] += char
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == "|":
            pieces.append("")
        else:
            pieces[-1] += "\n" if char == "~" else char
    _check(not escaped, "Trailing escape in answer")
    return pieces


def frame_line(record, scope):
    frame = record["frame"]
    state = "STALE - recheck" if record.get("needs_review") else "observation"
    return (f"# {state} {frame['frame_id']} at {frame['pts_ms']}ms{scope} "
            f"(speaker/addressee unknown) = {_encode(record['value'])}")


def compact(packet, brief=False):
    lines = [f"{packet['ticket']} {packet['phase']} {packet.get('batch_id') or '-'} "
             f"{packet['part']}/{packet['parts']} {packet['name']}"]
    for r in packet["records"]:
        scope = f" {r.get('start', 1)}-{r.get('end', '')}" if "start" in r or "end" in r else ""
        who = " ".join(r[k] for k in ("speaker", "addressee") if r.get(k) and r[k] != "unknown")
        if "frame" in r:
            lines.append(frame_line(r, scope))
        else:
            lines.append(f"# {r['kind']}{scope} {who} {r['key']} = {r['value']}")
    if not brief:
        for group in ("before", "units", "after"):
            for u in packet[group]:
                writable = u.get("writable_entry_ids", [])
                raw = []
                for e in u["source_entries"]:
                    text = _encode(e["source_text"])
                    if e["entry_id"] not in writable:
                        text = "[fixed " + text + " => " + _encode(e["target_text"] or "") + "]"
                    raw.append(text)
                label = str(key(u)) if group == "units" else "# neighbor " + str(key(u))
                lines.append(label + " " + "|".join(raw))
                draft = u.get("draft")
                if draft and draft["state"] != "new":
                    lines.append("# " + draft["state"] + " " + "|".join(_encode(e["text"]) for e in draft["targets"]))
    return "\n".join(lines)


def _answers(text, units):
    _check(isinstance(text, str), "Answer must be a string")
    rows = []
    for line in text.splitlines():
        match = re.fullmatch(r"([1-9]\d{0,8})[ \t]+(.+)", line)
        if not match:
            raise ProjectError("invalid_answer", "Expected ordinal and target text", {"line": len(rows)+1})
        rows.append((int(match[1]), _decode(match[2])))
    wanted = [key(u) for u in units]
    actual = [n for n, _ in rows]
    if wanted != actual:
        counts = Counter(actual)
        raise ProjectError("batch_incomplete", "Return each unit key exactly once in order", {
            "missing": sorted(set(wanted) - set(actual)), "unexpected": sorted(set(actual) - set(wanted)),
            "duplicates": [k for k in counts if counts[k] > 1],
            "first_difference": next((a for a, b in zip(wanted, actual) if a != b), None)})
    return dict(rows)


def map_answers(db, run, batch, units, answer, changed_only=False):
    saved = drafts(db, run, batch, units)
    required = [u for u in units if not changed_only or saved[key(u)]["state"] != "reusable"]
    if answer is None:
        _check(not required, "Save the missing or changed units before submission", "draft_incomplete")
        texts = {}
    else:
        texts = _answers(answer, required)
    errors, mapped, notes = [], [], []
    language = db.execute("SELECT target_language FROM projects WHERE project_id=?", (batch["project_id"],)).fetchone()[0]
    for unit in units:
        n = key(unit)
        writable = unit["writable_entry_ids"]
        lookup = {e["entry_id"]: e for e in unit["source_entries"]}
        try:
            values = texts[n] if n in texts else [e["text"] for e in saved[n]["targets"]]
            _check(len(values) == len(writable), "One text per writable timed cue", "batch_incomplete")
            items = [{"entry_id": eid, "text": _safe_text(lookup[eid], value), "state": "translated",
                      "review_state": "agent_reviewed"} for eid, value in zip(writable, values)]
            notes.extend(validate_mapping(unit, items))
            notes.extend(glossary_notes(batch, unit, items, language))
            mapped.append({"unit_id": unit["unit_id"], "entries": items})
        except ProjectError as exc:
            errors.append({"key": n, "code": exc.code, "details": exc.details})
    if errors:
        raise ProjectError("invalid_answer", "Correct the indicated units before saving", {"errors": errors})
    return mapped, saved, notes


def save(db, run, batch, units, mapped, saved, actor):
    db.executemany("""INSERT INTO workflow_drafts VALUES(?,?,?,?,?,?,?,?)
                      ON CONFLICT(run_id,project_id,unit_id) DO UPDATE SET
                      fingerprint=excluded.fingerprint, targets_json=excluded.targets_json,
                      batch_id=excluded.batch_id, actor=excluded.actor, saved_at=excluded.saved_at""",
                   [(run, batch["project_id"], u["unit_id"], saved[key(u)]["fingerprint"],
                     _json([{"entry_id": e["entry_id"], "text": e["text"]} for e in item["entries"]]),
                     batch["batch_id"], actor, _now()) for u, item in zip(units, mapped)])
