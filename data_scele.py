"""Baca layanan Moodle mobile dengan identitas dari login SCELE."""
import html
import math
import sys
import re
from datetime import datetime, timezone, timedelta

import requests
from akun_scele import SceleTidakTersedia, kirim
from fractions import Fraction
from kalkulator import dec, kind, truncate

WIB = timezone(timedelta(hours=7))


class SesiHabis(Exception):
    pass


def plain(value):
    s = re.sub(r"(?is)<(script|style)\b[^>]*>.*?</\1>", "", str(value or ""))
    s = re.sub(r"(?i)<br\s*/?>|</p>", "\n", s)
    return html.unescape(re.sub(r"<[^>]*>", "", s)).strip()


def timestamp(value):
    return datetime.fromtimestamp(int(value), WIB).strftime("%d/%m/%Y %H:%M WIB") if value else ""


def api(http, token, name, **params):
    result = kirim(http, "/webservice/rest/server.php", {
        "wsfunction": name, "wstoken": token, "moodlewsrestformat": "json", **params,
    }, allow_list=True)
    if isinstance(result, dict) and (result.get("exception") or result.get("errorcode")):
        if result.get("errorcode") in ("invalidtoken", "invalidtokenexpired"):
            raise SesiHabis
        raise SceleTidakTersedia
    if isinstance(result, dict) and result.get("warnings"):
        raise SceleTidakTersedia
    return result


def number(value):
    s = plain(str(value)).replace(",", ".").strip(" %")
    if re.fullmatch(r"-?\d+(?:\.\d+)?", s):
        n = float(s)
        return n if math.isfinite(n) else None


POINT_NUMBER = r"-?\d+(?:[.,]\d+)?"
GRADE_SYNC_VERSION = "poin-scele-2"


def grade_values(row):
    """Return calculator points and the Moodle percentage as separate values."""
    shown = plain(str(row["gradeformatted"])) if row.get("gradeformatted") is not None else ""
    raw = number(row.get("graderaw"))
    percent = number(row.get("percentageformatted"))
    low, high = number(row.get("grademin")), number(row.get("grademax"))
    bounds = re.fullmatch(rf"({POINT_NUMBER})\s*[-–—]\s*({POINT_NUMBER})", plain(row.get("rangeformatted")))
    if bounds:
        if low is None:
            low = number(bounds[1])
        if high is None:
            high = number(bounds[2])

    if shown.endswith("%"):
        if percent is None:
            percent = number(shown)
    else:
        points = re.fullmatch(rf"({POINT_NUMBER})(?:\s*/\s*({POINT_NUMBER}))?(?:\s*\([^)]*\))?", shown)
        if points:
            if raw is None:
                raw = number(points[1])
            if high is None:
                high = number(points[2])

    low = 0 if low is None else low
    # A small rubric (e.g. 8/10) is converted as before. An extended point
    # scale (e.g. 0–130) already includes the lecturer's extra points.
    if high is not None and high > low:
        span = Fraction(dec(high)) - Fraction(dec(low))
        if raw is not None:
            normalized = (Fraction(dec(raw)) - Fraction(dec(low))) * 100 / span
            score = raw if high >= 100 else normalized
            if percent is None:
                percent = normalized
        elif percent is not None and high >= 100:
            score = Fraction(dec(low)) + Fraction(dec(percent)) * span / 100
        else:
            score = percent
    elif raw is not None and (percent is None or raw >= percent):
        score = raw
    else:
        score = percent

    def nonnegative(value):
        return truncate(max(0, value)) if value is not None and value <= sys.float_info.max else None

    return nonnegative(score), nonnegative(percent)


