"""Einstellungen (JSON in ~/.config/desktoppet/settings.json) + Schema für den Dialog."""
import ast
import copy
import json
import os

from .paths import CONFIG_DIR, PROJECT_DIR

COLOURS = ["blue", "green", "purple", "red"]

DEFAULTS = {
    "general": {
        "user_name": "Yannick", "pet_name": "Taro", "pet_size": 128, "colour": "random",
        "autostart": False, "use_available_geometry": True, "sprite_dir": "", "start_throw": True,
    },
    "speech": {
        "mode": "voice", "voice": "de-DE-ConradNeural", "rate": 1.2, "pitch": 9,
        "volume": 1.0, "bubble_seconds": 4.0,
    },
    "behavior": {
        "walk_speed": 45, "run_speed": 380, "cross_screens": True, "jumps": True,
        "stumbles": True, "stumble_per_min": 1.0, "hops_per_min": 1.0,
        "random_outfit": True, "outfit_minutes": 45, "sleep_at_night": True, "throwable": True,
    },
    "chatter": {
        "enabled": True, "min_minutes": 3, "max_minutes": 9, "announce_time": "half",
        "jokes": True, "facts": True, "break_reminder": True, "break_minutes": 60,
        "react_to_events": True,
    },
    "briefing": {"on_start": True, "show_todos": True},
    "companions": {
        "cat": False, "dog": False, "friends": 0, "friend_style": "girl", "social_events": True,
        "event_min_minutes": 3, "event_max_minutes": 8,
        "tag": True, "football": True, "chat": True, "animal_sounds": True,
    },
    "sync": {
        "enabled": True, "on_start": True, "db_path": "",
        "host": "", "database": "postgres", "user": "postgres", "password": "", "port": 5432,
    },
    "google": {"enabled": True, "write_back": True, "credentials_path": "", "calendar_id": "primary"},
    "wakeword": {"enabled": True, "keywords": "hey taro, taro", "model_path": ""},
}

# --- Schema für den Einstellungsdialog: (Tab, [(section, key, label, kind, extra)]) ---
_COLOUR_CHOICES = [("random", "Zufällig"), ("blue", "Blau"), ("green", "Grün"),
                   ("purple", "Lila"), ("red", "Rot")]
