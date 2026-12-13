"""Conservative Hungarian equivalents for advisory subtitle checks."""

import re


_ROLES = {
    "woman": ("nő",),
    "man": ("férfi",),
    "girl": ("lány",),
    "boy": ("fiú",),
    "child": ("gyerek", "gyermek"),
    "narrator": ("narrátor",),
    "announcer": ("bemondó",),
    "reporter": ("riporter", "tudósító"),
    "dispatcher": ("diszpécser", "központ"),
    "dispatch": ("diszpécser", "irányítás", "központ"),
    "medic": ("mentős", "mentőtiszt"),
    "officer": ("rendőr", "őr", "tiszt"),
    "deputy": ("seriffhelyettes",),
    "news anchor": ("hírolvasó", "hírbemondó"),
    "driver": ("sofőr", "vezető"),
    "sailor": ("tengerész", "hajós"),
    "pilot": ("pilóta",),
    "c.o.": ("börtönőr", "őr"),
    "emt": ("mentős", "mentőtiszt"),
    "both": ("mindketten",),
    "vendor": ("árus", "eladó"),
    "teenager": ("tini", "kamasz"),
    "amplified voice": ("hangszóró", "hangosbemondó"),
    "all": ("együtt", "mind", "mindannyian"),
    "operator": ("operátor", "kezelő"),
    "firefighter": ("tűzoltó",),
    "paramedic": ("mentős", "mentőtiszt"),
    "doctor": ("orvos", "doktor"),
    "nurse": ("ápoló", "ápolónő"),
    "police officer": ("rendőr",),
    "guard": ("őr",),
    "captain": ("kapitány", "százados"),
}
_STATION_CAPTAIN = re.compile(r"(?:station ([0-9]+) captain|captain (?:of )?(?:station )?([0-9]+))")


def is_hungarian(language):
    return re.split("[-_]", language.strip().casefold(), maxsplit=1)[0] in ("hu", "hun", "hungarian", "magyar")


def translated_role(source, target):
    """Compare complete case-folded labels, keeping any number attached to its role."""
    source = " ".join(source.split())
    target = " ".join(target.split())
    station = _STATION_CAPTAIN.fullmatch(source)
    if station:
        number = station[1] or station[2]
        if re.fullmatch(rf"(?:a|az) {number}-(?:as|es|os|ös) őrs századosa", target):
            return True
    role, _, number = source.rpartition(" ")
    if number.isdecimal():
        return any(target == f"{name} {number}" for name in _ROLES.get(role, ()))
    return target in _ROLES.get(source, ())


_BACK = frozenset("ba ban ból ra ról hoz nál tól nak on ot".split())
_FRONT = frozenset("be ben ből re ről nél től nek".split())
_COMPOUNDS = frozenset(("parancsnok", "százados", "tűzoltó"))


def inflected_name(rule, target):
    """Match one bounded suffix on an intact stem, never a free-form continuation."""
    if rule["kind"] not in ("name", "term"):
        return False
    stem = " ".join(rule["value"].casefold().split())
    # Keep short, easily confusable single names and translated personal names
    # subject to explicit glossary forms and the reader's decision.
    if " " not in stem and len(stem) < 7:
        return False
    if rule["kind"] == "name" and stem != " ".join(rule["key"].casefold().split()):
        return False
    final = stem[-1]
    vowel = next((c for c in reversed(stem) if c in "aáeéiíoóöőuúüű"), "")
    if not vowel or not final.isalpha():
        return False
    back = vowel in "aáoóuú"
    endings = _BACK if back else _FRONT | ({"höz", "ön"} if vowel in "öőüű" else {"hez", "en"})
    text = " ".join(target.casefold().split())
    pattern = r"(?<!\w)(?<!\w[-‐‑])" + re.escape(stem) + r"([-‐‑]?)([^\W\d_]+)(?!\w|[-‐‑]\w)"
    for dash, ending in re.findall(pattern, text):
        if dash and ending in _COMPOUNDS:
            return True
        if ending in endings or ending in ("ért", "ig"):
            return True
        if final in "bcdfgklmnprstvz" and ending == final + ("al" if back else "el"):
            return True
    return False
