"""Einstellungsdialog – wird vollständig aus settings.SCHEMA erzeugt."""
import copy

from PyQt5 import QtCore, QtWidgets

from ..settings import DEFAULTS, SCHEMA


class SettingsDialog(QtWidgets.QDialog):
    applied = QtCore.pyqtSignal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Desktop Pet – Einstellungen")
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowStaysOnTopHint)
        self.setMinimumSize(560, 520)
        self.widgets = {}
        lay = QtWidgets.QVBoxLayout(self)
        tabs = QtWidgets.QTabWidget()
        lay.addWidget(tabs)
        for title, items in SCHEMA:
            page = QtWidgets.QWidget()
            form = QtWidgets.QFormLayout(page)
            form.setLabelAlignment(QtCore.Qt.AlignLeft)
            for sec, key, label, kind, extra in items:
                w = self._make(kind, extra)
                self.widgets[(sec, key)] = (w, kind)
                if kind == "bool":
                    form.addRow(w)
                    w.setText(label)
                else:
                    form.addRow(label + ":", w)
            scroll = QtWidgets.QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            tabs.addTab(scroll, title)
        row = QtWidgets.QHBoxLayout()
        reset = QtWidgets.QPushButton("Standard")
        reset.clicked.connect(self.reset_defaults)
        ok = QtWidgets.QPushButton("OK")
        ok.setDefault(True)
        ok.clicked.connect(self.accept_and_apply)
        apply_ = QtWidgets.QPushButton("Übernehmen")
        apply_.clicked.connect(self.apply)
        cancel = QtWidgets.QPushButton("Abbrechen")
        cancel.clicked.connect(self.reject)
        row.addWidget(reset)
        row.addStretch(1)
        for b in (ok, apply_, cancel):
            row.addWidget(b)
        lay.addLayout(row)
        self.load(settings.data)

    # ---------- Widgets ----------
    def _make(self, kind, extra):
        if kind == "bool":
            return QtWidgets.QCheckBox()
        if kind == "int":
            w = QtWidgets.QSpinBox()
            w.setRange(*extra)
            return w
        if kind == "float":
            w = QtWidgets.QDoubleSpinBox()
            w.setRange(extra[0], extra[1])
            w.setSingleStep(extra[2])
            w.setDecimals(2)
            return w
        if kind == "choice":
            w = QtWidgets.QComboBox()
            for value, text in extra:
                w.addItem(text, value)
            return w
        if kind in ("dir", "file"):
            box = QtWidgets.QWidget()
            h = QtWidgets.QHBoxLayout(box)
            h.setContentsMargins(0, 0, 0, 0)
            edit = QtWidgets.QLineEdit()
            btn = QtWidgets.QPushButton("…")
            btn.setFixedWidth(32)

            def browse():
                if kind == "dir":
                    p = QtWidgets.QFileDialog.getExistingDirectory(self, "Ordner wählen", edit.text())
                else:
                    p, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Datei wählen", edit.text())
                if p:
                    edit.setText(p)
            btn.clicked.connect(browse)
            h.addWidget(edit)
            h.addWidget(btn)
            box.edit = edit
            return box
        w = QtWidgets.QLineEdit()
        if kind == "secret":
            w.setEchoMode(QtWidgets.QLineEdit.Password)
        return w

    @staticmethod
    def _set(w, kind, v):
        if kind == "bool":
            w.setChecked(bool(v))
        elif kind in ("int", "float"):
            w.setValue(v)
        elif kind == "choice":
            i = w.findData(v)
            w.setCurrentIndex(max(0, i))
        elif kind in ("dir", "file"):
            w.edit.setText(str(v))
        else:
            w.setText(str(v))

    @staticmethod
    def _get(w, kind):
        if kind == "bool":
            return w.isChecked()
        if kind in ("int", "float"):
            return w.value()
        if kind == "choice":
            return w.currentData()
        if kind in ("dir", "file"):
            return w.edit.text().strip()
        return w.text().strip()

    def load(self, data):
        for (sec, key), (w, kind) in self.widgets.items():
            self._set(w, kind, data[sec][key])

    def reset_defaults(self):
        self.load(copy.deepcopy(DEFAULTS))

    # ---------- Übernehmen ----------
    def apply(self):
        for (sec, key), (w, kind) in self.widgets.items():
            self.settings.data[sec][key] = self._get(w, kind)
        d = self.settings.data
        if d["chatter"]["max_minutes"] < d["chatter"]["min_minutes"]:
            d["chatter"]["max_minutes"] = d["chatter"]["min_minutes"]
        if d["companions"]["event_max_minutes"] < d["companions"]["event_min_minutes"]:
            d["companions"]["event_max_minutes"] = d["companions"]["event_min_minutes"]
        self.settings.save()
        self.applied.emit()

    def accept_and_apply(self):
        self.apply()
        self.accept()