SCHEMA = [
    ("Allgemein", [
        ("general", "user_name", "Dein Name", "str", {}),
        ("general", "pet_name", "Name des Pets", "str", {}),
        ("general", "pet_size", "Größe (Pixel)", "int", (48, 400)),
        ("general", "colour", "Farbe beim Start", "choice", _COLOUR_CHOICES),
        ("general", "autostart", "Beim Anmelden automatisch starten", "bool", {}),
        ("general", "start_throw", "Beim Start quer über den Bildschirm geworfen werden", "bool", {}),
        ("general", "use_available_geometry", "Taskleiste als Boden benutzen", "bool", {}),
        ("general", "sprite_dir", "Sprite-Ordner (leer = automatisch)", "dir", {}),
    ]),
    ("Sprache", [
        ("speech", "mode", "Ausgabe", "choice", [
            ("voice", "Text + Sprache"), ("text", "Nur Text (stumm)"),
            ("off", "Gar nichts (nur Wecker/Timer)")]),
        ("speech", "voice", "Stimme (edge-tts)", "str", {}),
        ("speech", "rate", "Sprechtempo", "float", (0.5, 2.0, 0.05)),
        ("speech", "pitch", "Tonhöhe (Halbtöne)", "int", (-12, 24)),
        ("speech", "volume", "Lautstärke", "float", (0.0, 1.0, 0.05)),
        ("speech", "bubble_seconds", "Mindest-Anzeigedauer Sprechblase (s)", "float", (2.0, 20.0, 0.5)),
    ]),
    ("Verhalten", [
        ("behavior", "walk_speed", "Lauftempo (px/s)", "int", (10, 300)),
        ("behavior", "run_speed", "Renntempo (px/s)", "int", (100, 1200)),
        ("behavior", "cross_screens", "Zwischen Bildschirmen wechseln", "bool", {}),
        ("behavior", "jumps", "Springen (Höhenunterschiede, Hüpfer)", "bool", {}),
        ("behavior", "stumbles", "Stolpern", "bool", {}),
        ("behavior", "stumble_per_min", "Stolpern pro Minute (ca.)", "float", (0.0, 10.0, 0.1)),
        ("behavior", "hops_per_min", "Hüpfer pro Minute (ca.)", "float", (0.0, 10.0, 0.1)),
        ("behavior", "random_outfit", "Zieht sich von selbst um (Farbwechsel)", "bool", {}),
        ("behavior", "outfit_minutes", "Umziehen alle ~ Minuten", "int", (5, 240)),
        ("behavior", "sleep_at_night", "Nachts müde / Nickerchen", "bool", {}),
        ("behavior", "throwable", "Mit der Maus werfbar", "bool", {}),
    ]),
    ("Plaudern", [
        ("chatter", "enabled", "Spricht von selbst", "bool", {}),
        ("chatter", "min_minutes", "Frühestens nach (Min.)", "int", (1, 180)),
        ("chatter", "max_minutes", "Spätestens nach (Min.)", "int", (1, 240)),
        ("chatter", "announce_time", "Uhrzeit ansagen", "choice", [
            ("off", "Nie"), ("hour", "Jede volle Stunde"),
            ("half", "Alle 30 Minuten"), ("quarter", "Alle 15 Minuten")]),
        ("chatter", "jokes", "Witze erzählen", "bool", {}),
        ("chatter", "facts", "Fun-Facts erzählen", "bool", {}),
        ("chatter", "break_reminder", "Pausen-Erinnerung", "bool", {}),
        ("chatter", "break_minutes", "Pause alle (Min.)", "int", (10, 240)),
        ("chatter", "react_to_events", "Kommentiert Stolpern, Sprünge, Hochheben …", "bool", {}),
        ("briefing", "on_start", "Beim Start Termine/To-Dos vorlesen", "bool", {}),
        ("briefing", "show_todos", "… auch die To-Dos", "bool", {}),
    ]),
    ("Freunde & Tiere", [
        ("companions", "cat", "Katze", "bool", {}),
        ("companions", "dog", "Hund", "bool", {}),
        ("companions", "friends", "Anzahl Freunde", "int", (0, 4)),
        ("companions", "friend_style", "Freunde sind", "choice", [
            ("girl", "Mädchen"), ("boy", "Jungs"), ("mixed", "Gemischt")]),
        ("companions", "social_events", "Spielen/Unterhalten sich von selbst", "bool", {}),
        ("companions", "event_min_minutes", "Aktion frühestens nach (Min.)", "int", (1, 60)),
        ("companions", "event_max_minutes", "Aktion spätestens nach (Min.)", "int", (1, 120)),
        ("companions", "tag", "Fangen spielen", "bool", {}),
        ("companions", "football", "Fußball spielen", "bool", {}),
        ("companions", "chat", "Unterhaltungen", "bool", {}),
        ("companions", "animal_sounds", "Tiere melden sich (Wuff/Miau)", "bool", {}),
    ]),
    ("Sync & Daten", [
        ("google", "enabled", "Google-Kalender für Termine benutzen", "bool", {}),
        ("google", "write_back", "Änderungen aus der App auch in Google speichern", "bool", {}),
        ("google", "credentials_path", "credentials.json (leer = automatisch suchen)", "file", {}),
        ("google", "calendar_id", "Kalender-ID (primary = Hauptkalender)", "str", {}),
        ("sync", "enabled", "Online-Sync (Supabase) für To-Dos/Websites benutzen", "bool", {}),
        ("sync", "on_start", "Beim Start synchronisieren", "bool", {}),
        ("sync", "db_path", "SQLite-Datei (leer = automatisch)", "file", {}),
        ("sync", "host", "Host", "str", {}),
        ("sync", "database", "Datenbank", "str", {}),
        ("sync", "user", "Benutzer", "str", {}),
        ("sync", "password", "Passwort", "secret", {}),
        ("sync", "port", "Port", "int", (1, 65535)),
    ]),
    ("Wake-Word", [
        ("wakeword", "enabled", "Wake-Word aktiv", "bool", {}),
        ("wakeword", "keywords", "Wörter (Komma getrennt)", "str", {}),
        ("wakeword", "model_path", "Vosk-Modell-Ordner (leer = automatisch)", "dir", {}),
    ]),
]


class Section:
    """Attributzugriff auf ein Dict (Schreibzugriffe landen im Original)."""

    def __init__(self, data):
        object.__setattr__(self, "_d", data)

    def __getattr__(self, k):
        try:
            return self._d[k]
        except KeyError:
            raise AttributeError(k)

    def __setattr__(self, k, v):
        self._d[k] = v


def _merge(base, override):
    for sec, vals in (override or {}).items():
        if sec not in base or not isinstance(vals, dict):
            continue
        for k, v in vals.items():
            if k not in base[sec]:
                continue
            want = type(base[sec][k])
            try:
                if want is bool:
                    v = bool(v)
                elif want in (int, float, str):
                    v = want(v)
            except (TypeError, ValueError):
                continue
            base[sec][k] = v
    return base


def _legacy_pg():
    """Liest PG_CONFIG aus einer alten saveconfig.py (nur beim ersten Start)."""
    p = PROJECT_DIR / "saveconfig.py"
    if not p.exists():
        return None
    try:
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "PG_CONFIG" for t in node.targets):
                return ast.literal_eval(node.value)
    except Exception:
        return None
    return None


class Settings:
    FILE = CONFIG_DIR / "settings.json"

    def __init__(self, data=None):
        self.data = _merge(copy.deepcopy(DEFAULTS), data or {})

    def __getattr__(self, name):
        if name == "data":
            raise AttributeError(name)
        if name in self.data:
            return Section(self.data[name])
        raise AttributeError(name)

    @classmethod
    def load(cls):
        raw = {}
        try:
            raw = json.loads(cls.FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        s = cls(raw)
        if not s.data["sync"]["host"]:
            legacy = _legacy_pg()
            if legacy:
                s.data["sync"].update({
                    "host": legacy.get("host", ""), "database": legacy.get("database", "postgres"),
                    "user": legacy.get("user", "postgres"), "password": legacy.get("password", ""),
                    "port": int(legacy.get("port", 5432)),
                })
                s.save()
        return s

    def save(self):
        self.FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)  # enthält das DB-Passwort
        except OSError:
            pass
        os.replace(tmp, self.FILE)
