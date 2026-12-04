"""Sprite-Figuren (Pet, Klone, Freunde): Outfits, Wandern, Stolpern, Hüpfen, Ziehen/Werfen."""
import random
import time
from pathlib import Path

from PyQt5 import QtCore, QtGui

from . import phrases
from .entity import Entity, HARD_LANDING
from .paths import find_sprite_dir

COLOURS = ["blue", "green", "purple", "red"]
GIRL_DIR = Path(__file__).resolve().parent / "assets" / "girl"
GIRL_SIZE = (132, 180)      # Leinwandgröße der Mädchen-Bilder
# Frame -> (Bilddatei, Höhen-Faktor). Seitenbilder schauen nach rechts.
GIRL_FRAMES = {"1": ("front", 1.0), "4": ("front2", 1.0), "5": ("front", 0.80),
               "6": ("front", 0.86), "7": ("front", 0.93),
               "w0": ("side0", 1.0), "w1": ("side1", 1.0), "w2": ("side2", 1.0)}
_PLACEHOLDER = {"blue": "#4a7bd8", "green": "#4cae5d", "purple": "#9b59d0", "red": "#d85a5a"}


class Character(Entity):
    """Eine Figur mit Sprite-Satz <farbe>_shime1-<n>.png.png (n = 1..7)."""

    def __init__(self, stage, size, colour, name="Pet"):
        super().__init__(stage, size)
        self.name = name
        self.colour = colour
        self.kind = "boy"            # boy = Sprite-Dateien, girl = Mädchen aus assets/girl
        self.mode = "walk"          # walk | stay | home
        self.task = None            # Skript: Funktion(dt) -> True wenn fertig
        self.sub = "idle"           # idle | walk
        self.idle_t = random.uniform(0.5, 2.0)
        self.target = None
        self.blocked_t = 0.0
        self.press = None
        self.samples = []
        self.moved = False
        self.last_active = time.monotonic()
        self.set_frame(self.FRAME_STAND)

    # ---------- Darstellung ----------
    def make_pixmap(self, frame):
        if self.kind == "girl":
            return self._girl_pixmap(frame)
        folder = find_sprite_dir(self.stage.settings.general.sprite_dir)
        path = folder / f"{self.colour}_shime1-{frame}.png.png"
        pm = QtGui.QPixmap(str(path))
        if pm.isNull():
            pm = self._placeholder(frame)
        pm = pm.scaled(self.size_px, self.size_px, QtCore.Qt.KeepAspectRatio,
                       QtCore.Qt.SmoothTransformation)
        return pm

    def _girl_pixmap(self, frame):
        """Mädchen aus assets/girl: Front = stehen/fallen/sitzen (gestaucht), Seite = Laufen."""
        s = self.size_px
        key, sy = GIRL_FRAMES.get(frame, ("front", 1.0))
        src = QtGui.QPixmap(str(GIRL_DIR / f"girl_{key}.png"))
        out = QtGui.QPixmap(s, s)
        out.fill(QtCore.Qt.transparent)
        if src.isNull():
            return self._placeholder(frame).scaled(s, s, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
        h = int(round(s * sy))
        w = int(round(s * GIRL_SIZE[0] / GIRL_SIZE[1] * (1 + (1 - sy) * 0.6)))   # beim Stauchen etwas breiter
        src = src.scaled(w, h, QtCore.Qt.IgnoreAspectRatio, QtCore.Qt.SmoothTransformation)
        p = QtGui.QPainter(out)
        p.drawPixmap((s - w) // 2, s - h, src)           # Füße unten am Fensterrand
        p.end()
        return out

    def _placeholder(self, frame):
        """Notbehelf, wenn die Sprite-Dateien fehlen: farbiger Kobold."""
        s = 128
        img = QtGui.QPixmap(s, s)
        img.fill(QtCore.Qt.transparent)
        p = QtGui.QPainter(img)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.setBrush(QtGui.QColor(_PLACEHOLDER.get(self.colour, "#888888")))
        p.setPen(QtCore.Qt.NoPen)
        lift = {"2": 6, "3": 6, "4": 0, "5": -14}.get(frame, 0)
        p.drawEllipse(24, 40 - lift, 80, 84 + lift)
        p.setBrush(QtGui.QColor("white"))
        p.drawEllipse(40, 62, 18, 22)
        p.drawEllipse(70, 62, 18, 22)
        p.setBrush(QtGui.QColor("black"))
        p.drawEllipse(46, 70, 8, 10)
        p.drawEllipse(76, 70, 8, 10)
        p.end()
        return img

    def set_outfit(self, colour=None):
        cur = self.frame[0] if self.frame else self.FRAME_STAND
        if colour:
            self.colour = colour
        self.clear_cache()
        self.set_frame(cur)

    # ---------- Denken ----------
    def think(self, dt):
        if self.task:
            t = self.task
            if t(dt) and self.task is t:   # on_done darf ein neues Skript setzen
                self.task = None
            return
        self.autonomy(dt)

    def autonomy(self, dt):
        beh = self.stage.settings.behavior
        if self.mode != "walk":
            self.set_frame(self.FRAME_SIT if self.mode == "stay" else self.FRAME_STAND)
            return
        if self.sub in ("idle", "sit"):
            self.idle_t -= dt
            self.set_frame(self.FRAME_SIT if self.sub == "sit" else self.FRAME_STAND)
            if self.idle_t <= 0:
                self.pick_target()
            elif beh.hops_per_min and self.chance(beh.hops_per_min * 0.5, dt):
                self.do_hop()
            return
        if self.target is None:
            self.sub = "idle"
            return
        res = self.step_toward(self.target, beh.walk_speed, dt)
        self.blocked_t = self.blocked_t + dt if res == "blocked" else 0.0
        if res == "arrived" or self.blocked_t > 0.4:
            self.blocked_t = 0.0
            self.sub = random.choice(["idle", "idle", "sit"])
            self.idle_t = random.uniform(1.5, 5.0)
            return
        if res == "ok":
            if beh.stumbles and self.chance(beh.stumble_per_min, dt):
                self.stumble()
            elif beh.jumps and self.chance(beh.hops_per_min, dt):
                self.do_hop(forward=True)

    def pick_target(self):
        beh = self.stage.settings.behavior
        self.target = self.world.random_target(self.cx, self.feet, self.size_px / 2, beh.cross_screens)
        self.sub = "walk"

    # ---------- Aktionen ----------
    def stumble(self):
        self.start_seq([("4", 0.30), ("6", 0.15), ("7", 0.30)])
        self.px += self.facing * self.size_px * 0.08
        if self.stage.settings.chatter.react_to_events and random.random() < 0.7:
            self.say(phrases.pick("stumble"), now=True)

    def do_hop(self, forward=False):
        self.hop(540, self.facing * 70 if forward else 0)
        if self.stage.settings.chatter.react_to_events and random.random() < 0.25:
            self.say(phrases.pick("hop"), now=True, voice=False)

    # ---------- Hooks ----------
    def on_jump(self, kind, height):
        react = self.stage.settings.chatter.react_to_events
        if not react or random.random() > 0.5:
            return
        if kind == "up":
            self.say(phrases.pick("jump_up"), now=True)
        elif kind == "hop_down":
            self.say(phrases.pick("hop_down"), now=True)
        elif height > self.size_px * 0.8:
            self.say(phrases.pick("fall_down"), now=True)

    def on_land(self, impact):
        react = self.stage.settings.chatter.react_to_events
        if impact > HARD_LANDING:
            self.start_seq([("6", 0.2), ("7", 0.4), ("5", 1.2)])
            if react:
                self.say(phrases.pick("hard_land"), now=True)
        elif impact > 750:
            self.start_seq([("6", 0.12), ("7", 0.15)])
        else:
            self.set_frame(self.FRAME_STAND)

    # ---------- Maus: ziehen, werfen ----------
    def mousePressEvent(self, e):
        if e.button() != QtCore.Qt.LeftButton:
            e.ignore()
            return
        self.press = e.pos()
        self.moved = False
        self.samples = [(time.monotonic(), e.globalPos().x(), e.globalPos().y())]
        e.accept()

    def mouseMoveEvent(self, e):
        if self.press is None:
            return
        g = e.globalPos()
        if not self.moved and (g - (self.pos() + self.press)).manhattanLength() < 6:
            return
        if not self.moved:
            self.moved = True
            self.seq = []
            self.state = "drag"
            self.set_frame(self.FRAME_UP)
            self.on_grab()
        w = self.world
        nx = min(max(g.x() - self.press.x(), w.minx), w.maxx - self.size_px)
        ny = min(max(g.y() - self.press.y(), w.top), w.bottom - self.size_px)
        self.px, self.py = float(nx), float(ny)
        self.samples.append((time.monotonic(), g.x(), g.y()))
        self.samples = self.samples[-6:]
        self._apply_pos()
        e.accept()

    def mouseReleaseEvent(self, e):
        if e.button() != QtCore.Qt.LeftButton or self.press is None:
            e.ignore()
            return
        self.press = None
        if not self.moved:
            self.on_click()
            return
        vx = vy = 0.0
        if len(self.samples) >= 2:
            t0, x0, y0 = self.samples[0]
            t1, x1, y1 = self.samples[-1]
            if t1 - t0 > 0.001 and time.monotonic() - t1 < 0.12:
                vx, vy = (x1 - x0) / (t1 - t0), (y1 - y0) / (t1 - t0)
        beh = self.stage.settings.behavior
        speed = (vx * vx + vy * vy) ** 0.5
        if beh.throwable and speed > 450:
            k = min(1.0, 1500 / speed) * 0.7
            self.throw(vx * k, vy * k)
            self.on_thrown()
        else:
            self.throw(0.0, 0.0)
        e.accept()

    def on_grab(self):
        if self.stage.settings.chatter.react_to_events:
            self.say(phrases.pick("grab"), now=True)

    def on_thrown(self):
        if self.stage.settings.chatter.react_to_events and random.random() < 0.6:
            self.say(phrases.pick("thrown"), now=True)

    def on_click(self):
        self.say(phrases.pick("click"), now=True)
        self.hop(480)


class Friend(Character):
    """Freund(in): Mädchen (deine Bilder) oder Junge (Sprites), bleibt gern in der Nähe des Pets."""

    def __init__(self, stage, size, colour, name, kind="girl"):
        super().__init__(stage, size, colour, name)
        self.kind = kind
        if kind == "girl":
            self.base_facing = 1                      # Seitenbilder schauen nach rechts
            self.WALK_FRAMES = ("w0", "w1", "w2", "w1")
        self.clear_cache()
        self.set_frame(self.FRAME_STAND)

    def pick_target(self):
        pet = self.stage.pet
        if pet is not None and pet.isVisible() and random.random() < 0.6:
            self.target = self.world.clamp_cx(pet.cx + random.choice([-1, 1]) * random.uniform(70, 260),
                                              self.size_px / 2)
            self.sub = "walk"
        else:
            super().pick_target()

    def on_grab(self):
        self.say(phrases.pick("friend_grab"), now=True, voice=False)

    def on_click(self):
        self.say(phrases.pick("click"), now=True, voice=False)
        self.hop(480)
