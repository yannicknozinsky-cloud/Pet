"""Fußball für die Freunde."""
from PyQt5 import QtCore, QtGui

from .entity import Entity, G


class Ball(Entity):
    def __init__(self, stage, size):
        super().__init__(stage, size)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        self.on_ground = False
        self.set_frame("ball")

    def make_pixmap(self, frame):
        s = self.size_px
        pm = QtGui.QPixmap(s, s)
        pm.fill(QtCore.Qt.transparent)
        p = QtGui.QPainter(pm)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.setPen(QtGui.QPen(QtGui.QColor("#222"), max(1, s // 14)))
        p.setBrush(QtGui.QColor("white"))
        p.drawEllipse(1, 1, s - 2, s - 2)
        p.setBrush(QtGui.QColor("#222"))
        c = s / 2
        for dx, dy, r in ((0, 0, 0.17), (-0.3, -0.2, 0.09), (0.3, -0.2, 0.09), (0, 0.33, 0.09)):
            p.drawEllipse(QtCore.QPointF(c + dx * s, c + dy * s), r * s, r * s)
        p.end()
        return pm

    def place(self, cx, feet):
        self.px = cx - self.size_px / 2
        self.py = feet - self.size_px
        self.vx = self.vy = 0.0
        self.state = "air"
        self._apply_pos(force=True)

    def kick(self, vx, vy):
        self.vx, self.vy = vx, vy

    def tick(self, dt):
        w = self.world
        prev = self.feet
        self.vy += G * dt * 0.8
        self.px += self.vx * dt
        self.py += self.vy * dt
        half = self.size_px / 2
        if self.cx < w.minx + half or self.cx > w.maxx - half:
            self.px = w.clamp_cx(self.cx, half) - half
            self.vx = -self.vx * 0.6
        fl = w.floor_at(self.cx, prev)
        if fl is None:
            fl = w.bottom
        if self.vy >= 0 and self.feet >= fl:
            self.py = fl - self.size_px
            if self.vy > 160:
                self.vy = -self.vy * 0.5
                self.vx *= 0.9
            else:
                self.vy = 0.0
                self.vx *= 0.35 ** dt      # Rollreibung
        self.on_ground = abs(self.feet - fl) < 3
        self._apply_pos()
