"""SQLite (offline) + Supabase/PostgreSQL (online) mit sauberem Zwei-Wege-Sync."""
import socket
import sqlite3
from datetime import datetime

from .paths import find_db

TABLES = {
    "termine": {"cols": ["name", "datum", "uhrzeitstart", "uhrzeitende", "ort", "repeate"],
                "remote": ["name", "datum", "uhrzeitstart", "uhrzeitende", "ort", "repeate"],
                "order": "datum, uhrzeitstart"},
    "websites": {"cols": ["name", "url"], "remote": ["name", "url"], "order": "name"},
    "todo": {"cols": ["name", "date", "text", "state"], "remote": ["name", "date", "text", "status"],
             "order": "date"},
}
NULLABLE = {"uhrzeitstart", "uhrzeitende", "ort"}

DDL = [
    """CREATE TABLE IF NOT EXISTS websites(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, url TEXT NOT NULL,
        synchronized INTEGER NOT NULL DEFAULT 0, deletflag INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS termine(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, datum DATE NOT NULL,
        uhrzeitstart TIME, uhrzeitende TIME, ort TEXT, repeate TEXT NOT NULL DEFAULT 'no',
        synchronized INTEGER NOT NULL DEFAULT 0, deletflag INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS todo(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, date DATE NOT NULL,
        text TEXT NOT NULL, state TEXT NOT NULL,
        synchronized INTEGER NOT NULL DEFAULT 0, deletflag INTEGER NOT NULL DEFAULT 0)""",
]


def internet_available(timeout=2.0):
    for host in ("8.8.8.8", "1.1.1.1"):
        try:
            with socket.create_connection((host, 53), timeout=timeout):
                return True
        except OSError:
            continue
    return False


def _text(v):
    if v is None:
        return None
    if isinstance(v, str):
        return v
    return v.isoformat() if hasattr(v, "isoformat") else str(v)


# ---------------- Termin-Logik ----------------
def parse_date(s):
    return datetime.strptime(s, "%Y-%m-%d").date()


def occurs_on(row, day):
    try:
        d = parse_date(row["datum"])
    except (TypeError, ValueError, KeyError):
        return False
    if day < d:
        return False
    rep = (row.get("repeate") or "no").lower()
    if rep == "daily":
        return True
    if rep == "weekly":
        return day.weekday() == d.weekday()
    if rep == "monthly":
        return day.day == d.day
    if rep == "yearly":
        return (day.month, day.day) == (d.month, d.day)
    return day == d


def todays_termine(rows, day):
    hits = [r for r in rows if occurs_on(r, day)]
    return sorted(hits, key=lambda r: r.get("uhrzeitstart") or "")


