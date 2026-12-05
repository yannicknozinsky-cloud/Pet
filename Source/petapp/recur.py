"""Wiederholungsregeln (Google-RRULE) auswerten – ohne Zusatzpakete."""
from datetime import date, datetime, timedelta

_WD = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
_FREQ = {"DAILY": "daily", "WEEKLY": "weekly", "MONTHLY": "monthly", "YEARLY": "yearly"}
_REV = {v: k for k, v in _FREQ.items()}


def parse_rule(rule):
    """'RRULE:FREQ=WEEKLY;BYDAY=MO,WE' -> dict. Leere/ungültige Regel -> {}."""
    if not rule:
        return {}
    rule = rule.strip()
    if rule.upper().startswith("RRULE:"):
        rule = rule[6:]
    out = {}
    for part in rule.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip().upper()] = v.strip().upper()
    return out


def repeat_of(rule):
    """RRULE -> 'no' | daily | weekly | monthly | yearly (für Anzeige/einfache Auswahl)."""
    return _FREQ.get(parse_rule(rule).get("FREQ", ""), "no")


def rule_of(repeate):
    """'weekly' -> 'RRULE:FREQ=WEEKLY'; 'no' -> ''."""
    f = _REV.get((repeate or "").lower())
    return f"RRULE:FREQ={f}" if f else ""


def describe(rule, repeate="no"):
    """Kurztext für die Übersicht, z. B. 'alle 2 Wochen · Mo, Mi'."""
    r = parse_rule(rule)
    if not r:
        return {"daily": "täglich", "weekly": "wöchentlich", "monthly": "monatlich",
                "yearly": "jährlich"}.get((repeate or "").lower(), "")
    n = int(r.get("INTERVAL", "1") or 1)
    unit = {"DAILY": ("täglich", "alle {} Tage"), "WEEKLY": ("wöchentlich", "alle {} Wochen"),
            "MONTHLY": ("monatlich", "alle {} Monate"), "YEARLY": ("jährlich", "alle {} Jahre")}.get(r.get("FREQ"))
    if not unit:
        return "wiederholt"
    txt = unit[0] if n == 1 else unit[1].format(n)
    if r.get("BYDAY"):
        names = {"MO": "Mo", "TU": "Di", "WE": "Mi", "TH": "Do", "FR": "Fr", "SA": "Sa", "SU": "So"}
        days = [names.get(d.lstrip("+-0123456789"), d) for d in r["BYDAY"].split(",")]
        txt += " · " + ", ".join(days)
    return txt


def _to_date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return datetime.strptime(str(v)[:10], "%Y-%m-%d").date()


def _until(r):
    u = r.get("UNTIL")
    if not u:
        return None
    try:
        return datetime.strptime(u[:8], "%Y%m%d").date()
    except ValueError:
        return None


def _matches(r, start, day):
    """Fällt `day` auf einen Termin der Regel (ohne COUNT/UNTIL-Prüfung)?"""
    freq = r.get("FREQ")
    n = max(1, int(r.get("INTERVAL", "1") or 1))
    byday = [d for d in r.get("BYDAY", "").split(",") if d]
    if freq == "DAILY":
        return (day - start).days % n == 0
    if freq == "WEEKLY":
        wk = ((day - timedelta(days=day.weekday())) - (start - timedelta(days=start.weekday()))).days // 7
        if wk % n:
            return False
        days = [d.lstrip("+-0123456789") for d in byday] or [_WD[start.weekday()]]
        return _WD[day.weekday()] in days
    if freq == "MONTHLY":
        if ((day.year - start.year) * 12 + day.month - start.month) % n:
            return False
        if byday:
            for d in byday:
                num = d[:-2]
                if _WD[day.weekday()] != d[-2:]:
                    continue
                if not num:
                    return True
                nth = (day.day - 1) // 7 + 1
                last = (day + timedelta(days=7)).month != day.month
                if (num.lstrip("+") == str(nth)) or (num == "-1" and last):
                    return True
            return False
        bmd = r.get("BYMONTHDAY")
        return day.day == (int(bmd) if bmd and bmd.lstrip("-").isdigit() else start.day)
    if freq == "YEARLY":
        if (day.year - start.year) % n:
            return False
        return (day.month, day.day) == (start.month, start.day)
    return False


def occurs(rule, start, day, exdates=()):
    """Findet an `day` ein Termin der Serie statt, die an `start` beginnt?"""
    r = parse_rule(rule)
    start, day = _to_date(start), _to_date(day)
    if not r or day < start:
        return day == start
    if day.isoformat() in exdates:
        return False
    until = _until(r)
    if until and day > until:
        return False
    if not _matches(r, start, day):
        return False
    count = r.get("COUNT")
    if count and count.isdigit():
        seen, d = 0, start
        while d <= day and seen < int(count):
            if _matches(r, start, d):
                seen += 1
                if d == day:
                    return True
            d += timedelta(days=1)
            if (d - start).days > 366 * 30:
                break
        return False
    return True
