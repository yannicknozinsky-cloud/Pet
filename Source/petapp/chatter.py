"""Das Pet redet von selbst: Uhrzeit, Witze, Fun-Facts, Pausen, Nachtkommentar."""
import random
import time
from datetime import datetime

from PyQt5 import QtCore

from . import phrases


class Chatter(QtCore.QObject):
    def __init__(self, stage):
        super().__init__()
        self.stage = stage
        self.t0 = time.monotonic()
        self.next_random = 0.0
        self.last_break = self.t0
        self.announced = None
        self.night_done = False
        self._schedule_random()
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(4000)

    @property
    def s(self):
        return self.stage.settings.chatter

    def _schedule_random(self):
        lo = max(1, int(self.s.min_minutes))
        hi = max(lo, int(self.s.max_minutes))
        self.next_random = time.monotonic() + random.uniform(lo, hi) * 60

    def reschedule(self):
        self._schedule_random()

    def _pet_ready(self):
        pet = self.stage.pet
        return pet is not None and pet.isVisible() and pet.state != "drag" and not pet.sleeping

    def _tick(self):
        if not self.s.enabled or not self._pet_ready():
            return
        pet = self.stage.pet
        now = datetime.now()
        step = {"hour": 60, "half": 30, "quarter": 15}.get(self.s.announce_time)
        key = (now.date(), now.hour, now.minute)
        if step and now.minute % step == 0 and key != self.announced:
            self.announced = key
            text = phrases.time_phrase(now)
            if now.minute == 0 and random.random() < 0.4:
                extra = phrases.special_day(now.date())
                if extra:
                    text += " " + extra
            pet.say(text)
            return
        t = time.monotonic()
        if self.s.break_reminder and t - self.last_break >= self.s.break_minutes * 60:
            self.last_break = t
            pet.say(phrases.pick("break"))
            return
        if not self.night_done and now.hour < 4 and t - self.t0 > 300:
            self.night_done = True
            pet.say(phrases.pick("night"))
            return
        if t >= self.next_random:
            self._schedule_random()
            cats = ["random"] * 3
            if self.s.jokes:
                cats += ["jokes"] * 2
            if self.s.facts:
                cats += ["facts"] * 2
            pet.say(phrases.pick(random.choice(cats)))
