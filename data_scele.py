"""Baca layanan Moodle mobile dengan identitas dari login SCELE."""
import html
import math
import re
from datetime import datetime, timezone, timedelta

import requests
from akun_scele import SceleTidakTersedia, kirim
from kalkulator import kind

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


def percentage(row):
    if row.get("gradeishidden") not in (None, False, 0, "0", ""):
        return None
    raw = number(row.get("graderaw"))
    if raw is None:
        raw = number(row.get("gradeformatted"))
    low, high = number(row.get("grademin")), number(row.get("grademax"))
    if raw is not None and low is not None and high is not None and high > low:
        return min(100, max(0, (raw-low)*100/(high-low)))
    percent = number(row.get("percentageformatted"))
    return min(100, max(0, percent)) if percent is not None else None


def gradebook(data, userid):
    visible = (False, 0, "", "0", None)
    grades = [g for user in data["usergrades"] if str(user.get("userid", userid)) == str(userid)
              for g in user.get("gradeitems", []) if all(g.get(k) in visible for k in ("gradeishidden", "itemhidden", "gradeisexcluded"))]
    cats = {str(g["iteminstance"]): g for g in grades if g.get("itemtype") == "category" and g.get("iteminstance")}
    out = []
    for g in grades:
        ty = g.get("itemtype", "")
        if ty in ("category", "course"):
            continue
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
        out.append(dict(ref=ref, name=name, score=percentage(g), shown=plain(g.get("gradeformatted")),
                        category=category, effective_weight=weight))
    return out


GRADE_FIELDS = ("ref", "name", "score", "shown", "category", "effective_weight")


def component_rows(rows):
    """Trim cached rows from the older, broader sync to the current grade fields."""
    result = []
    for row in rows:
        if row.get("total") or row.get("excluded"):
            continue
        grade = {k: row.get(k) for k in GRADE_FIELDS}
        grade["category"] = grade["category"] or kind(grade["name"]) or grade["name"]
        result.append(grade)
    return result


def grade_snapshot(previous):
    if not previous or previous.get("scope") == "grades":
        return previous
    courses = {}
    for cid, course in previous.get("courses", {}).items():
        courses[cid] = dict(id=cid, name=course["name"], short=course.get("short", ""),
                            grades=component_rows(course.get("grades", [])))
    old_warnings = set(previous.get("warnings", []))
    warnings = [c["name"] for c in courses.values() if f'{c["name"]} · nilai' in old_warnings]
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
