"""Sprechblase: weiße, abgerundete Blase mit kleinem Zeiger nach unten."""
from PyQt5 import QtCore, QtGui, QtWidgets

TAIL = 9
PAD_X, PAD_Y = 11, 8


class Bubble(QtWidgets.QWidget):
    def __init__(self, max_width=260):
        super().__init__()
        self.setWindowFlags(QtCore.Qt.FramelessWindowHint | QtCore.Qt.Tool |
                            QtCore.Qt.WindowStaysOnTopHint | QtCore.Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        self.setAttribute(QtCore.Qt.WA_ShowWithoutActivating)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        self.max_width = max_width
        self.label = QtWidgets.QLabel(self)
        self.label.setWordWrap(True)
        self.label.setTextFormat(QtCore.Qt.RichText)
        self.label.setAlignment(QtCore.Qt.AlignCenter)
        self.tail_dx = 0  # Versatz des Zeigers von der Mitte (bei Randkorrektur)
        self._ax = None
        self._ay = None

    def set_content(self, text, html=False, colour="#222222", bold=False, size_pt=None):
        if not html:
            text = (text.replace("&", "&amp;").replace("<", "&lt;")
                    .replace(">", "&gt;").replace("\n", "<br>"))
        weight = "font-weight:bold;" if bold else ""
        size = f"font-size:{size_pt}pt;" if size_pt else ""
        rich = f'<span style="color:{colour};{weight}{size}">{text}</span>'
        # Größe mit QTextDocument messen: schmale Blase für kurze Sätze, Umbruch bei langen
        doc = QtGui.QTextDocument()
        doc.setDefaultFont(self.label.font())
        doc.setHtml(rich)
        doc.setTextWidth(self.max_width)
        w = min(self.max_width, int(doc.idealWidth()) + 4)
        doc.setTextWidth(w)
        h = int(doc.size().height()) + 2
        self.label.setText(rich)
        self.label.setFixedSize(w, h)
        self.setFixedSize(w + 2 * PAD_X, h + 2 * PAD_Y + TAIL)
        self.label.move(PAD_X, PAD_Y)
        self.update()

    def reset(self):
        """Beim Neuanzeigen: Position neu übernehmen."""
        self._ax = None
        self._ay = None

    @staticmethod
    def _follow(cur, target, dt, dead, max_v, max_trail):
        """Bleibt in der Toleranzzone stehen, zieht langsam nach und springt erst bei großem Abstand nach.
        So steht die Blase beim Rennen jeweils ein paar Sekunden still und bleibt lesbar."""
        if cur is None:
            return target
        d = target - cur
        if abs(d) <= dead:
            return cur
        if abs(d) > max_trail:                      # zu weit zurück: einmal nachspringen statt mitzuschmieren
            return target - dead if d > 0 else target + dead
        step = min(abs(d) - dead, max_v * dt)
        return cur + (step if d > 0 else -step)

    def anchor(self, cx, top_y, bounds, dt=0.033, fast=False):
        """Blase über (cx, top_y) halten, in `bounds` = (x, y, w, h) begrenzt.
        Kleine Bewegungen (Zittern, Hüpfer) übertragen sich nicht; beim Rennen (fast) steht die Blase
        still und springt erst nach, wenn die Figur weit weg ist."""
        bx, by, bw, bh = bounds
        self._ax = self._follow(getattr(self, "_ax", None), cx, dt, 45, 0 if fast else 170, 420 if fast else 520)
        self._ay = self._follow(getattr(self, "_ay", None), top_y, dt, 16, 260, 120)
        x = int(self._ax - self.width() / 2)
        x = max(bx, min(x, bx + bw - self.width()))
        y = int(self._ay - self.height() + 2)
        y = max(by, y)
        self.tail_dx = int(cx - (x + self.width() / 2))
        self.move(x, y)

    def paintEvent(self, _event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        body_h = self.height() - TAIL
        p.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 40), 1))
        p.setBrush(QtGui.QColor(255, 255, 255, 245))
        p.drawRoundedRect(QtCore.QRectF(0.5, 0.5, self.width() - 1, body_h - 1), 14, 14)
        mid = self.width() / 2 + max(-self.width() / 2 + 18, min(self.tail_dx, self.width() / 2 - 18))
        tail = QtGui.QPolygonF([QtCore.QPointF(mid - 7, body_h - 1),
                                QtCore.QPointF(mid + 7, body_h - 1),
                                QtCore.QPointF(mid, body_h + TAIL - 1)])
        p.setPen(QtCore.Qt.NoPen)
        p.drawPolygon(tail)
