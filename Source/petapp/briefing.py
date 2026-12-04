"""Begrüßung, heutige Termine und offene Aufgaben als Liste von Blasen."""
from datetime import datetime

from . import phrases
from .db import parse_date, todays_termine


def _hm(v):
    return v[:5] if v else ""


def build(db, settings, now=None, synced=False):
    """Liefert [(html, gesprochener_text)]."""
    now = now or datetime.now()
    today = now.date()
    name = settings.general.user_name
    dot = f'<span style="color:{"#2a9d3f" if synced else "#d62828"}">●</span>'
    greet = phrases.greeting(now, name)
    extra = phrases.special_day(today)
    items = [(f"<b>{greet}</b> {dot}" + (f"<br>{extra}" if extra else ""),
              greet + (" " + extra if extra else ""))]

    termine = todays_termine(db.rows("termine"), today)
    if termine:
        html, spoken = "<b>Deine heutigen Termine:</b>", "Deine heutigen Termine sind."
        for r in termine:
            s, e = _hm(r.get("uhrzeitstart")), _hm(r.get("uhrzeitende"))
            span = f"{s}–{e}" if s and e else (s or "ganztägig")
            html += f"<br>{span} {r['name']}"
            if s and e:
                spoken += f" Von {s} bis {e} Uhr {r['name']}."
            elif s:
                spoken += f" Um {s} Uhr {r['name']}."
            else:
                spoken += f" {r['name']}."
        items.append((html, spoken))
    else:
        items.append(("Du hast heute keine Termine.", "Du hast heute keine Termine. Entspannt."))

    if settings.briefing.show_todos:
        todos = [r for r in db.rows("todo") if r["state"] != "done"]
        if todos:
            html, spoken = "<b>Offene Aufgaben:</b>", "Deine offenen Aufgaben sind."
            for r in todos[:6]:
                try:
                    days = (parse_date(r["date"]) - today).days
                except (TypeError, ValueError):
                    days = 0
                if days < -1:
                    txt, col = f"überfällig seit {-days} Tagen", "#d62828"
                elif days == -1:
                    txt, col = "überfällig seit gestern", "#d62828"
                elif days == 0:
                    txt, col = "fällig heute", "#d98200"
                elif days == 1:
                    txt, col = "fällig morgen", "#222222"
                else:
                    txt, col = f"fällig in {days} Tagen", "#222222"
                html += f'<br><span style="color:{col}">– {r["name"]}: {txt}</span>'
                spoken += f" {r['name']} {txt}."
            if len(todos) > 6:
                html += f"<br>… und {len(todos) - 6} weitere"
            items.append((html, spoken))
        else:
            items.append(("Keine offenen Aufgaben.", "Du hast keine offenen Aufgaben. Gratulation."))
    return items
