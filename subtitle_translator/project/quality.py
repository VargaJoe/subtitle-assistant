"""Live bilingual concordance and cue-level evidence for supervised review."""

from collections import Counter, defaultdict
import json
import math
import re

from ..formatting import format_subtitle_texts
from .common import _hash, _json, _page, _project
from .errors import ProjectError
from .grouping import mapping_errors, partial_styles, profiles, speaker_labels, translation_units
from .hungarian import is_hungarian, translated_role
from .library import _check, _label, _node_map, _order, _pair, _path
from .story import GLOSSARY, _contains, glossary_checks, glossary_identity, load_records, relevant
from .translation import _entries, _final, _public_entry, _require, _stale_reasons

DEFAULTS = {"cps": 20, "high_cps": 30, "line_length": 42, "lines": 2}
SEVERITIES = ("blocking", "advisory", "video")
MAPPING_REASONS = {
    "invalid_translation_formatting": "Hibás vagy lezáratlan formázás a fordításban.",
    "formatting_scope_changed": "Eltér a szín vagy a kiemelés hatóköre.",
    "speaker_markers_changed": "A beszélőváltások jelölése eltér.",
    "accessibility_markers_changed": "Eltérő hangjelzés, dalszövegjel vagy beszélőcímke.",
}
RECAP = re.compile(r"\b(?:previously on|last time on|in the previous episode)\b", re.I)
CREDIT = re.compile(r"\b(?:lyrics|music by|composed by|written by|performed by|subtitles|directed by)\b", re.I)
TITLE_WORDS = frozenset(("a", "an", "the", "of", "for", "and", "in", "on", "from", "to", "with", "by"))
CITATION = ("entry_id", "ordinal", "start_ms", "end_ms", "source_text", "target_text")


def digest(value):
    return _hash(_json(value).encode("utf-8"))


def thresholds(request):
    values = request.get("thresholds", {})
    _require(values, (), DEFAULTS)
    result = {**DEFAULTS, **values}
    _check(all(type(v) in (float, int) and 0 < v <= 100000 and math.isfinite(v)
               for v in result.values()) and result["cps"] <= result["high_cps"]
           and all(type(result[k]) is int for k in ("line_length", "lines")), "Invalid quality thresholds")
    return result


def projects(db, req):
    _check(("node_id" in req) != ("project_id" in req), "Choose a project or a library node")
    nodes = _node_map(db)
    if "project_id" in req:
        _project(db, req["project_id"])
    else:
        _check(isinstance(req["node_id"], str) and req["node_id"] in nodes
               and not nodes[req["node_id"]]["deleted"], "Unknown or deleted library node", "node_not_found")
    result = []
    for pid, node_id, position in db.execute(
            "SELECT project_id,node_id,position FROM placements WHERE project_id NOT IN hidden_projects"):
        path = list(reversed(list(_path(nodes, node_id))))
        if pid != req.get("project_id") and not any(n["id"] == req.get("node_id") for n in path):
            continue
        project = _project(db, pid)
        project.update(path=[n["name"] for n in path], node_id=node_id,
                       order=(*_order(nodes, node_id), position))
        result.append(project)
    return sorted(result, key=lambda p: p["order"])


def cite(entry):
    return {k: entry[k] for k in CITATION} if entry else None


def _plain(text):
    if "<" in text or "&" in text:
        return profiles([text])[0]["plain"]
    return text


def _metrics(text, duration):
    # Existing display rows and new wrap breaks have zero width. Spaces that
    # actually remain within a row count. HTMLParser decodes entities once.
    rows = _plain(text).split("\n")
    widths = list(map(len, rows))
    return dict(duration_ms=duration, lines=len(rows), line_lengths=widths, max_length=max(widths),
                characters=sum(widths), cps=round(sum(widths) * 1000 / duration, 3))


