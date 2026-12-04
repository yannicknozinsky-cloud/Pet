"""Haustiere: Der Hund besteht aus deinen Bildern (petapp/assets/dog), die Katze ist gezeichnete Pixel-Art."""
import random
import time
from pathlib import Path

from PyQt5 import QtCore, QtGui

from . import phrases
from .entity import Entity

DOG_DIR = Path(__file__).resolve().parent / "assets" / "dog"
DOG_SIZE = (357, 208)     # gemeinsame Bildgröße aller Hunde-Frames (Pfoten auf gleicher Höhe, Körper mittig)

# Pose -> Datei (dog_01 … dog_16 in der Reihenfolge, in der die Bilder geschickt wurden)
DOG_FILES = {
    "sit1": "01", "sit2": "02", "sit3": "03", "stand": "04",
    "trot0": "05", "run0": "06", "run1": "07", "trot1": "08",
    "bark0": "09", "bark1": "10", "walk0": "11", "sitdown": "12",
    "sleep": "13", "walk1": "14", "run2": "15", "walk2": "16",
}
DOG_SIT_CYCLE = ("sit1", "sit2", "sit1", "sit3")   # leichtes „Atmen“ im Sitzen

# Größe relativ zur Pet-Größe
SCALE = {"dog": 0.85, "cat": 0.45}


def scale_size(kind, pet_size):
    return max(40, int(pet_size * SCALE[kind]))


def _draw_cat(pose):
    """Zeichnet die Katze auf ein 20x20-Raster (schaut nach links)."""
    img = QtGui.QImage(20, 20, QtGui.QImage.Format_ARGB32)
    img.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(img)
    body, dark = QtGui.QColor("#e09a45"), QtGui.QColor("#b4701f")
    light, black = QtGui.QColor("#f1dcbc"), QtGui.QColor("#1c1c1c")

    def R(x1, y1, x2, y2, c):
        p.fillRect(x1, y1, x2 - x1 + 1, y2 - y1 + 1, c)

    if pose == "sleep":
        R(3, 12, 16, 17, body)
        R(2, 13, 6, 17, body)
        R(2, 16, 4, 17, light)
        R(2, 11, 4, 12, dark)
        R(14, 11, 18, 14, dark)
        R(4, 14, 5, 14, black)
    else:
        sit = pose == "sit"
        top = 3 if sit else 6
        if sit:
            R(7, 7, 13, 17, body)
            R(11, 12, 16, 17, body)
            R(16, 16, 19, 17, dark)
        else:
            R(6, 9, 16, 13, body)
            lf, hf = (6, 15) if pose != "walk1" else (7, 14)
            lb, hb = (7, 14) if pose == "walk0" else (6, 15)
            R(lf, 14, lf + 1, 17, dark)
            R(hf, 14, hf + 1, 17, dark)
            R(lb, 14, lb + 1, 17, body)
            R(hb, 14, hb + 1, 17, body)
            R(17, 4, 18, 10, dark)
            R(16, 3, 17, 4, dark)
        R(3, top, 9, top + 5, body)
        R(3, top - 2, 4, top, dark)
        R(8, top - 2, 9, top, dark)
        R(1, top + 3, 3, top + 4, light)
        R(1, top + 3, 1, top + 3, black)
        R(4, top + 1, 5, top + 2, QtGui.QColor("white"))
        R(4, top + 2, 4, top + 2, black)
    p.end()
    return img


