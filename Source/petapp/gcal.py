"""Google-Kalender-Sync (zwei Richtungen) für die lokale Tabelle `termine`.

Prinzip: Google ist die führende Quelle. Lokal (SQLite) ist ein Offline-Spiegel:
  * Neue/geänderte/gelöschte Termine aus der App werden nach Google geschrieben.
  * Was in Google neu/geändert/gelöscht wurde (Handy, Laptop, Web), kommt lokal an.
  * Es wird NIE mehr alles gelöscht, nur weil eine andere Datenquelle (Supabase) den Termin nicht kennt.
Jeder Termin ist über `google_event_id` fest mit seinem Google-Ereignis verknüpft.
"""
import json
import socket
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import recur
from .paths import CONFIG_DIR, PROJECT_DIR

SCOPE_RO = "https://www.googleapis.com/auth/calendar.readonly"
SCOPE_RW = "https://www.googleapis.com/auth/calendar.events"
RW_OK = {SCOPE_RW, "https://www.googleapis.com/auth/calendar"}
PAST_DAYS, FUTURE_DAYS = 30, 365
TOKEN_FILE = CONFIG_DIR / "google_token.json"


class GoogleError(Exception):
    """Fehler mit lesbarer Meldung für den Benutzer."""


# ---------------------------------------------------------------- Dateien suchen
def _candidates(name, configured=""):
    c = []
    if configured:
        p = Path(configured).expanduser()
        c.append(p / name if p.is_dir() else p)
    c += [CONFIG_DIR / name, PROJECT_DIR / name, PROJECT_DIR.parent / name,
          Path.home() / "Projects/DesktopPet/Pet/Source" / name,
          Path.home() / "Projects/DesktopPet/Pet" / name]
    return c


def find_credentials(configured=""):
    for p in _candidates("credentials.json", configured):
        if p.is_file():
            return p
    return None


def _find_token():
    for p in [TOKEN_FILE] + _candidates("token.json"):
        if p.is_file():
            return p
    return None


def configured(settings):
    """Ist Google eingeschaltet und eingerichtet (credentials.json oder Token vorhanden)?"""
    g = settings.google
    return bool(g.enabled and (find_credentials(g.credentials_path) or _find_token()))


