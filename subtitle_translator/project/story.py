"""Versioned story facts, scene suggestions and unit-level applicability."""

import json
from pathlib import Path
import re
import uuid

from .common import _hash, _json, _now
from .errors import ProjectError
from .grouping import translation_units

GLOSSARY = ("name", "nickname", "term", "phrase", "rank")
KINDS = GLOSSARY + ("identity", "story", "genre", "tone", "character", "relationship",
                    "address", "scene", "speaker", "question")
SCOPES = ("series", "film", "episode", "scene")
ORIGINS = ("metadata", "observation", "inference", "human")


def candidate(path):
    stem = Path(path).stem
    episode = re.search(r"(?i)\bS(\d{1,3})[ ._-]*E(\d{1,4})\b", stem.replace("_", " "))
    year = re.search(r"\b(?:19|20)\d{2}\b", stem.replace("_", " "))
    end = min([m.start() for m in (episode, year) if m] or [len(stem)])
    title = re.sub(r"[._]+", " ", stem[:end]).strip(" -([")
    return {"title": title or stem, "year": int(year[0]) if year else None,
            "season": int(episode[1]) if episode else None, "episode": int(episode[2]) if episode else None,
            "origin": "inference", "source": Path(path).name}


def _check(condition, message):
    if not condition:
        raise ProjectError("invalid_context", message)


def _text(value, size=160):
    return isinstance(value, str) and 0 < len(value.strip()) and len(value) <= size and "\x00" not in value


def validate_record(raw, project, ids, records, actor):
    required = {"key", "value", "kind", "scope", "origin", "source"}
    optional = {"id", "aliases", "forms", "speaker", "addressee", "start", "end", "evidence_ids"}
    _check(isinstance(raw, dict) and required <= set(raw) <= required | optional,
           "Check required and unsupported context fields")
    _check(raw["kind"] in KINDS and raw["scope"] in SCOPES and raw["origin"] in ORIGINS,
           "Unknown kind, scope or origin")
    for key, limit in (("key", 160), ("value", 4000), ("source", 1000), ("speaker", 160), ("addressee", 160)):
        _check(key not in raw or _text(raw[key], limit), f"Invalid {key} (1–{limit} characters)")
    for key in ("aliases", "forms", "evidence_ids"):
        values = raw.get(key, [])
        _check(isinstance(values, list) and len(values) <= 64 and all(_text(v) for v in values)
               and len(set(values)) == len(values), f"Invalid {key} list")
    _check(all(i in ids for i in raw.get("evidence_ids", [])), "Evidence must belong to this project")
    _check(raw["kind"] != "scene" or raw["scope"] == "scene", "Scenes require a scene range")
    if raw["scope"] == "scene":
        _check(type(raw.get("start")) is int and type(raw.get("end")) is int
               and 1 <= raw["start"] <= raw["end"] <= len(ids), "Invalid inclusive ordinal range")
    else:
        _check(not ({"start", "end"} & set(raw)), "Ranges require scene scope")
    record = dict(raw)
    if "id" in raw:
        _check(isinstance(raw["id"], str) and raw["id"] in records, "Unknown context record")
        previous = records[raw["id"]]
        if "inherited_from" in previous:
            record["inherited_from"] = previous["inherited_from"]
    else:
        record["id"] = "ctx_" + uuid.uuid4().hex
    if raw["kind"] in ("address", "relationship", "speaker", "scene"):
        record.setdefault("speaker", "unknown")
        record.setdefault("addressee", "unknown")
    record.update(version=project["context_revision"] + 1, actor=actor)
    return record


def load_records(connection, project_id):
    records = {}
    for row in connection.execute("SELECT delta_json FROM context_changes WHERE project_id=? ORDER BY version",
                                  (project_id,)):
        for key, value in json.loads(row[0]).items():
            if value is None:
                records.pop(key, None)
            else:
                records[key] = value
    # Current views use today's folder names. Saved batches and history keep
    # their original provenance without invalidating translations on rename.
    shared = [r["shared_from"] for r in records.values() if "shared_from" in r]
    if shared:
        names = {key: connection.execute("SELECT name FROM library_nodes WHERE id=?", (key,)).fetchone()[0]
                 for key in {s["node_id"] for s in shared}}
        for source in shared:
            source["name"] = names[source["node_id"]]
    return records


def _contains(text, variants):
    text = " ".join(text.casefold().split())
    return any(re.search(r"(?<!\w)(?<!\w[-‐‑])" + re.escape(" ".join(v.casefold().split())) + r"(?!\w|[-‐‑]\w)", text)
               for v in variants)


