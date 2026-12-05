import os
import sqlite3
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

warnings.filterwarnings("ignore", category=FutureWarning)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = str(BASE_DIR.parent / "Desktop_pet.db")
CREDENTIALS_PATH = BASE_DIR / "credentials.json"
TOKEN_PATH = BASE_DIR / "token.json"
CALENDAR_ID = "primary"
SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]


def get_service():
    creds = None
    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_PATH), SCOPES)
            creds = flow.run_local_server(port=0)
        TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
    return build("calendar", "v3", credentials=creds)


def ensure_table(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS termine(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            datum DATE NOT NULL,
            uhrzeitstart TIME,
            uhrzeitende TIME,
            ort TEXT,
            repeate TEXT NOT NULL,
            synchronized INTEGER NOT NULL,
            deletflag INTEGER NOT NULL,
            google_event_id TEXT
        )
    """)
    cursor.execute("PRAGMA table_info(termine)")
    cols = {row[1] for row in cursor.fetchall()}
    if "google_event_id" not in cols:
        cursor.execute("ALTER TABLE termine ADD COLUMN google_event_id TEXT")


def parse_event(ev):
    tz = datetime.now().astimezone().tzinfo
    name = ev.get("summary", "Ohne Titel")
    ort = ev.get("location", "")
    recurrence = ev.get("recurrence") or []
    repeate = recurrence[0] if recurrence else "no"

    start = ev.get("start", {})
    end = ev.get("end", {})

    if "dateTime" in start:
        s_dt = datetime.fromisoformat(start["dateTime"]).astimezone(tz)
        datum = s_dt.date().isoformat()
        start_time = s_dt.strftime("%H:%M:%S")
        if "dateTime" in end:
            e_dt = datetime.fromisoformat(end["dateTime"]).astimezone(tz)
            end_time = e_dt.strftime("%H:%M:%S")
        else:
            end_time = None
    else:
        datum = start.get("date", datetime.now(tz).date().isoformat())
        start_time = None
        end_time = None

    return {
        "google_event_id": ev["id"],
        "name": name,
        "datum": datum,
        "uhrzeitstart": start_time,
        "uhrzeitende": end_time,
        "ort": ort,
        "repeate": repeate,
    }


def main():
    service = get_service()
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    ensure_table(cursor)

    now_utc = datetime.now(timezone.utc)
    time_min = (now_utc - timedelta(days=30)).isoformat()
    time_max = (now_utc + timedelta(days=365)).isoformat()

    events = []
    page_token = None
    while True:
        resp = (
            service.events()
            .list(
                calendarId=CALENDAR_ID,
                timeMin=time_min,
                timeMax=time_max,
                singleEvents=False,
                maxResults=250,
                pageToken=page_token,
            )
            .execute()
        )
        events.extend(resp.get("items", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break

    inserted = 0
    updated = 0

    for ev in events:
        if ev.get("status") == "cancelled":
            cursor.execute(
                "DELETE FROM termine WHERE google_event_id = ?", (ev["id"],)
            )
            continue

        item = parse_event(ev)
        vals = (
            item["name"],
            item["datum"],
            item["uhrzeitstart"],
            item["uhrzeitende"],
            item["ort"],
            item["repeate"],
        )

        cursor.execute(
            """
            SELECT id, name, datum, uhrzeitstart, uhrzeitende, ort, repeate
            FROM termine
            WHERE google_event_id = ?
            """,
            (item["google_event_id"],),
        )
        existing = cursor.fetchone()

        if existing:
            if existing[1:] != vals:
                cursor.execute(
                    """
                    UPDATE termine
                    SET name = ?, datum = ?, uhrzeitstart = ?, uhrzeitende = ?, ort = ?, repeate = ?, synchronized = 1
                    WHERE id = ?
                    """,
                    (*vals, existing[0]),
                )
                updated += 1
        else:
            cursor.execute(
                """
                INSERT INTO termine (name, datum, uhrzeitstart, uhrzeitende, ort, repeate, synchronized, deletflag, google_event_id)
                VALUES (?, ?, ?, ?, ?, ?, 1, 0, ?)
                """,
                (*vals, item["google_event_id"]),
            )
            inserted += 1

    conn.commit()
    conn.close()
    print(f"Import fertig: {inserted} neu, {updated} aktualisiert.")


if __name__ == "__main__":
    main()