class Animal(Entity):
    def __init__(self, stage, size, kind):
        super().__init__(stage, size)
        self.kind = kind
        self.is_dog = kind == "dog"
        self.name = "Hund" if self.is_dog else "Katze"
        self.base_facing = 1 if self.is_dog else -1     # Hunde-Bilder schauen nach rechts
        self.FRAME_STAND = "stand"
        if self.is_dog:
            self.FRAME_UP, self.FRAME_DOWN = "run0", "run1"
            self.WALK_FRAMES = ("walk0", "trot1", "walk1", "walk2")
            self.RUN_FRAMES = ("trot0", "run0", "run1", "run2")
        else:
            self.FRAME_UP, self.FRAME_DOWN = "walk0", "walk1"
            self.WALK_FRAMES = ("walk0", "stand", "walk1", "stand")
            self.RUN_FRAMES = None
        self.fast = False
        self.following = False
        self.task = None
        self.sub = "idle"
        self.idle_t = random.uniform(1, 3)
        self.target = None
        self.blocked_t = 0.0
        self.sound_t = random.uniform(60, 180)
        self.since_near = 0.0
        self.set_frame(self.FRAME_STAND)

    # ---------- Darstellung ----------
    def make_pixmap(self, frame):
        s = self.size_px
        if not self.is_dog:
            pm = QtGui.QPixmap.fromImage(_draw_cat(frame))
            return pm.scaled(s, s, QtCore.Qt.KeepAspectRatio, QtCore.Qt.FastTransformation)
        src = QtGui.QPixmap(str(DOG_DIR / f"dog_{DOG_FILES.get(frame, '04')}.png"))
        out = QtGui.QPixmap(s, s)
        out.fill(QtCore.Qt.transparent)
        if src.isNull():
            return out
        w = s
        h = int(round(s * DOG_SIZE[1] / DOG_SIZE[0]))
        src = src.scaled(w, h, QtCore.Qt.IgnoreAspectRatio, QtCore.Qt.SmoothTransformation)
        p = QtGui.QPainter(out)
        p.drawPixmap(0, s - h, src)       # Pfoten unten am Fensterrand
        p.end()
        return out

    def bubble_y(self):
        if self.is_dog:
            return self.py + self.size_px * (1 - DOG_SIZE[1] / DOG_SIZE[0]) + 4
        return self.py + self.size_px * 0.15

    @property
    def sit_frame(self):
        if self.is_dog:
            return DOG_SIT_CYCLE[int(time.monotonic() / 1.3) % len(DOG_SIT_CYCLE)]
        return "sit"

    def _walk_anim(self, dist):
        self.walk_acc += dist
        frames = self.RUN_FRAMES if (self.fast and self.RUN_FRAMES) else self.WALK_FRAMES
        stride = max(6.0, self.size_px / (7.0 if self.fast else 9.0))
        self.set_frame(frames[int(self.walk_acc / stride) % len(frames)])

    # ---------- Verhalten ----------
    @property
    def speed(self):
        base = self.stage.settings.behavior.walk_speed
        return base * (1.5 if self.is_dog else 0.8)

    def go_sit(self):
        self.sub = "sit"
        if self.is_dog:
            self.start_seq([("sitdown", 0.3)])

    def think(self, dt):
        task = self.task
        if task:
            if task(dt):
                self.task = None
            return
        s = self.stage.settings
        if s.companions.animal_sounds:
            self.sound_t -= dt
            if self.sound_t <= 0:
                self.sound_t = random.uniform(60, 200)
                self.make_sound()
                return
        pet = self.stage.pet
        if self.is_dog and pet is not None and pet.isVisible():
            self._follow(pet, dt)
        else:
            self._wander(dt)

    def make_sound(self):
        self.say(phrases.pick(self.kind), secs=1.6, voice=False, force=True)
        if self.is_dog and self.state == "ground":
            self.start_seq([("bark0", 0.3), ("bark1", 0.35), ("bark0", 0.3)])

    def _rest_frame(self):
        return self.sit_frame if self.sub == "sit" else {"sleep": "sleep"}.get(self.sub, self.FRAME_STAND)

    def _follow(self, pet, dt):
        """Folgt dem Pet mit Hysterese: erst weit weg -> losrennen, erst dicht dran -> stehen bleiben.
        (Vorher: eine einzige Grenze, an der der Hund ständig zwischen Laufen und Stehen wechselte.)"""
        dx = pet.cx - self.cx
        gap = abs(dx)
        same_floor = abs(pet.feet - self.feet) < 20
        stop_d, start_d = self.size_px * 1.1, self.size_px * 2.1
        if self.following and gap < stop_d and same_floor:
            self.following = False
            self.idle_t = random.uniform(1.0, 3.0)
        elif not self.following and (gap > start_d or not same_floor):
            self.following = True
        if not self.following:
            self.since_near = 0.0
            self.blocked_t = 0.0
            self.fast = False
            if gap > 50:
                self.facing = 1 if dx > 0 else -1
            self.set_frame(self._rest_frame())
            self.idle_t -= dt
            if self.idle_t <= 0:
                self.idle_t = random.uniform(2, 6)
                if self.sub == "sit" or random.random() < 0.6:
                    self.sub = "idle"
                    if random.random() < 0.3:
                        self.hop(420)
                else:
                    self.go_sit()
            return
        self.since_near += dt
        if self.sub == "sit":
            self.sub = "idle"
        self.fast = gap > self.size_px * 3.5
        tx = pet.cx - (1 if dx > 0 else -1) * stop_d * 0.7       # nicht bis zur Mitte des Pets laufen
        res = self.step_toward(tx, self.speed * (1.6 if self.fast else 1.0), dt)
        self.blocked_t = self.blocked_t + dt if res == "blocked" else 0.0
        if self.blocked_t > 2.5 or self.since_near > 25:
            self.blocked_t = self.since_near = 0.0
            self.drop_at(pet.cx + random.choice([-1, 1]) * self.size_px * 1.2)

    def _wander(self, dt):
        beh = self.stage.settings.behavior
        self.fast = False
        if self.sub in ("idle", "sit", "sleep"):
            self.idle_t -= dt
            self.set_frame(self._rest_frame())
            if self.idle_t <= 0:
                self.target = self.world.random_target(self.cx, self.feet, self.size_px / 2, beh.cross_screens)
                self.sub = "walk"
            return
        res = self.step_toward(self.target, self.speed, dt)
        self.blocked_t = self.blocked_t + dt if res == "blocked" else 0.0
        if res == "arrived" or self.blocked_t > 0.4:
            self.blocked_t = 0.0
            nxt = random.choice(["idle", "sit", "sleep", "sleep"])
            if nxt == "sit":
                self.go_sit()
            else:
                self.sub = nxt
            self.idle_t = random.uniform(4, 20) if nxt == "sleep" else random.uniform(2, 7)

    def on_land(self, impact):
        self.set_frame(self.FRAME_STAND)

    def mousePressEvent(self, e):
        if e.button() == QtCore.Qt.LeftButton:
            self.make_sound()
            if self.state == "ground":
                self.hop(420)
            e.accept()
        else:
            e.ignore()