# ---------------------------------------------------------------- Anmeldung
def _token_scopes(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        sc = data.get("scopes") or data.get("scope") or []
        return set(sc.split() if isinstance(sc, str) else sc)
    except (OSError, ValueError):
        return set()


def get_service(settings, interactive=True):
    """Liefert den Google-Calendar-Dienst. Beim ersten Mal öffnet sich der Browser zur Anmeldung."""
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as e:
        raise GoogleError("Google-Pakete fehlen: pip install google-api-python-client "
                          f"google-auth-oauthlib ({e})")
    g = settings.google
    want_rw = bool(g.write_back)
    scopes = [SCOPE_RW] if want_rw else [SCOPE_RO]
    creds = None
    tok = _find_token()
    if tok is not None:
        have = _token_scopes(tok)
        if not want_rw or have & RW_OK:         # altes Nur-Lesen-Token reicht nicht zum Schreiben
            try:
                creds = Credentials.from_authorized_user_file(str(tok), scopes if not have else list(have))
            except Exception:
                creds = None
    if creds is not None and not creds.valid:
        if creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception:
                creds = None
        else:
            creds = None
    if creds is None:
        cred_file = find_credentials(g.credentials_path)
        if cred_file is None:
            raise GoogleError("credentials.json nicht gefunden (Einstellungen → Google-Kalender).")
        if not interactive:
            raise GoogleError("Google-Anmeldung nötig – bitte einmal 'Jetzt synchronisieren' im Menü benutzen.")
        flow = InstalledAppFlow.from_client_secrets_file(str(cred_file), scopes)
        try:
            creds = flow.run_local_server(port=0, timeout_seconds=240)
        except TypeError:
            creds = flow.run_local_server(port=0)
        TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        try:
            TOKEN_FILE.chmod(0o600)
        except OSError:
            pass
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


# ---------------------------------------------------------------- Umrechnung Ereignis <-> Zeile
def _norm_time(v):
    return (v or "")[:8] if v else None


def row_from_event(ev, tz=None):
    """Google-Ereignis -> Termin-Zeile (dict). Gibt None zurück, wenn unbrauchbar."""
    tz = tz or datetime.now().astimezone().tzinfo
    start, end = ev.get("start", {}), ev.get("end", {})
    if "dateTime" in start:
        s = datetime.fromisoformat(start["dateTime"].replace("Z", "+00:00")).astimezone(tz)
        datum, von = s.date().isoformat(), s.strftime("%H:%M:%S")
        bis = None
        if "dateTime" in end:
            e = datetime.fromisoformat(end["dateTime"].replace("Z", "+00:00")).astimezone(tz)
            bis = e.strftime("%H:%M:%S")
    elif "date" in start:
        datum, von, bis = start["date"], None, None
    else:
        return None
    rule = next((r for r in ev.get("recurrence", []) if r.upper().startswith("RRULE")), "")
    return {
        "google_event_id": ev["id"],
        "name": ev.get("summary") or "Ohne Titel",
        "datum": datum, "uhrzeitstart": von, "uhrzeitende": bis,
        "ort": ev.get("location") or None,
        "repeate": recur.repeat_of(rule), "recurrence": rule,
    }


def event_body(row, tz_name):
    """Termin-Zeile -> Google-Ereignis (für insert/patch)."""
    body = {"summary": row["name"], "location": row.get("ort") or ""}
    d = datetime.strptime(row["datum"], "%Y-%m-%d").date()
    von, bis = _norm_time(row.get("uhrzeitstart")), _norm_time(row.get("uhrzeitende"))
    if von:
        s = datetime.fromisoformat(f"{d.isoformat()}T{von}")
        e = datetime.fromisoformat(f"{d.isoformat()}T{bis}") if bis else s + timedelta(hours=1)
        if e <= s:
            e = s + timedelta(hours=1)
        # date=None: beim Patchen eines ganztägigen Termins das alte "date" entfernen (sonst "Invalid start time")
        body["start"] = {"dateTime": s.isoformat(), "timeZone": tz_name, "date": None}
        body["end"] = {"dateTime": e.isoformat(), "timeZone": tz_name, "date": None}
    else:
        body["start"] = {"date": d.isoformat(), "dateTime": None, "timeZone": None}
        body["end"] = {"date": (d + timedelta(days=1)).isoformat(), "dateTime": None, "timeZone": None}
    rule = row.get("recurrence") or recur.rule_of(row.get("repeate"))
    body["recurrence"] = [rule] if rule else None     # None beim Patchen = Wiederholung entfernen
    return body


def _status(e):
    r = getattr(e, "resp", None)
    return getattr(r, "status", None)


# ---------------------------------------------------------------- Der Sync
class GCalSync:
    """Gleicht die SQLite-Verbindung `lite` (Tabelle termine) mit Google ab."""

    def __init__(self, service, calendar_id="primary", write_back=True, today=None, tz=None):
        self.svc = service
        self.cal = calendar_id or "primary"
        self.write = write_back
        self.today = today or date.today()
        self.tz = tz or datetime.now().astimezone().tzinfo
        self.tz_name = "UTC"
        self.errors = []
        self.stats = {"neu": 0, "geändert": 0, "gelöscht": 0, "hochgeladen": 0}

    # --- Google lesen ---
    def fetch(self):
        t0 = datetime.combine(self.today - timedelta(days=PAST_DAYS), datetime.min.time(), timezone.utc)
        t1 = datetime.combine(self.today + timedelta(days=FUTURE_DAYS), datetime.min.time(), timezone.utc)
        events, token = [], None
        while True:
            resp = self.svc.events().list(
                calendarId=self.cal, timeMin=t0.isoformat(), timeMax=t1.isoformat(),
                singleEvents=False, showDeleted=True, maxResults=250, pageToken=token).execute()
            events += resp.get("items", [])
            if resp.get("timeZone"):
                self.tz_name = resp["timeZone"]
            token = resp.get("nextPageToken")
            if not token:
                break
        return events

    def window(self):
        return (self.today - timedelta(days=PAST_DAYS - 2)).isoformat(), \
               (self.today + timedelta(days=FUTURE_DAYS - 2)).isoformat()

    # --- Hauptablauf ---
    def run(self, lite):
        lite.row_factory = None
        events = self.fetch()
        live, cancelled, exceptions = {}, set(), {}      # id -> Ereignis | gelöschte ids | master -> Datumsliste
        for ev in events:
            master = ev.get("recurringEventId")
            orig = (ev.get("originalStartTime") or {})
            odate = (orig.get("dateTime") or orig.get("date") or "")[:10]
            if ev.get("status") == "cancelled":
                if master and odate:
                    exceptions.setdefault(master, set()).add(odate)
                else:
                    cancelled.add(ev["id"])
                continue
            if master and odate:
                exceptions.setdefault(master, set()).add(odate)    # verschobene Einzeltermine: Original ausblenden
            live[ev["id"]] = ev

        cols = ["id", "name", "datum", "uhrzeitstart", "uhrzeitende", "ort", "repeate",
                "recurrence", "exdates", "google_event_id", "synchronized", "deletflag"]

        def local_rows():
            return [dict(zip(cols, r)) for r in lite.execute(f"SELECT {','.join(cols)} FROM termine")]

        rows = local_rows()
        # 1) Löschungen aus der App nach Google
        for r in [r for r in rows if r["deletflag"]]:
            if r["google_event_id"] and self.write:
                self._delete(r["google_event_id"])
                live.pop(r["google_event_id"], None)
            if r["google_event_id"] and not self.write:
                continue                                # Nur-Lesen: Löschung bleibt vorgemerkt
            lite.execute("DELETE FROM termine WHERE id=?", (r["id"],))
            self.stats["gelöscht"] += 1
        rows = [r for r in local_rows() if not r["deletflag"]]
        # (Zeilen, die nur nicht gelöscht werden konnten, bleiben im Hintergrund vorgemerkt)

        # 2) alte Zeilen ohne Verknüpfung (aus früheren Versionen/Supabase) mit Google-Terminen verbinden
        linked = {r["google_event_id"] for r in rows if r["google_event_id"]}
        free = {}
        for eid, ev in live.items():
            if eid in linked:
                continue
            row = row_from_event(ev, self.tz)
            if row:
                free.setdefault((row["name"], row["datum"], row["uhrzeitstart"] or ""), eid)
        for r in rows:
            if not r["google_event_id"]:
                eid = free.pop((r["name"], r["datum"], r["uhrzeitstart"] or ""), None)
                if eid:
                    r["google_event_id"] = eid
                    lite.execute("UPDATE termine SET google_event_id=?, synchronized=1 WHERE id=?",
                                 (eid, r["id"]))
                    r["synchronized"] = 1
        w0, w1 = self.window()

        def relevant(r):    # Zeilen nahe am Fensterrand nie anfassen (Zeitzonen-Toleranz)
            return r["repeate"] not in (None, "", "no") or w0 <= (r["datum"] or "") <= w1

        # 3) neue/geänderte Zeilen nach Google
        pushed = set()
        if self.write:
            for r in rows:
                if r["synchronized"] and (r["google_event_id"] or not relevant(r)):
                    continue
                cur_ev = live.get(r["google_event_id"]) if r["google_event_id"] else None
                same = row_from_event(cur_ev, self.tz) if cur_ev else None
                if same and (same["name"], same["datum"], same["uhrzeitstart"] or "", same["uhrzeitende"] or "",
                             same["ort"] or "", same["repeate"]) == (
                        r["name"], r["datum"], r["uhrzeitstart"] or "", r["uhrzeitende"] or "",
                        r["ort"] or "", r["repeate"] or "no") and r["synchronized"] == 0:
                    lite.execute("UPDATE termine SET synchronized=1 WHERE id=?", (r["id"],))
                    continue                                # Google hat schon genau das -> nichts hochladen
                try:
                    ev = self._push(r)
                except GoogleError as e:
                    self.errors.append(str(e))
                    continue                                # ein kaputter Termin stoppt nicht den ganzen Sync
                live[ev["id"]] = ev
                pushed.add(ev["id"])
                rule = next((x for x in ev.get("recurrence", []) if x.upper().startswith("RRULE")), "")
                back = row_from_event(ev, self.tz) or {}
                lite.execute("UPDATE termine SET google_event_id=?, recurrence=?, uhrzeitstart=?, uhrzeitende=?,"
                             " synchronized=1 WHERE id=?",
                             (ev["id"], rule, back.get("uhrzeitstart", r["uhrzeitstart"]),
                              back.get("uhrzeitende", r["uhrzeitende"]), r["id"]))
                self.stats["hochgeladen"] += 1
        rows = local_rows()
        by_id = {r["google_event_id"]: r for r in rows if r["google_event_id"]}
        held = {r["google_event_id"] for r in rows if r["deletflag"] and r["google_event_id"]}

        # 4) Google -> lokal
        for eid, ev in live.items():
            new = row_from_event(ev, self.tz)
            if new is None or eid in held:
                continue
            ex = ",".join(sorted(exceptions.get(eid, ())))
            cur = by_id.get(eid)
            if cur is None:
                lite.execute(
                    "INSERT INTO termine (name, datum, uhrzeitstart, uhrzeitende, ort, repeate, recurrence,"
                    " exdates, google_event_id, synchronized, deletflag) VALUES (?,?,?,?,?,?,?,?,?,1,0)",
                    (new["name"], new["datum"], new["uhrzeitstart"], new["uhrzeitende"], new["ort"],
                     new["repeate"], new["recurrence"], ex, eid))
                self.stats["neu"] += 1
                continue
            if eid in pushed or (not cur["synchronized"] and not self.write):
                continue                                # gerade von uns geschrieben / lokal geändert (Nur-Lesen)
            old = (cur["name"], cur["datum"], cur["uhrzeitstart"] or "", cur["uhrzeitende"] or "",
                   cur["ort"] or "", cur["recurrence"] or "", cur["exdates"] or "")
            now = (new["name"], new["datum"], new["uhrzeitstart"] or "", new["uhrzeitende"] or "",
                   new["ort"] or "", new["recurrence"], ex)
            if old != now:
                lite.execute(
                    "UPDATE termine SET name=?, datum=?, uhrzeitstart=?, uhrzeitende=?, ort=?, repeate=?,"
                    " recurrence=?, exdates=?, synchronized=1 WHERE id=?",
                    (new["name"], new["datum"], new["uhrzeitstart"], new["uhrzeitende"], new["ort"],
                     new["repeate"], new["recurrence"], ex, cur["id"]))
                self.stats["geändert"] += 1

        # 5) in Google gelöscht -> lokal löschen (nur Zeilen, die sicher aus Google stammen und im Zeitfenster liegen)
        for r in rows:
            eid = r["google_event_id"]
            if not eid or not r["synchronized"] or eid in live or eid in pushed:
                continue
            if eid in cancelled or relevant(r):
                lite.execute("DELETE FROM termine WHERE id=?", (r["id"],))
                self.stats["gelöscht"] += 1
        self.stats["fehler"] = len(self.errors)
        return self.stats

    # --- einzelne API-Aufrufe ---
    def _push(self, r):
        body = event_body(r, self.tz_name)
        try:
            if r["google_event_id"]:
                try:
                    return self.svc.events().patch(calendarId=self.cal, eventId=r["google_event_id"],
                                                   body=body).execute()
                except Exception as e:
                    if _status(e) not in (404, 410):
                        raise
            body = {k: v for k, v in body.items() if v is not None}    # insert: keine None-Felder
            for k in ("start", "end"):
                body[k] = {a: b for a, b in body[k].items() if b is not None}
            return self.svc.events().insert(calendarId=self.cal, body=body).execute()
        except Exception as e:
            raise GoogleError(f"Termin '{r['name']}' konnte nicht nach Google geschrieben werden: {e}")

    def _delete(self, event_id):
        try:
            self.svc.events().delete(calendarId=self.cal, eventId=event_id).execute()
        except Exception as e:
            if _status(e) not in (404, 410):
                raise GoogleError(f"Löschen in Google fehlgeschlagen: {e}")


def internet(timeout=2.0):
    try:
        socket.create_connection(("www.googleapis.com", 443), timeout=timeout).close()
        return True
    except OSError:
        return False
