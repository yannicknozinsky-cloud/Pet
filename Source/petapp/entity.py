"""Basis aller bewegten Fenster (Pet, Freunde, Tiere, Ball): Physik, Stufen, Sprechblase."""
import math
import random
from collections import deque

from PyQt5 import QtCore, QtGui, QtWidgets

from .phrases import strip_tags
from .ui.bubble import Bubble

G = 2600.0           # Schwerkraft (px/s²)
MAX_UP = 1.7         # maximale Sprunghöhe in Körpergrößen
HARD_LANDING = 1450  # Aufprallgeschwindigkeit ab der es weh tut


class Entity(QtWidgets.QLabel):
    FRAME_STAND = "1"
    FRAME_SIT = "5"
    FRAME_UP = "1"
    FRAME_DOWN = "4"
    WALK_FRAMES = ("1", "2", "1", "3")
    is_voice = False       # nur das Haupt-Pet spricht laut

    def __init__(self, stage, size):
        super().__init__()
        self.stage = stage
        self.size_px = int(size)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        self.setWindowFlags(QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint |
                            QtCore.Qt.Tool)
        self.setFixedSize(self.size_px, self.size_px)
        self.setAlignment(QtCore.Qt.AlignCenter)
        self.px = 0.0
        self.py = 0.0
        self.vx = 0.0
        self.vy = 0.0
        self.facing = -1          # aktuelle Blickrichtung (-1 links, +1 rechts)
        self.base_facing = -1     # Richtung, in die die Bilddateien schauen
        self.state = "ground"     # ground | air | busy | drag
        self.frame = None
        self.walk_acc = 0.0
        self.task = None          # Skript: Funktion(dt) -> True wenn fertig
        self._spd = 0.0           # geglättete Geschwindigkeit (für Sprechblase)
        self._last_px = None
        self.seq = []
        self.seq_t = 0.0
        self.seq_then = None
        self.air_from = 0.0
        self._cache = {}
        self._lines = deque()
        self._line_wait = 0.0
        self._bubble = Bubble()
        self._bubble_left = 0.0
        self._bubble_voice = False
        self._last_pos = None

    # ---------- Geometrie ----------
    @property
    def cx(self):
        return self.px + self.size_px / 2

    @property
    def feet(self):
        return self.py + self.size_px

    @property
    def world(self):
        return self.stage.world

    def set_size(self, size):
        size = int(size)
        if size == self.size_px:
            return
        cx, feet = self.cx, self.feet
        self.size_px = size
        self._cache.clear()
        self.setFixedSize(size, size)
        self.px = cx - size / 2
        self.py = feet - size
        self.frame = None
        self.set_frame(self.FRAME_STAND)

    # ---------- Darstellung ----------
    def make_pixmap(self, frame):
        raise NotImplementedError

    def set_frame(self, frame):
        key = (frame, self.facing)
        if key == self.frame:
            return
        pm = self._cache.get(key)
        if pm is None:
            base = self.make_pixmap(frame)
            pm = base if self.facing == self.base_facing else base.transformed(QtGui.QTransform().scale(-1, 1))
            self._cache[key] = pm
        self.setPixmap(pm)
        self.frame = key

    def clear_cache(self):
        self._cache.clear()
        self.frame = None

    # ---------- Platzieren ----------
    def place_on_floor(self, cx):
        cx = self.world.clamp_cx(cx, self.size_px / 2)
        f = self.world.floor_at(cx, self.world.bottom)
        self.px = cx - self.size_px / 2
        self.py = (f if f is not None else self.world.bottom) - self.size_px
        self.state = "ground"
        self.vx = self.vy = 0.0
        self._apply_pos(force=True)

    def drop_at(self, cx, floor_feet=None):
        """Von oben herabfallen lassen (Teleport-Ersatz, wenn ein Ziel unerreichbar ist)."""
        cx = self.world.clamp_cx(cx, self.size_px / 2)
        self.px = cx - self.size_px / 2
        self.py = self.world.top - self.size_px
        self.vx = self.vy = 0.0
        self.air_from = self.feet
        self.state = "air"
        self.seq = []

    def _apply_pos(self, force=False):
        pos = (int(round(self.px)), int(round(self.py)))
        if force or pos != self._last_pos:
            self._last_pos = pos
            self.move(*pos)

    # ---------- Tick ----------
    def tick(self, dt):
        if not self.isVisible():
            return
        if self.state == "air":
            self._air(dt)
        elif self.state == "busy":
            self._run_seq(dt)
        elif self.state == "ground":
            self.think(dt)
        self._apply_pos()
        self._spd = self._spd * 0.85 + (abs(self.px - (self._last_px if self._last_px is not None else self.px)) / max(dt, 1e-3)) * 0.15
        self._last_px = self.px
        self._bubble_tick(dt)

    def think(self, dt):
        pass

    # ---------- Bewegen am Boden ----------
    def move_ground(self, d, speed, dt):
        """Einen Schritt in Richtung d (-1/+1). Rückgabe: ok | blocked | jump | fall."""
        w = self.world
        half = self.size_px / 2
        nx = self.px + d * speed * dt
        ncx = nx + half
        if ncx < w.minx + half * 0.4 or ncx > w.maxx - half * 0.4:
            return "blocked"
        beh = self.stage.settings.behavior
        feet = self.feet
        lead = ncx + d * self.size_px * 0.4
        f_lead = w.floor_at(lead, feet)
        if f_lead is None:
            return "blocked"
        if not beh.cross_screens:
            cur = w.span_at(self.cx, feet)
            if not (cur[0] + half * 0.4 <= ncx <= cur[1] - half * 0.4) or not (cur[0] <= lead < cur[1]):
                return "blocked"
        rise = feet - f_lead
        if rise > 6:
            if beh.jumps and rise <= self.size_px * MAX_UP:
                self.facing = d
                self.start_jump(d, rise)
                return "jump"
            return "blocked"
        self.facing = d
        self.px = nx
        f_c = w.floor_at(self.cx, feet)
        if f_c is None:
            return "blocked"
        drop = f_c - feet
        if drop > 14:
            if beh.jumps and drop <= self.size_px * 0.8:
                self.start_hop_down(d, speed, drop)
            else:
                self.start_fall(d, speed, drop)
            return "fall"
        self.py = f_c - self.size_px
        self._walk_anim(abs(d * speed * dt))
        return "ok"

    def _walk_anim(self, dist):
        self.walk_acc += dist
        stride = max(6.0, self.size_px / 9)
        idx = int(self.walk_acc / stride) % len(self.WALK_FRAMES)
        self.set_frame(self.WALK_FRAMES[idx])

    def step_toward(self, tx, speed, dt):
        """Läuft Richtung tx. Rückgabe: arrived | ok | blocked | jump | fall."""
        dx = tx - self.cx
        if abs(dx) < max(5.0, speed * dt):
            self.set_frame(self.FRAME_STAND)
            return "arrived"
        return self.move_ground(1 if dx > 0 else -1, speed, dt)

    # ---------- Luft ----------
    def start_jump(self, d, rise):
        vy0 = -math.sqrt(2 * G * (rise + 30))
        t_rise = -vy0 / G
        self.vx = d * max(170.0, (0.4 * self.size_px + 12) / (t_rise * 0.6))
        self.vy = vy0
        self.air_from = self.feet
        self.state = "air"
        self.on_jump("up", rise)

    def start_hop_down(self, d, speed, drop):
        self.vx = d * max(speed * 1.3, 110.0)
        self.vy = -320.0
        self.air_from = self.feet
        self.state = "air"
        self.on_jump("hop_down", drop)

    def start_fall(self, d, speed, drop):
        self.vx = d * max(speed * 0.8, 40.0)
        self.vy = 0.0
        self.air_from = self.feet
        self.state = "air"
        self.on_jump("fall", drop)

    def hop(self, strength=540.0, vx=0.0):
        if self.state != "ground":
            return
        self.vy = -strength
        self.vx = vx
        self.air_from = self.feet
        self.state = "air"

    def throw(self, vx, vy):
        self.vx, self.vy = vx, vy
        self.air_from = self.feet
        self.state = "air"
        self.seq = []

    def _air(self, dt):
        w = self.world
        prev_feet = self.feet
        self.vy += G * dt
        self.px += self.vx * dt
        self.py += self.vy * dt
        half = self.size_px / 2
        cx = w.clamp_cx(self.cx, half * 0.4)
        if cx != self.cx:
            self.vx = 0.0
        self.px = cx - half
        fl = w.floor_at(self.cx, prev_feet)
        if fl is None:
            fl = w.bottom
        if self.vy >= 0 and self.feet >= fl:
            impact = self.vy
            self.py = fl - self.size_px
            self.vy = 0.0
            self.vx = 0.0
            self.state = "ground"
            self.on_land(impact)
        else:
            self.set_frame(self.FRAME_DOWN if self.vy > 0 else self.FRAME_UP)

    # ---------- Skripte (Spiele, Timer, Heimweg) ----------
    def goto(self, tx, speed=None, on_done=None, timeout=12.0):
        """Läuft zu tx. Ist das Ziel unerreichbar, fällt die Figur dort vom Himmel."""
        spd = speed or self.stage.settings.behavior.walk_speed
        st = {"t": 0.0, "blocked": 0.0}

        def task(dt):
            st["t"] += dt
            if self.state != "ground":
                return False
            res = self.step_toward(tx, spd, dt)
            st["blocked"] = st["blocked"] + dt if res == "blocked" else 0.0
            if res == "arrived":
                if on_done:
                    on_done()
                return True
            if st["blocked"] > 1.5 or st["t"] > timeout:
                self.drop_at(tx)
                if on_done:
                    on_done()
                return True
            return False

        self.task = task

    def hold(self, face=None):
        """Bleibt stehen (eigene Spaziergänge pausieren), optional in Blickrichtung face."""
        def task(dt):
            if face:
                self.facing = face
            self.set_frame(self.FRAME_STAND)
            return False
        self.task = task

    def release(self):
        self.task = None
        if hasattr(self, "sub"):
            self.sub = "idle"
            self.idle_t = random.uniform(0.5, 2.0)

    # ---------- Frame-Folgen ----------
    def start_seq(self, steps, then=None):
        self.seq = list(steps)
        self.seq_t = 0.0
        self.seq_then = then
        self.state = "busy"
        self.set_frame(self.seq[0][0])

    def _run_seq(self, dt):
        if not self.seq:
            self.state = "ground"
            return
        self.seq_t += dt
        while self.seq and self.seq_t >= self.seq[0][1]:
            self.seq_t -= self.seq[0][1]
            self.seq.pop(0)
            if self.seq:
                self.set_frame(self.seq[0][0])
        if not self.seq:
            self.state = "ground"
            self.set_frame(self.FRAME_STAND)
            cb, self.seq_then = self.seq_then, None
            if cb:
                cb()

    # ---------- Hooks ----------
    def on_jump(self, kind, height):
        pass

    def on_land(self, impact):
        self.set_frame(self.FRAME_STAND)

    # ---------- Sprechen ----------
    def say(self, text, spoken=None, secs=None, html=False, now=False, force=False,
            colour="#222222", voice=True):
        """Zeigt Text in der Blase. spoken=None: gleicher Text laut, ""=nicht sprechen."""
        mode = self.stage.settings.speech.mode
        if mode == "off" and not force:
            return
        plain = strip_tags(text) if html else text
        if spoken is None:
            spoken = plain
        if now:
            self._lines.clear()
            self._hide_bubble()
        job = None
        sp = self.stage.speaker
        if voice and spoken and self.is_voice and sp is not None and mode == "voice":
            job = sp.prefetch(spoken)      # Stimme sofort erzeugen, damit Blase + Ton gemeinsam starten
        self._lines.append((text, job, secs, html, colour))
        self._line_wait = 0.0

    def say_now(self, text, **kw):
        self.say(text, now=True, **kw)

    def _hide_bubble(self):
        self._bubble.hide()
        self._bubble_left = 0.0
        self._bubble_voice = False

    def _bubble_tick(self, dt):
        b = self._bubble
        if b.isVisible():
            self._bubble_left -= dt * (0.35 if self._spd > 120 else 1.0)
            wait_voice = self._bubble_voice and self.stage.speaker is not None and \
                self.stage.speaker.busy and self._bubble_left > -25
            if self._bubble_left <= 0 and not wait_voice:
                self._hide_bubble()
        if not b.isVisible() and self._lines and self.isVisible():
            job = self._lines[0][1]
            if job is not None and not job.ready and self._line_wait < 4.0:
                self._line_wait += dt          # auf die Stimme warten (max. 4 s), dann ohne Ton zeigen
                return
            self._line_wait = 0.0
            text, job, secs, html, colour = self._lines.popleft()
            plain_len = len(strip_tags(text)) if html else len(text)
            b.set_content(text, html=html, colour=colour)
            self._bubble_left = secs if secs else max(self.stage.settings.speech.bubble_seconds,
                                                      1.2 + plain_len * 0.055)
            self._bubble_voice = False
            b.reset()
            if job is not None and self.stage.speaker is not None and \
                    self.stage.settings.speech.mode == "voice":
                self.stage.speaker.speak(job)
                self._bubble_voice = True
            b.show()
            b.raise_()
        if b.isVisible():
            r = self.world.rect_at(self.cx, self.feet)
            b.anchor(self.cx, self.bubble_y(), r, dt, self._spd > 120)

    def bubble_y(self):
        return self.py + self.size_px * 0.08

    def hide_entity(self):
        self._hide_bubble()
        self._lines.clear()
        self.hide()

    def closeEvent(self, e):
        self._bubble.close()
        super().closeEvent(e)

    @staticmethod
    def chance(per_minute, dt):
        return random.random() < per_minute / 60.0 * dt
