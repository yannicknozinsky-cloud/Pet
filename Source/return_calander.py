import datetime
import time
import requests
import icalendar
import recurring_ical_events

ICAL_URL = "https://calendar.google.com/calendar/ical/yannick.nozinsky%40gmail.com/private-3a85894dc48e48e64743e3116ba155ab/basic.ics"
AUSGABE_DATEI = "termine_alle_daten.txt"

trennzeichen = "&" if "?" in ICAL_URL else "?"
url = f"{ICAL_URL}{trennzeichen}_t={int(time.time())}"

response = requests.get(url, timeout=15)
response.raise_for_status()

cal = icalendar.Calendar.from_ical(response.content)

tz = datetime.datetime.now().astimezone().tzinfo
start = datetime.datetime.now(tz)
ende = start + datetime.timedelta(days=365)

termine = recurring_ical_events.of(cal).between(start, ende)


def sort_key(ev):
    dt = ev.get("DTSTART").dt
    if isinstance(dt, datetime.date) and not isinstance(dt, datetime.datetime):
        return datetime.datetime.combine(dt, datetime.time.min, tzinfo=tz)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=tz)
    return dt.astimezone(tz)


termine.sort(key=sort_key)

with open(AUSGABE_DATEI, "w", encoding="utf-8") as f:
    for i, ev in enumerate(termine, start=1):
        beschreibung = str(ev.get("DESCRIPTION", "")).replace("\n", " ").strip()
        block = (
            f"--- Termin {i} ---\n"
            f"Titel:        {ev.get('SUMMARY', '')}\n"
            f"Beginn:       {ev.get('DTSTART').dt if ev.get('DTSTART') else ''}\n"
            f"Ende:         {ev.get('DTEND').dt if ev.get('DTEND') else ''}\n"
            f"Ort:          {ev.get('LOCATION', '')}\n"
            f"Beschreibung: {beschreibung}\n"
            f"Status:       {ev.get('STATUS', '')}\n"
            f"UID:          {ev.get('UID', '')}\n\n"
        )
        print(block, end="")
        f.write(block)

print(f"\nGespeichert in '{AUSGABE_DATEI}' ({len(termine)} Termine).")