def rule_key(record):
    kind = "glossary" if record["kind"] in GLOSSARY else record["kind"]
    if kind in ("address", "relationship"):
        direction = tuple(record.get(k, "unknown").strip().casefold() for k in ("speaker", "addressee"))
        if "unknown" not in direction:
            return (kind, *direction)
    return (kind, record["key"].strip().casefold())


def relevant(records, unit):
    first, last = unit["source_entries"][0]["ordinal"], unit["source_entries"][-1]["ordinal"]
    active, characters = [], []
    applicable = []
    priorities = {}
    observations = [r for r in records.values() if r["kind"] in ("scene", "speaker")
                    and r.get("start", first) <= last and r.get("end", last) >= first]
    speakers = [r for r in observations if r["kind"] == "speaker"] or observations
    for record in records.values():
        if record.get("start", first) > last or record.get("end", last) < first:
            continue
        if record["kind"] == "address" and speakers:
            # Direction is meaningful only where the participants are known.
            if not any(all(r.get(k, "unknown") == "unknown" or record.get(k, "unknown") == "unknown"
                           or r[k].casefold() == record[k].casefold() for k in ("speaker", "addressee"))
                       for r in speakers):
                continue
        # A local rule wins only within its actual range. The library has
        # already selected the closest ancestor for each shared key.
        priority = 0 if "shared_from" in record else 2 if record["scope"] == "scene" else 1
        key = rule_key(record)
        priorities[key] = max(priority, priorities.get(key, 0))
        applicable.append((record, key, priority))
    for record, key, priority in applicable:
        if priority < priorities[key]:
            continue
        if record["kind"] in (*GLOSSARY, "character"):
            characters.append(record)
        else:
            active.append(record)
    # A name may be relevant even without a vocative in the current dialogue.
    participants = " ".join(r[k] for r in active for k in ("speaker", "addressee")
                            if r.get(k) and r[k] != "unknown")
    for record in characters:
        text = unit["source_text"]
        if record["kind"] not in ("term", "phrase", "rank"):
            text += " " + participants
        if _contains(text, [record["key"], *record.get("aliases", [])]):
            active.append(record)
    return active


def coverage(records, units):
    result = {key: [] for key in records}
    for unit in units:
        for record in relevant(records, unit):
            result[record["id"]].extend(e["ordinal"] for e in unit["source_entries"])
    return result


def context_for_batch(records, units, version):
    used = {}
    for unit in units:
        matches = relevant(records, unit)
        unit["context_ids"] = [r["id"] for r in matches]
        used.update((r["id"], r) for r in matches)
    return {"version": version, "records": list(used.values())}


def glossary_notes(payload, unit, mapped, language=""):
    texts = {e["entry_id"]: e["text"] for e in mapped}
    target = " ".join(texts.get(e["entry_id"], e.get("target_text") or "") for e in unit["source_entries"])
    records = [r for r in payload.get("context", {}).get("records", []) if r["id"] in unit["context_ids"]]
    return glossary_checks(records, unit, target, language)


def glossary_checks(records, unit, target, language=""):
    from .hungarian import inflected_name, is_hungarian
    for record in records:
        if (record["kind"] in GLOSSARY
                and _contains(unit["source_text"], [record["key"], *record.get("aliases", [])])
                and not _contains(target, [record["value"], *record.get("forms", [])])
                and not (is_hungarian(language) and inflected_name(record, target))):
            # Morphology and register require a reader. This is a question, not a verdict.
            yield {"code": "glossary_review", "unit_id": unit["unit_id"], "record_id": record["id"]}


def glossary_identity(unit, record_id):
    """The same accepted spelling should disappear from both review surfaces."""
    stamp = [unit["unit_id"], record_id,
             [(e["entry_id"], e["required_version"], e["target_text"]) for e in unit["source_entries"]]]
    return _hash(_json(stamp).encode("utf-8"))


def glossary_questions(records, units, accepted=(), language=""):
    """Use the accepted variants to suggest checks, leaving explicit human decisions intact."""
    for unit in units:
        members = unit["source_entries"]
        if not all(e["target_text"] for e in members) or all(e["review_state"] == "human_reviewed" for e in members):
            continue
        text = " ".join(e["target_text"] for e in members)
        for note in glossary_checks(relevant(records, unit), unit, text, language):
            if accepted and glossary_identity(unit, note["record_id"]) in accepted:
                continue
            yield dict(note, ordinals=[e["ordinal"] for e in members])