def _cue(project, entries, index, rendered):
    row = entries[index]
    duration = row["end_ms"] - row["start_ms"]
    return {**{k: project[k] for k in ("project_id", "revision", "name", "path", "node_id",
                                      "source_language", "target_language")},
            **cite(row), "protected": bool(row["protected"]), "review_state": row["review_state"],
            "translation_state": row["translation_state"], "stale_reasons": _stale_reasons(row, project["context_revision"]),
            "previous": cite(entries[index - 1]) if index else None,
            "next": cite(entries[index + 1]) if index + 1 < len(entries) else None,
            "export_text": rendered, "source_metrics": _metrics(row["source_text"], duration),
            "target_metrics": _metrics(rendered, duration) if rendered else None}


def _render(entries):
    return format_subtitle_texts(e["target_text"] or "" for e in entries)


def search(db, req):
    _require(req, ("query",), ("project_id", "node_id", "limit", "cursor", "field"))
    limit = req.get("limit", 50)
    offset = _page(limit, req.get("cursor"))
    field = req.get("field", "both")
    _check(field in ("both", "source", "target"), "Choose source, target or both")
    query = _label(req["query"], 500).casefold()
    found = []
    total = 0
    for project in projects(db, req):
        pid = project["project_id"]
        records = load_records(db, pid)
        entries = _entries(db, pid)
        rendered = None
        for unit in translation_units(pid, entries):
            aliases = []
            for rule in relevant(records, unit):
                if rule["kind"] not in (*GLOSSARY, "character"):
                    continue
                names = [rule["key"], *rule.get("aliases", [])]
                forms = [rule["value"], *rule.get("forms", [])]
                if query in (x.casefold() for x in names + forms):
                    aliases.append((rule["id"], names, forms))
            for row, profile in zip(unit["source_entries"], unit["formatting"]):
                source = profile["plain"] if field != "target" else ""
                target = _plain(row["target_text"] or "") if field != "source" else ""
                matches = [rid for rid, names, forms in aliases if _contains(source, names) or _contains(target, forms)]
                if not matches and query not in source.casefold() and query not in target.casefold():
                    continue
                if offset <= total < offset + limit:
                    rendered = rendered or _render(entries)
                    index = row["ordinal"] - 1
                    found.append(dict(_cue(project, entries, index, rendered[index]), record_ids=matches,
                                      unit_id=unit["unit_id"]))
                total += 1
    return dict(items=found, total=total, next_cursor=str(offset + limit) if offset + limit < total else None)


def _speed_notes(side, metrics, limits):
    if not metrics:
        return
    cause = []
    cps = metrics["characters"] * 1000 / metrics["duration_ms"]
    if cps > limits["high_cps"]:
        cause.append("high_cps")
    elif cps > limits["cps"]:
        cause.append("cps")
    if metrics["max_length"] > limits["line_length"]:
        cause.append("line_length")
    if metrics["lines"] > limits["lines"]:
        cause.append("lines")
    if cause:
        name = "Forrás" if side == "source" else "Fordítás"
        yield (side + "_readability", "advisory",
               f"{name} · {cps:.1f} karakter/mp, {metrics['lines']} sor, leghosszabb sor {metrics['max_length']} karakter.",
               dict(exceeded=cause, metrics=metrics, limits=limits))


