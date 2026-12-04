"""Verwaltungsfenster für Termine, To-Dos und Websites (ein gemeinsamer Unterbau)."""
from datetime import datetime

from PyQt5 import QtCore, QtWidgets

TODO_STATES = ["todo", "doing", "done"]
REPEATS = ["no", "daily", "weekly", "monthly", "yearly"]


def _time_ok(v):
    if not v:
        return True
    try:
        datetime.strptime(v, "%H:%M")
        return True
    except ValueError:
        return False


class TableViewer(QtWidgets.QDialog):
    TITLE = ""
    TABLE = ""
    COLUMNS = []   # (key, Überschrift)
    FIELDS = []    # (key, Label, Art, Zusatz)  Art: text|date|time|choice|multiline

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle(self.TITLE)
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowStaysOnTopHint)
        self.setMinimumSize(760, 440)
        lay = QtWidgets.QVBoxLayout(self)
        self.table = QtWidgets.QTableWidget(0, len(self.COLUMNS) + 1)
        self.table.setHorizontalHeaderLabels([c[1] for c in self.COLUMNS] + [""])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        hh.setSectionResizeMode(len(self.COLUMNS), QtWidgets.QHeaderView.ResizeToContents)
        self.table.cellDoubleClicked.connect(lambda r, _c: self.edit(r))
        lay.addWidget(self.table)
        self.status = QtWidgets.QLabel("Doppelklick auf eine Zeile bearbeitet sie.")
        lay.addWidget(self.status)
        row = QtWidgets.QHBoxLayout()
        add = QtWidgets.QPushButton("Hinzufügen")
        add.clicked.connect(lambda: self.edit(None))
        close = QtWidgets.QPushButton("Schließen")
        close.clicked.connect(self.close)
        row.addWidget(add)
        row.addStretch(1)
        row.addWidget(close)
        lay.addLayout(row)
        self.rows = []
        self.reload()

    def reload(self):
        self.rows = self.db.rows(self.TABLE)
        self.table.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            for j, (key, _h) in enumerate(self.COLUMNS):
                v = r.get(key) or ""
                if key.startswith("uhrzeit"):
                    v = v[:5]
                self.table.setItem(i, j, QtWidgets.QTableWidgetItem(str(v)))
            btn = QtWidgets.QPushButton("🗑")
            btn.setFixedWidth(34)
            btn.setToolTip("Löschen")
            btn.clicked.connect(lambda _=False, n=r["name"]: self.remove(n))
            self.table.setCellWidget(i, len(self.COLUMNS), btn)

    def remove(self, name):
        if QtWidgets.QMessageBox.question(self, "Löschen", f"'{name}' wirklich löschen?") \
                != QtWidgets.QMessageBox.Yes:
            return
        online = self.db.delete(self.TABLE, name)
        self.status.setText(f"'{name}' gelöscht." if online else
                            f"'{name}' offline gelöscht – wird beim nächsten Sync übertragen.")
        self.reload()

    def edit(self, row):
        values = dict(self.rows[row]) if row is not None else {}
        res = self.form(values)
        if res is None:
            return
        old = values.get("name")
        online = self.db.upsert(self.TABLE, res)
        if old and old != res["name"]:
            self.db.delete(self.TABLE, old)
        self.status.setText(f"'{res['name']}' gespeichert." if online else
                            f"'{res['name']}' offline gespeichert – wird beim nächsten Sync übertragen.")
        self.reload()

    def form(self, values):
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle(self.TITLE)
        dlg.setWindowFlags(dlg.windowFlags() | QtCore.Qt.WindowStaysOnTopHint)
        dlg.setMinimumWidth(380)
        lay = QtWidgets.QFormLayout(dlg)
        widgets = {}
        for key, label, kind, extra in self.FIELDS:
            cur = values.get(key) or ""
            if kind == "date":
                w = QtWidgets.QDateEdit(calendarPopup=True)
                w.setDisplayFormat("yyyy-MM-dd")
                d = QtCore.QDate.fromString(cur, "yyyy-MM-dd") if cur else QtCore.QDate.currentDate()
                w.setDate(d if d.isValid() else QtCore.QDate.currentDate())
            elif kind == "choice":
                w = QtWidgets.QComboBox()
                w.addItems(extra)
                if cur in extra:
                    w.setCurrentText(cur)
            elif kind == "time":
                w = QtWidgets.QLineEdit(cur[:5])
                w.setPlaceholderText("HH:MM (optional)")
            else:
                w = QtWidgets.QLineEdit(cur)
            widgets[key] = (w, kind)
            lay.addRow(label, w)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addRow(bb)
        while dlg.exec_() == QtWidgets.QDialog.Accepted:
            out = {}
            for key, (w, kind) in widgets.items():
                if kind == "date":
                    out[key] = w.date().toString("yyyy-MM-dd")
                elif kind == "choice":
                    out[key] = w.currentText()
                else:
                    out[key] = w.text().strip()
            err = self.validate(out)
            if not err:
                return out
            QtWidgets.QMessageBox.warning(dlg, "Fehler", err)
        return None

    def validate(self, v):
        return "" if v.get("name") else "Name darf nicht leer sein."


class TerminViewer(TableViewer):
    TITLE = "Termine"
    TABLE = "termine"
    COLUMNS = [("name", "Name"), ("datum", "Datum"), ("uhrzeitstart", "von"),
               ("uhrzeitende", "bis"), ("ort", "Ort"), ("repeate", "Wiederholen")]
    FIELDS = [("name", "Name", "text", None), ("datum", "Datum", "date", None),
              ("uhrzeitstart", "Von", "time", None), ("uhrzeitende", "Bis", "time", None),
              ("ort", "Ort", "text", None), ("repeate", "Wiederholen", "choice", REPEATS)]

    def validate(self, v):
        if not v.get("name"):
            return "Name darf nicht leer sein."
        if not (_time_ok(v["uhrzeitstart"]) and _time_ok(v["uhrzeitende"])):
            return "Uhrzeit bitte als HH:MM eingeben."
        for k in ("uhrzeitstart", "uhrzeitende"):
            if v[k]:
                v[k] += ":00"
        return ""


class ToDoViewer(TableViewer):
    TITLE = "Aufgaben"
    TABLE = "todo"
    COLUMNS = [("name", "Name"), ("date", "Datum"), ("text", "Beschreibung"), ("state", "Status")]
    FIELDS = [("name", "Name", "text", None), ("text", "Beschreibung", "text", None),
              ("date", "Fällig am", "date", None), ("state", "Status", "choice", TODO_STATES)]


class WebsiteViewer(TableViewer):
    TITLE = "Websites"
    TABLE = "websites"
    COLUMNS = [("name", "Name"), ("url", "URL")]
    FIELDS = [("name", "Name", "text", None), ("url", "URL", "text", None)]

    def validate(self, v):
        if not v.get("name") or not v.get("url"):
            return "Bitte Name und URL eingeben."
        if "://" not in v["url"]:
            v["url"] = "https://" + v["url"]
        return ""
