"""Bildschirm-Geometrie und Böden (ohne Qt, daher testbar).

Jeder Bildschirm ist ein Rechteck (x, y, w, h). Der Boden eines Bildschirms ist sein
unterer Rand. Stehen Bildschirme unterschiedlich hoch, entstehen Stufen: das Pet springt
hinauf, hüpft hinunter oder fällt.
"""
import random


class World:
    def __init__(self, rects=None):
        self.rects = []
        self.set_rects(rects or [(0, 0, 1920, 1080)])

    def set_rects(self, rects):
        self.rects = [tuple(int(v) for v in r) for r in rects] or [(0, 0, 1920, 1080)]

    # --- Grenzen ---
    @property
    def minx(self):
        return min(r[0] for r in self.rects)

    @property
    def maxx(self):
        return max(r[0] + r[2] for r in self.rects)

    @property
    def top(self):
        return min(r[1] for r in self.rects)

    @property
    def bottom(self):
        return max(r[1] + r[3] for r in self.rects)

    def clamp_cx(self, cx, margin=0):
        return min(max(cx, self.minx + margin), self.maxx - 1 - margin)

    # --- Böden ---
    def _cover(self, cx):
        return [r for r in self.rects if r[0] <= cx < r[0] + r[2]]

    def floor_at(self, cx, feet):
        """Nächster Boden unter (oder auf) Fußhöhe `feet`; sonst der nächstgelegene Boden
        darüber (= Stufe nach oben). None = dort ist kein Bildschirm."""
        cover = self._cover(cx)
        if not cover:
            return None
        bottoms = [r[1] + r[3] for r in cover]
        below = [b for b in bottoms if b >= feet - 4]
        return min(below) if below else max(bottoms)

    def rect_at(self, cx, feet):
        f = self.floor_at(cx, feet)
        if f is None:
            return self.rects[0]
        for r in self._cover(cx):
            if r[1] + r[3] == f:
                return r
        return self.rects[0]

    def span_at(self, cx, feet):
        """Horizontale Strecke, die auf gleicher Bodenhöhe zusammenhängt."""
        r = self.rect_at(cx, feet)
        bottom = r[1] + r[3]
        lo, hi = r[0], r[0] + r[2]
        changed = True
        while changed:
            changed = False
            for o in self.rects:
                if o[1] + o[3] != bottom:
                    continue
                if o[0] <= hi and o[0] + o[2] > hi:
                    hi = o[0] + o[2]
                    changed = True
                if o[0] + o[2] >= lo and o[0] < lo:
                    lo = o[0]
                    changed = True
        return lo, hi

    def random_target(self, cx, feet, margin, cross=True):
        lo, hi = self.span_at(cx, feet)
        if cross and len(self.rects) > 1 and random.random() < 0.4:
            lo, hi = self.minx, self.maxx
        lo, hi = lo + margin, hi - margin
        if hi <= lo:
            return (lo + hi) / 2
        return random.uniform(lo, hi)

    def home_cx(self, margin):
        """Ecke unten rechts auf dem tiefsten Bildschirm."""
        r = max(self.rects, key=lambda r: (r[1] + r[3], r[0] + r[2]))
        return r[0] + r[2] - margin