def _wording(source, target, records, row, hungarian, english):
    if not target:
        return
    if (source.casefold() == target.casefold() and row["translation_state"] != "intentionally_preserved"
            and not source.isupper() and not all(s.istitle() or s in TITLE_WORDS for s in source.split())
            and not CREDIT.search(source)
            and not re.search(r"[♪♫*]|\[.*\]", source) and re.search(r"\b[a-z]{2,}\b", source)
            and not any(r["kind"] in GLOSSARY and _contains(source, [r["key"], *r.get("aliases", [])])
                        and len(source.split()) <= len(r["key"].split()) + 1 for r in records)):
        yield ("identical_dialogue", "advisory", "A párbeszéd megegyezik a forrással. Indokolt az átvétel?",
               {"source": source, "target": target})
    before, after = speaker_labels(source), speaker_labels(target)
    names = {name.casefold(): {form.casefold() for form in (r["value"], *r.get("forms", []))}
             for r in records if r["kind"] in GLOSSARY for name in (r["key"], *r.get("aliases", []))}

    def matches(a, b):
        a, b = a.casefold(), b.casefold()
        if a in names:
            return b in names[a]
        return a == b or (hungarian and english and translated_role(a, b))

    if before and len(before) == len(after) and any(not matches(a, b) for a, b in zip(before, after)):
        yield ("speaker_mismatch", "advisory", "Ellenőrizd a beszélők nevét és sorrendjét.",
               dict(source_labels=before, target_labels=after))
    for rule in records:
        if rule["kind"] == "speaker" and rule.get("speaker", "unknown") != "unknown" and before:
            if rule["speaker"].casefold() not in {a.casefold() for a in before}:
                yield ("speaker_evidence", "advisory", "A megadott beszélő eltér a forráscímkétől.",
                       dict(rule=rule, source_labels=before))
        if rule["kind"] == "address" and hungarian:
            familiar = re.search(r"\b(?:te|neked|veled|téged|tőled|nálad)\b", target, re.I)
            formal = re.search(r"\b(?:ön|önnel|önt|önnek|magának|magát)\b", target, re.I)
            value = rule["value"].casefold()
            if (formal and value.startswith("tegez")) or (familiar and value.startswith(("magáz", "önöz"))):
                yield ("address_review", "advisory", "A megszólítás eltérhet a megadott szabálytól.",
                       dict(rule=rule, observed=(formal if value.startswith("tegez") else familiar).group()))


def _unit_notes(unit, records, hungarian):
    result = defaultdict(list)
    members = unit["source_entries"]
    first = members[0]["entry_id"]
    for entry, profile in zip(members, unit["formatting"]):
        if profile["errors"]:
            result[entry["entry_id"]].append(("source_formatting_requires_review", "blocking",
                                              "Hibás formázás a forrásban.", {"errors": profile["errors"]}))
    if all(e["target_text"] for e in members):
        mapped = [dict(entry_id=e["entry_id"], text=e["target_text"]) for e in members]
        for err in mapping_errors(unit, mapped):
            result[err.details.get("entry_id", first)].append(
                (err.code, "blocking", MAPPING_REASONS.get(err.code, str(err)), err.details))
        for note in partial_styles(unit):
            result[note["entry_id"]].append((note["code"], "advisory",
                "Ellenőrizd, hogy a kiemelés ugyanazt a mondatrészt jelöli-e.", {"unit_id": unit["unit_id"]}))
        target = " ".join(_plain(e["target_text"]) for e in members)
        for note in glossary_checks(records, unit, target, "hu" if hungarian else ""):
            rule = next(r for r in records if r["id"] == note["record_id"])
            affected = next((e["entry_id"] for e in members
                             if _contains(e["source_text"], [rule["key"], *rule.get("aliases", [])])), first)
            result[affected].append(("glossary_review", "advisory",
                                     f"Ellenőrizd az alakot · {rule['key']} → {rule['value']}",
                                     dict(rule=rule, unit_target=target)))
    return result


def _records_for_review(db, pid):
    decisions, notes = {}, defaultdict(list)
    for row in db.execute("SELECT * FROM review_actions WHERE project_id=? ORDER BY rowid", (pid,)):
        meta = {key: row[key] for key in ("request_id", "revision", "actor", "reason", "created_at")}
        if row["action"] == "note":
            note = json.loads(row["evidence_json"])
            notes[row["entry_id"]].append((note["code"], note["severity"], row["reason"], {**note, **meta}))
        else:
            decisions[row["finding_id"]] = {**meta, "decision": row["action"]}
    return decisions, notes