def gradebook(data, userid):
    visible = (False, 0, "", "0", None)
    grades = [g for user in data["usergrades"] if str(user.get("userid", userid)) == str(userid)
              for g in user.get("gradeitems", []) if all(g.get(k) in visible for k in ("gradeishidden", "itemhidden", "gradeisexcluded"))]
    cats = {str(g["iteminstance"]): g for g in grades if g.get("itemtype") == "category" and g.get("iteminstance")}
    out = []
    category_weights = {}
    for g in grades:
        ty = g.get("itemtype", "")
        if ty in ("category", "course") or g.get("itemmodule") in ("resource", "page", "url", "label", "book", "survey", "feedback", "attendance"):
            continue
        score, percent = grade_values(g)
        parent = cats.get(str(g.get("categoryid")), {})
        name = plain(g.get("itemname")) or "Penilaian"
        ref = str(g.get("id") or f'{ty}-{g.get("itemmodule")}-{g.get("iteminstance")}-{name}')
        if ty == "mod" and g.get("itemmodule") and g.get("iteminstance") and not int(g.get("itemnumber") or 0):
            ref = f'{g["itemmodule"]}/{g["iteminstance"]}'
        # Only trust an explicit weight after walking its published category ancestry.
        weight = number(g.get("weightformatted"))
        cat = parent
        seen = set()
        while cat and weight is not None:
            key = str(cat.get("iteminstance"))
            factor = number(cat.get("weightformatted"))
            if key in seen or factor is None:
                weight = None
                break
            seen.add(key)
            weight *= factor / 100
            cat = cats.get(str(cat.get("categoryid")))
        category = plain(parent.get("itemname")) or kind(name) or name
        # Empty leaves may carry weights from the syllabus but never become scores.
        category_weights.setdefault(category, []).append(weight)
        if score is None:
            continue
        shown = plain(str(g["gradeformatted"])) if g.get("gradeformatted") is not None else ""
        if not shown and number(g.get("graderaw")) is not None:
            shown = str(g["graderaw"])
            if number(g.get("grademax")) is not None:
                shown += " / " + str(g["grademax"])
        out.append(dict(ref=ref, name=name, score=score, percent=percent, shown=shown,
                        category=category, effective_weight=weight))
    for row in out:
        weights = category_weights[row["category"]]
        row["category_weight"] = (float(sum(dec(w) for w in weights))
                                  if None not in weights and len(set(weights)) == 1 else None)
    return out


GRADE_FIELDS = ("ref", "name", "score", "shown", "category", "effective_weight")


def component_rows(rows):
    """Trim cached rows from the older, broader sync to the current grade fields."""
    result = []
    for row in rows:
        if row.get("total") or row.get("excluded") or row.get("score") is None:
            continue
        grade = {k: row.get(k) for k in GRADE_FIELDS}
        if "category_weight" in row:
            grade["category_weight"] = row["category_weight"]
        if "percent" in row:
            grade["percent"] = row["percent"]
            grade["score"] = truncate(grade["score"])
        else:
            # Earlier snapshots stored a normalized score and the gradebook display.
            # Recover the published points when possible, including offline reads.
            grade["score"], grade["percent"] = grade_values({
                "gradeformatted": row.get("shown"), "percentageformatted": row["score"],
            })
        grade["category"] = grade["category"] or kind(grade["name"]) or grade["name"]
        result.append(grade)
    return result


def grade_snapshot(previous):
    if not previous:
        return previous
    courses = {}
    for cid, course in previous.get("courses", {}).items():
        courses[cid] = dict(id=cid, name=course["name"], short=course.get("short", ""),
                            grades=component_rows(course.get("grades", [])))
    old_warnings = set(previous.get("warnings", []))
    warnings = list(previous.get("warnings", [])) if previous.get("scope") == "grades" else [c["name"] for c in courses.values() if f'{c["name"]} · nilai' in old_warnings]
    return dict(scope="grades", courses=courses, when=previous.get("when", ""), warnings=warnings)


def load_sync(token, userid, previous):
    previous_courses = grade_snapshot(previous).get("courses", {})
    courses, warnings = {}, []
    with requests.Session() as http:
        enrolled = api(http, token, "core_enrol_get_users_courses", userid=userid)
        if not isinstance(enrolled, list):
            raise SceleTidakTersedia
        for raw in enrolled:
            if raw.get("hidden") not in (False, 0, "0", "", None):
                continue
            cid = str(int(raw["id"]))
            name = plain(raw.get("fullname") or raw.get("shortname"))
            try:
                report = api(http, token, "gradereport_user_get_grade_items", courseid=cid, userid=userid)
                grades = gradebook(report, userid)
            except (SceleTidakTersedia, requests.RequestException, KeyError, ValueError, TypeError):
                warnings.append(name)
                grades = previous_courses.get(cid, {}).get("grades", [])
            courses[cid] = dict(id=cid, name=name, short=plain(raw.get("shortname")), grades=grades)
    return dict(scope="grades", courses=courses, when=timestamp(datetime.now(WIB).timestamp()), warnings=warnings)