class Database:
    def __init__(self, settings):
        self.s = settings
        self.path = find_db(settings.sync.db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lite() as c:
            for ddl in DDL:
                c.execute(ddl)

    # --- lokal ---
    def _lite(self):
        return _Conn(sqlite3.connect(self.path, timeout=10))

    def rows(self, table):
        spec = TABLES[table]
        sql = f"SELECT {','.join(spec['cols'])} FROM {table} WHERE deletflag=0 ORDER BY {spec['order']}"
        try:
            with self._lite() as c:
                return [dict(zip(spec["cols"], r)) for r in c.execute(sql).fetchall()]
        except sqlite3.Error as e:
            print(f"DB-Fehler ({table}): {e}")
            return []

    def upsert(self, table, values):
        """Lokal speichern, danach versuchen online zu pushen. True = online gespeichert."""
        cols = TABLES[table]["cols"]
        vals = []
        for c in cols:
            v = values.get(c)
            vals.append(None if (v == "" and c in NULLABLE) else v)
        with self._lite() as c:
            sets = ",".join(f"{col}=?" for col in cols[1:])
            cur = c.execute(f"UPDATE {table} SET {sets}, synchronized=0, deletflag=0 WHERE name=?",
                            vals[1:] + [vals[0]])
            if cur.rowcount == 0:
                c.execute(f"INSERT INTO {table} ({','.join(cols)}, synchronized, deletflag) "
                          f"VALUES ({','.join('?' * len(cols))}, 0, 0)", vals)
        try:
            pg = self._pg()
            try:
                cp = pg.cursor()
                self._pg_upsert(cp, table, vals)
                pg.commit()
            finally:
                pg.close()
            with self._lite() as c:
                c.execute(f"UPDATE {table} SET synchronized=1 WHERE name=?", (vals[0],))
            return True
        except Exception as e:
            print(f"Offline gespeichert ({table}/{vals[0]}): {e}")
            return False

    def delete(self, table, name):
        """True = online + lokal gelöscht, False = nur zum Löschen markiert."""
        try:
            pg = self._pg()
            try:
                pg.cursor().execute(f"DELETE FROM {table} WHERE name=%s", (name,))
                pg.commit()
            finally:
                pg.close()
            with self._lite() as c:
                c.execute(f"DELETE FROM {table} WHERE name=?", (name,))
            return True
        except Exception as e:
            print(f"Offline gelöscht ({table}/{name}): {e}")
            with self._lite() as c:
                c.execute(f"UPDATE {table} SET deletflag=1, synchronized=0 WHERE name=?", (name,))
            return False

    def set_todo_state(self, name, state):
        for r in self.rows("todo"):
            if r["name"] == name:
                r["state"] = state
                return self.upsert("todo", r)
        return False

    # --- online ---
    def _pg(self, check=True):
        c = self.s.sync
        if not c.enabled:
            raise RuntimeError("Sync deaktiviert")
        if not c.host:
            raise RuntimeError("Keine Zugangsdaten (Einstellungen → Sync & Daten)")
        if check and not internet_available(1.0):
            raise ConnectionError("Kein Internet")
        import psycopg2
        return psycopg2.connect(host=c.host, dbname=c.database, user=c.user, password=c.password,
                                port=int(c.port), sslmode="require", connect_timeout=10)

    @staticmethod
    def _pg_upsert(cp, table, vals):
        rc = TABLES[table]["remote"]
        upd = ",".join(f"{c}=EXCLUDED.{c}" for c in rc[1:])
        cp.execute(f"INSERT INTO {table} ({','.join(rc)}) VALUES ({','.join(['%s'] * len(rc))}) "
                   f"ON CONFLICT (name) DO UPDATE SET {upd}", vals)

    def sync_all(self):
        """Läuft im Hintergrund-Thread. Rückgabe (ok, Meldung)."""
        if not self.s.sync.enabled:
            return False, "Sync aus"
        if not internet_available():
            return False, "No Internet"
        try:
            pg = self._pg(check=False)
        except Exception as e:
            return False, f"Verbindung fehlgeschlagen: {e}"
        lite = sqlite3.connect(self.path, timeout=10)
        try:
            for t in TABLES:
                self._sync_table(pg, lite, t)
            pg.commit()
            lite.commit()
            return True, "Synchronised"
        except Exception as e:
            pg.rollback()
            lite.rollback()
            return False, str(e)
        finally:
            pg.close()
            lite.close()

    def _sync_table(self, pg, lite, t):
        spec = TABLES[t]
        cols, rcols = spec["cols"], spec["remote"]
        cp = pg.cursor()
        # 1) lokale Löschungen nach online
        for (name,) in lite.execute(f"SELECT name FROM {t} WHERE deletflag=1").fetchall():
            cp.execute(f"DELETE FROM {t} WHERE name=%s", (name,))
        lite.execute(f"DELETE FROM {t} WHERE deletflag=1")
        # 2) offline erstellte/geänderte Einträge nach online
        for r in lite.execute(f"SELECT {','.join(cols)} FROM {t} WHERE synchronized=0").fetchall():
            self._pg_upsert(cp, t, list(r))
        lite.execute(f"UPDATE {t} SET synchronized=1 WHERE synchronized=0")
        # 3) online -> lokal angleichen
        cp.execute(f"SELECT {','.join(rcols)} FROM {t}")
        online = {r[0]: tuple(_text(v) for v in r) for r in cp.fetchall()}
        local = {r[0]: tuple(_text(v) for v in r)
                 for r in lite.execute(f"SELECT {','.join(cols)} FROM {t}").fetchall()}
        for name, vals in online.items():
            if name not in local:
                lite.execute(f"INSERT INTO {t} ({','.join(cols)}, synchronized, deletflag) "
                             f"VALUES ({','.join('?' * len(cols))}, 1, 0)", vals)
            elif local[name] != vals:
                sets = ",".join(f"{c}=?" for c in cols[1:])
                lite.execute(f"UPDATE {t} SET {sets}, synchronized=1 WHERE name=?", vals[1:] + (name,))
        for name in set(local) - set(online):
            lite.execute(f"DELETE FROM {t} WHERE name=?", (name,))


class _Conn:
    """Context-Manager: commit + close."""

    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.conn.commit()
        else:
            self.conn.rollback()
        self.conn.close()
        return False