def _boundaries(db, pid):
    # A submitted batch may cover non-contiguous units. Compare true neighbors.
    starts = {row[0] for row in db.execute(
        """SELECT DISTINCT json_extract(payload_json,'$.units[0].entry_ids[0]')
           FROM batches WHERE project_id=? AND state='submitted'
           AND json_extract(payload_json,'$.mode')='translation'""", (pid,))}
    for raw, options in db.execute("""SELECT b.payload_json, w.options_json
            FROM workflow_steps s JOIN workflows w ON w.run_id=s.run_id
            JOIN batches b ON b.batch_id=json_extract(s.stats_json,'$.batch_id')
            WHERE s.project_id=? AND s.operation='submit'""", (pid,)):
        units = json.loads(raw)["units"]
        parts = min(len(units), json.loads(options)["parts"])
        starts.update(units[len(units)*n//parts]["entry_ids"][0] for n in range(1, parts))
    return starts


def _similarity_key(text):
    return " ".join(text.casefold().split())


def _comparisons(db, scope, cache=None):
    """Compare repeated dialogue within the live library and language pair."""
    references = {}
    if "project_id" in scope:
        node = db.execute("SELECT node_id FROM placements WHERE project_id=?", (scope["project_id"],)).fetchone()
        if node and node[0]:
            scope = {"node_id": list(_path(_node_map(db), node[0]))[-1]["id"]}
    cache_key = ("comparisons", scope.get("node_id"), scope.get("project_id"))
    if cache is not None and cache_key in cache:
        return cache[cache_key]
    for project in projects(db, scope):
        for row in db.execute("""SELECT entry_id, ordinal, start_ms, end_ms, source_text, t.text target_text
                               FROM entries e JOIN translations t USING(entry_id)
                               WHERE e.project_id=? ORDER BY ordinal""", (project["project_id"],)):
            text = _similarity_key(_plain(row["source_text"]))
            if len(text) >= 8 and len(text.split()) >= 2:
                key = (_pair(project), text)
                references.setdefault(key, dict(cite(row), project_id=project["project_id"], name=project["name"]))
    if cache is not None:
        cache[cache_key] = references
    return references


def _findings(db, project, limits, references):
    pid = project["project_id"]
    entries = _entries(db, pid)
    rendered = _render(entries)
    context = load_records(db, pid)
    decisions, notes = _records_for_review(db, pid)
    boundaries = _boundaries(db, pid)
    pair = _pair(project)
    english = re.split("[-_]", pair[0], maxsplit=1)[0] in ("en", "eng", "english", "angol")
    hungarian = is_hungarian(pair[1])
    for unit in translation_units(pid, [_public_entry(e) for e in entries]):
        records = relevant(context, unit)
        indexed = _unit_notes(unit, records, hungarian)
        for row, profile in zip(unit["source_entries"], unit["formatting"]):
            eid, index = row["entry_id"], row["ordinal"] - 1
            entry = entries[index]
            cue = _cue(project, entries, index, rendered[index] if row["target_text"] else None)
            checks = indexed[eid] + notes[eid]
            source = profile["plain"].strip()
            target = _plain(row["target_text"] or "").strip()
            if not _final(entry, project["context_revision"]):
                if not target:
                    checks.append(("untranslated", "blocking", "Hiányzik a fordítás.", {}))
                else:
                    checks.append(("translation_needs_review", "blocking", "A fordítás ellenőrzésre vár.",
                                   dict(stale_reasons=cue["stale_reasons"], state=row["translation_state"])))
            for side in ("source", "target"):
                checks.extend(_speed_notes(side, cue[side + "_metrics"], limits))
            checks.extend(_wording(source, target, records, row, hungarian, english))
            reference = references.get((pair, _similarity_key(source)))
            if reference and reference["entry_id"] != eid and (
                    not target or _similarity_key(reference["target_text"]) != _similarity_key(row["target_text"])):
                comparison = "Azonos párbeszéd más fordítással." if target else "Ehhez a párbeszédhez már van fordítás."
                checks.append(("repeated_dialogue", "advisory", comparison,
                               {"comparison": reference}))
            if RECAP.search(source) or eid in boundaries and index > 0:
                checks.append(("recap" if RECAP.search(source) else "section_boundary", "video",
                               "Vesd össze a részletet a szomszédos párbeszéddel.",
                               {"previous": cue["previous"], "next": cue["next"]}))
            for rule in records:
                if rule.get("start", 1) != index + 1 and eid not in rule.get("evidence_ids", []):
                    continue
                if rule["kind"] in ("scene", "relationship", "question") or "frame" in rule or rule.get("needs_review"):
                    evidence = [cite(entries[index])] + [cite(e) for e in entries
                                if e["entry_id"] in rule.get("evidence_ids", []) and e["entry_id"] != eid]
                    checks.append(("context_evidence", "advisory" if rule.get("needs_review") else "video",
                                   "Vesd össze az állítást a forráshelyekkel.",
                                   {"rule": rule, "citations": evidence}))
            for code, severity, reason, evidence in checks:
                # The project revision changes for unrelated edits. Bind an
                # acknowledgement to this cue, its context and the exact evidence.
                if code == "glossary_review":
                    identity = glossary_identity(unit, evidence["rule"]["id"])
                else:
                    identity = digest([pid, eid, unit["unit_id"], row["required_version"], source, row["target_text"],
                                       code, severity, evidence])
                decision = decisions.get(identity) if severity != "blocking" else None
                yield dict(cue, finding_id=identity, code=code, severity=severity, reason=reason,
                           unit_id=unit["unit_id"], record_id=evidence.get("rule", {}).get("id"),
                           evidence=evidence, decision=decision)


def report(db, req, cache=None, *, export=False):
    _require(req, (), ("project_id", "node_id", "limit", "cursor", "thresholds", "severity", "code",
                       "entry_id", "summary_only", "include_resolved"))
    limit = req.get("limit", 50)
    offset = _page(limit, req.get("cursor"))
    limits = thresholds(req)
    for flag in ("include_resolved", "summary_only"):
        _check(type(req.get(flag, False)) is bool, "Expected a boolean option")
    if "severity" in req:
        _check(req["severity"] in SEVERITIES, "Unknown severity")
    for field in ("entry_id", "code"):
        if field in req:
            _label(req[field])
    scope = projects(db, req)
    references = _comparisons(db, req, cache)
    summary = dict.fromkeys((*SEVERITIES, "resolved"), 0)
    by_code, items = Counter(), []
    total = 0
    for project in scope:
        for item in _findings(db, project, limits, references):
            state = "resolved" if item["decision"] else item["severity"]
            summary[state] += 1
            if state != "resolved":
                by_code[item["code"]] += 1
            if state == "resolved" and not req.get("include_resolved"):
                continue
            if any(k in req and req[k] != item[k] for k in ("severity", "code", "entry_id")):
                continue
            if export or (not req.get("summary_only") and offset <= total < offset + limit):
                items.append(item)
            total += 1
    return dict(items=items, total=total, next_cursor=str(offset + limit) if items and offset + limit < total else None,
                thresholds=limits, summary=summary, by_code=dict(by_code))


def find_open(db, req):
    scope = {"project_id": req["project_id"]}
    project = projects(db, scope)[0]
    limits = thresholds(req)
    _check(isinstance(req["finding_id"], str) and len(req["finding_id"]) == 64, "Invalid finding ID")
    # When a reader filtered to a season, the first comparable dialogue
    # may differ from that in the full series. Accept only an exact live
    # evidence match in one of the project's current scopes.
    ancestors = list(_path(_node_map(db), project["node_id"]))
    scopes = [{"node_id": n["id"]} for n in reversed(ancestors)] or [scope]
    for selected in scopes:
        for item in _findings(db, project, limits, _comparisons(db, selected)):
            if item["finding_id"] == req["finding_id"] and not item["decision"]:
                return item
    raise ProjectError("finding_stale", "Refresh the report and select an open finding")
