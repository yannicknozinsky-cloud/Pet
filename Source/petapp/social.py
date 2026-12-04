"""Freunde-Aktionen: Unterhaltung, Fangen, Fußball (auch mit dem Hund).

Jedes Spiel ist ein Generator, der pro Tick einmal weiterläuft (yield = bis zum nächsten Tick warten).
"""
import random

from PyQt5 import QtCore

from . import phrases
from .animals import Animal
from .ball import Ball
from .character import Character


class Social(QtCore.QObject):
    def __init__(self, stage):
        super().__init__()
        self.stage = stage
        self.game = None
        self.players = []
        self.dt = 0.0
        self.ball = None
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._auto)

    # ---------- Planung ----------
    @property
    def s(self):
        return self.stage.settings.companions

    def schedule(self):
        self.timer.stop()
        if not self.s.social_events:
            return
        lo = max(1, int(self.s.event_min_minutes))
        hi = max(lo, int(self.s.event_max_minutes))
        self.timer.start(int(random.uniform(lo, hi) * 60_000))

    def _auto(self):
        if self.s.social_events and self.game is None:
            self.start()
        self.schedule()

    def kinds(self):
        out = []
        if self.s.chat:
            out.append("chat")
        if self.s.tag:
            out.append("tag")
        if self.s.football:
            out.append("football")
        return out

    def pool(self, kind):
        """Mitspieler: Fußball auch mit dem Hund, Fangen/Unterhaltung nur mit Figuren."""
        chars = [c for c in self.stage.entities
                 if isinstance(c, Character) and c.isVisible() and c.state != "drag"]
        if kind == "football":
            chars += [a for a in self.stage.entities
                      if isinstance(a, Animal) and a.kind == "dog" and a.isVisible()]
        return chars

    # ---------- Start / Ende ----------
    def start(self, kind=None):
        """True, wenn etwas gestartet wurde."""
        if self.game is not None:
            return False
        options = [k for k in ([kind] if kind else self.kinds()) if len(self.pool(k)) >= 2]
        if not options:
            if self.stage.pet is not None:
                self.stage.pet.say(phrases.pick("no_friends"), now=True)
            return False
        kind = random.choice(options)
        players = self.pool(kind)
        self.players = random.sample(players, 2) if kind == "chat" else players
        self.game = {"chat": self._chat, "tag": self._tag, "football": self._football}[kind]()
        return True

    def stop(self):
        if self.game is not None:
            self.game.close()
            self.game = None
        for p in self.players:
            p.release()
        self.players = []
        if self.ball is not None:
            self.ball.close()
            self.stage.remove(self.ball)
            self.ball = None

    def tick(self, dt):
        if self.game is None:
            return
        self.dt = dt
        if any(not p.isVisible() for p in self.players):
            self.stop()
            return
        try:
            next(self.game)
        except StopIteration:
            self.stop()

    def _wait(self, secs):
        t = 0.0
        while t < secs:
            yield
            t += self.dt

    def _all_arrived(self, chars, limit=20.0):
        t = 0.0
        while any(c.task is not None for c in chars) and t < limit:
            yield
            t += self.dt

    @staticmethod
    def _speaker(players):
        chars = [p for p in players if isinstance(p, Character)]
        return random.choice(chars) if chars else None

    # ---------- Unterhaltung ----------
    def _chat(self):
        left, right = sorted(self.players, key=lambda c: c.cx)
        mid = (left.cx + right.cx) / 2
        gap = left.size_px * 0.55
        left.goto(mid - gap)
        right.goto(mid + gap)
        yield from self._all_arrived([left, right])
        left.hold(+1)
        right.hold(-1)
        lines = random.choice(phrases.DIALOGS)
        for i, line in enumerate(lines):
            (left if i % 2 == 0 else right).say(line, now=True)
            yield from self._wait(max(2.4, len(line) * 0.075 + 1.0))
        yield from self._wait(0.8)

    # ---------- Fangen ----------
    def _tag(self):
        players = list(self.players)
        run = self.stage.settings.behavior.run_speed * 0.8
        st = {"it": random.choice(players), "freeze": 0.0, "last": None, "prey": None}
        flee = {id(p): {"d": random.choice([-1, 1]), "t": 0.0} for p in players}
        st["it"].say(phrases.pick("tag_start"), now=True)

        def make_task(p):
            def task(dt):
                it = st["it"]
                if p is it:
                    if st["freeze"] > 0:                  # frisch gefangen: kurz Luft holen
                        st["freeze"] -= dt
                        p.set_frame(p.FRAME_STAND)
                        return False
                    others = [o for o in players if o is not p]
                    prey = st["prey"]
                    if prey is None or prey is p or prey not in others:
                        cands = [o for o in others if o is not st["last"]] or others
                        prey = st["prey"] = min(cands, key=lambda o: abs(o.cx - p.cx))   # bleibt das Ziel
                    p.step_toward(prey.cx, run, dt)
                    if abs(prey.cx - p.cx) < p.size_px * 0.55 and abs(prey.feet - p.feet) < p.size_px:
                        st.update(last=p, it=prey, freeze=1.4, prey=None)
                        prey.say(phrases.pick("tag_tagged"), now=True, voice=False)
                        prey.hop(500)
                else:
                    f = flee[id(p)]
                    f["t"] -= dt
                    if f["t"] <= 0:                        # Richtung nur alle 0,5 s neu bewerten
                        f["d"] = 1 if p.cx >= it.cx else -1
                        f["t"] = 0.5
                    if p.step_toward(p.cx + f["d"] * 100, run * 0.9, dt) == "blocked":
                        f["d"], f["t"] = -f["d"], 1.2      # am Rand: umdrehen und durchhalten (kein Zittern)
                return False
            return task

        for p in players:
            p.task = make_task(p)
        yield from self._wait(random.uniform(18, 28))
        for p in players:
            p.task = None
        random.choice(players).say(phrases.pick("tag_end"), now=True)
        yield from self._wait(2.5)

    # ---------- Fußball ----------
    def _football(self):
        players = list(self.players)
        run = self.stage.settings.behavior.run_speed * 0.8
        ball = Ball(self.stage, max(18, int(max(p.size_px for p in players) * 0.28)))
        self.ball = ball
        self.stage.add(ball)
        mid = sum(p.cx for p in players) / len(players)
        ball.place(mid, max(p.feet for p in players) - 120)
        ball.show()
        for p in players:
            p.hold()                                       # eigene Spaziergänge pausieren
        talker = self._speaker(players)
        if talker:
            talker.say(phrases.pick("football_start"), now=True)
        kicks, goal_at, cooldown, last, t = 0, random.randint(7, 11), 0.0, None, 0.0
        chaser = None
        blocked = {id(p): 0.0 for p in players}
        while t < 45 and kicks <= goal_at:
            t += self.dt
            cooldown -= self.dt
            best = min(players, key=lambda p: abs(p.cx - ball.cx))
            # Wer zum Ball läuft, wechselt erst, wenn ein anderer deutlich näher ist (kein Hin und Her)
            if chaser is None or abs(best.cx - ball.cx) + 80 < abs(chaser.cx - ball.cx):
                chaser = best
            for p in players:
                if p.state != "ground":
                    continue
                if p is chaser:
                    if hasattr(p, "fast"):
                        p.fast = True
                    res = p.step_toward(ball.cx, run, self.dt)
                    blocked[id(p)] = blocked[id(p)] + self.dt if res == "blocked" else 0.0
                    if blocked[id(p)] > 2.0:               # Ball unerreichbar: vom Himmel neben den Ball fallen
                        blocked[id(p)] = 0.0
                        p.drop_at(ball.cx)
                else:
                    if abs(ball.cx - p.cx) > 40:
                        p.facing = 1 if ball.cx > p.cx else -1
                    p.set_frame(p.FRAME_STAND)
            if (cooldown <= 0 and chaser.state == "ground" and abs(chaser.cx - ball.cx) < chaser.size_px * 0.6
                    and abs(chaser.feet - ball.feet) < chaser.size_px * 0.9 and ball.on_ground):
                mates = [p for p in players if p is not chaser]
                aim = random.choice(mates)
                d = 1 if aim.cx > ball.cx else -1
                if abs(aim.cx - ball.cx) < 40:
                    d = -chaser.facing
                ball.kick(d * random.uniform(330, 560), -random.uniform(320, 560))
                chaser.facing = d
                chaser.hop(300)
                if isinstance(chaser, Animal) and random.random() < 0.3:
                    chaser.say(phrases.pick("dog"), secs=1.2, voice=False, force=True)
                kicks, cooldown, last = kicks + 1, 0.8, chaser
            yield
        if last is not None and isinstance(last, Character):
            last.say(phrases.pick("football_goal"), now=True)
        if last is not None:
            last.hop(620)
        yield from self._wait(2.2)
        talker = self._speaker(players)
        if talker:
            talker.say(phrases.pick("football_end"), now=True)
        yield from self._wait(2.0)