def pending_comparisons(connection, project_id, units):
    """Compare the original complete unit, including its required context version."""
    starts = {u["entry_ids"][0]: u for u in units}
    current = {e["entry_id"]: e for u in units for e in u["source_entries"]}
    for row in connection.execute(
            "SELECT * FROM proposals WHERE project_id=? AND state='pending' ORDER BY rowid", (project_id,)):
        items = json.loads(row["entries_json"])
        unit = starts.get(items[0]["entry_id"])
        valid = unit is not None and unit["source_entries"] == [item["before"] for item in items]
        yield {"proposal_id": row["proposal_id"], "actor": row["actor"], "batch_id": row["batch_id"],
               "context_revision": row["context_revision"], "state": "pending" if valid else "stale",
               "entries": [{"entry_id": item["entry_id"], "text": item["text"],
                            "ordinal": item["before"]["ordinal"], "protected": bool(item["before"]["protected"]),
                            "current": current[item["entry_id"]]["target_text"]} for item in items]}


def changed_coverage(records, updated, delta, units):
    old, new = coverage(records, units), coverage(updated, units)
    affected = set()
    for key in old.keys() | new.keys():
        before, after = set(old.get(key, [])), set(new.get(key, []))
        # A dated rule can shorten the effective range of an unchanged
        # predecessor. Its overlapping cues still use the same decision.
        old_source = records.get(key, {}).get("shared_from")
        same_rule = old_source and old_source == updated.get(key, {}).get("shared_from")
        affected.update(before | after if key in delta and not same_rule else before ^ after)
    return affected


def save_delta(connection, project, actor, delta, ordinals):
    pid, version = project["project_id"], project["context_revision"] + 1
    connection.execute("INSERT INTO context_changes VALUES (?,?,?,?,?,?)",
                       (pid, version, actor, _now(), _json(delta), _json(sorted(ordinals))))
    connection.executemany(
        """INSERT INTO context_impacts(entry_id, required_version)
           SELECT entry_id, ? FROM entries WHERE project_id=? AND ordinal=?
           ON CONFLICT(entry_id) DO UPDATE SET required_version=excluded.required_version""",
        [(version, pid, n) for n in ordinals])
    connection.execute("UPDATE projects SET context_revision=? WHERE project_id=?", (version, pid))
    if ordinals:
        connection.execute("""UPDATE jobs SET state='pending',phase='waiting'
                              WHERE project_id=? AND state='completed'""", (pid,))


def invalidate_evidence(connection, project, actor, entries, working):
    """Re-evaluate evidence and grouping without changing original time anchors."""
    records = load_records(connection, project["project_id"])
    if not records:
        return
    n = working["ordinal"]
    old_units = translation_units(project["project_id"], entries)
    new = list(entries)
    new[n - 1] = working
    new_units = translation_units(project["project_id"], new)
    before, after = coverage(records, old_units), coverage(records, new_units)
    delta, affected = {}, set()
    for key, record in records.items():
        cites = working["entry_id"] in record.get("evidence_ids", [])
        local = record.get("start", 0) <= n <= record.get("end", 0)
        if cites or (local and (record["origin"] in ("observation", "inference") or record["kind"] == "scene")):
            delta[key] = {**record, "needs_review": True, "version": project["context_revision"] + 1}
            affected.update(before[key] + after[key])
        else:
            affected.update(set(before[key]) ^ set(after[key]))
    if affected or delta:
        save_delta(connection, project, actor, delta, affected)


def _topics(units):
    return {word for u in units for word in re.findall(r"\w{5,}", u["source_text"].casefold())}


def suggest_scenes(units):
    """Only unit boundaries are candidates. Never edit a cue to make it fit."""
    scenes = []
    for i, unit in enumerate(units):
        first, last = unit["source_entries"][0], unit["source_entries"][-1]
        reasons = []
        if not i:
            reasons.append("start")
        else:
            gap = first["original_start_ms"] - scenes[-1]["end_ms"]
            if gap >= 5000:
                reasons.append("gap")
            if re.match(r"(?i)^(?:\[|\(|♪|♫|meanwhile\b|later\b|the next day\b)", unit["source_text"]):
                reasons.append("marker")
            if gap >= 1800:
                left, right = _topics(units[max(0, i-3):i]), _topics(units[i:i+3])
                if len(left) >= 2 and len(right) >= 2 and not left.intersection(right):
                    reasons.append("topic")
        if reasons:
            scenes.append({"start": first["ordinal"], "start_ms": first["original_start_ms"], "reasons": reasons})
        scenes[-1].update(end=last["ordinal"], end_ms=last["original_end_ms"])
    return scenes
