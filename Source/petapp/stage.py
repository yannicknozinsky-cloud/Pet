"""Die Bühne: Bildschirme, alle Figuren und der gemeinsame 30-fps-Takt."""
import time

from PyQt5 import QtCore, QtWidgets

from .world import World


class Stage(QtCore.QObject):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.world = World()
        self.entities = []
        self.pet = None
        self.speaker = None
        self.social = None
        self._t = time.monotonic()
        self.refresh_world()
        app = QtWidgets.QApplication.instance()
        app.screenAdded.connect(self.refresh_world)
        app.screenRemoved.connect(self.refresh_world)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(33)

    @property
    def characters(self):
        from .character import Character
        return [e for e in self.entities if isinstance(e, Character)]

    def refresh_world(self, *_):
        app = QtWidgets.QApplication.instance()
        use_avail = self.settings.general.use_available_geometry
        rects = []
        for s in app.screens():
            g = s.availableGeometry() if use_avail else s.geometry()
            rects.append((g.x(), g.y(), g.width(), g.height()))
            try:
                s.geometryChanged.disconnect(self.refresh_world)
            except TypeError:
                pass
            s.geometryChanged.connect(self.refresh_world)
        self.world.set_rects(rects)

    def add(self, e):
        if e not in self.entities:
            self.entities.append(e)

    def remove(self, e):
        if e in self.entities:
            self.entities.remove(e)

    def _tick(self):
        now = time.monotonic()
        dt = min(0.1, now - self._t)
        self._t = now
        for e in list(self.entities):
            e.tick(dt)
        if self.social is not None:
            self.social.tick(dt)
