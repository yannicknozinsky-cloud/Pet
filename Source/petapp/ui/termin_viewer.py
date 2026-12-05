"""Terminübersicht: nach Tagen gruppiert, mit Filter, Suche, Bearbeiten-Dialog und Sync-Status."""
from datetime import date, datetime, timedelta

from PyQt5 import QtCore, QtGui, QtWidgets

from .. import recur
from ..db import occurs_on, parse_date

WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
          "Oktober", "November", "Dezember"]
REPEAT_CHOICES = [("no", "Einmalig"), ("daily", "Täglich"), ("weekly", "Wöchentlich"),
                  ("monthly", "Monatlich"), ("yearly", "Jährlich")]
VIEWS = [("upcoming", "Kommende"), ("today", "Heute"), ("recurring", "Wiederkehrend"),
         ("past", "Vergangene"), ("all", "Alle")]

STYLE = """
QDialog { background: #f5f6f8; }
QLabel#title { font-size: 20px; font-weight: 700; color: #1d2433; }
QLabel#sub { color: #667085; }
QLabel#status { color: #667085; padding: 2px 4px; }
QLineEdit, QComboBox { padding: 6px 10px; border: 1px solid #d0d5dd; border-radius: 8px; background: white; }
QPushButton { padding: 7px 14px; border-radius: 8px; border: 1px solid #d0d5dd; background: white; }
QPushButton:hover { background: #eef1f6; }
QPushButton#primary { background: #2f6fed; color: white; border: none; font-weight: 600; }
QPushButton#primary:hover { background: #2559c4; }
QPushButton#icon { padding: 3px 8px; border: none; background: transparent; font-size: 15px; }
QPushButton#icon:hover { background: #e4e8ef; }
QTableWidget { background: white; border: 1px solid #e4e7ec; border-radius: 10px; gridline-color: transparent;
               selection-background-color: #e8f0fe; selection-color: #1d2433; }
QTableWidget::item { padding: 6px 8px; border-bottom: 1px solid #f0f2f5; }
QHeaderView::section { background: white; border: none; padding: 6px 8px; color: #667085; font-weight: 600; }
"""


def day_title(d, today):
    diff = (d - today).days
    prefix = {0: "Heute · ", 1: "Morgen · ", -1: "Gestern · "}.get(diff, "")
    return f"{prefix}{WEEKDAYS[d.weekday()]}, {d.day}. {MONTHS[d.month - 1]}" + \
           (f" {d.year}" if d.year != today.year else "")


def next_occurrence(row, today, horizon=400):
    """Nächster Tag ab `today`, an dem der Termin stattfindet (None = nie mehr)."""
    for i in range(horizon):
        d = today + timedelta(days=i)
        if occurs_on(row, d):
            return d
    return None


def build_entries(rows, view, today, query=""):
    """Liste aus ('head', Text, Datum) und ('item', Zeile, Anzeige-Datum) – nach Ansicht gefiltert."""
    q = query.strip().lower()
    items = []
    for r in rows:
        if q and q not in " ".join(str(r.get(k) or "") for k in ("name", "ort", "datum")).lower():
            continue
        try:
            first = parse_date(r["datum"])
        except (TypeError, ValueError):
            continue
        repeating = (r.get("repeate") or "no") != "no" or bool(r.get("recurrence"))
        if view == "recurring":
            if repeating:
                items.append((next_occurrence(r, today) or first, r))
        elif view == "past":
            if not repeating and first < today:
                items.append((first, r))
        elif view == "all":
            items.append((first, r))
        elif view == "today":
            if occurs_on(r, today):
                items.append((today, r))
        else:  # upcoming: die nächsten 60 Tage, wiederkehrende an jedem Termin
            for i in range(60):
                d = today + timedelta(days=i)
                if occurs_on(r, d):
                    items.append((d, r))
                    if not repeating:
                        break
                    if i > 45 or len([1 for x in items if x[1] is r]) >= 4:   # pro Serie nur die nächsten Termine
                        break
    items.sort(key=lambda x: (x[0], x[1].get("uhrzeitstart") or "", x[1]["name"]),
               reverse=(view == "past"))
    out, last = [], None
    for d, r in items:
        if view != "recurring" and d != last:
            out.append(("head", day_title(d, today), d))
            last = d
        out.append(("item", r, d))
    return out


class TerminViewer(QtWidgets.QDialog):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Termine")
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowStaysOnTopHint)
        self.setMinimumSize(820, 560)
        self.setStyleSheet(STYLE)
        self._sig = None
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(10)

        head = QtWidgets.QHBoxLayout()
        box = QtWidgets.QVBoxLayout()
        t = QtWidgets.QLabel("📅  Termine")
        t.setObjectName("title")
        self.sub = QtWidgets.QLabel()
        self.sub.setObjectName("sub")
        box.addWidget(t)
        box.addWidget(self.sub)
        head.addLayout(box)
        head.addStretch(1)
        sync = QtWidgets.QPushButton("↻  Synchronisieren")
        sync.clicked.connect(self.sync_now)
        add = QtWidgets.QPushButton("＋  Neuer Termin")
        add.setObjectName("primary")
        add.clicked.connect(lambda: self.edit(None))
        head.addWidget(sync)
        head.addWidget(add)
        lay.addLayout(head)

        bar = QtWidgets.QHBoxLayout()
        self.view = QtWidgets.QComboBox()
        for key, text in VIEWS:
            self.view.addItem(text, key)
        self.view.currentIndexChanged.connect(self.reload)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("🔍  Suchen (Name, Ort, Datum)")
        self.search.textChanged.connect(self.reload)
        bar.addWidget(self.view)
        bar.addWidget(self.search, 1)
        lay.addLayout(bar)

        self.table = QtWidgets.QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Zeit", "Termin", "Ort", "Wiederholung", ""])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QtWidgets.QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(4, QtWidgets.QHeaderView.ResizeToContents)
        self.table.cellDoubleClicked.connect(self._double)
        lay.addWidget(self.table, 1)

        self.status = QtWidgets.QLabel()
        self.status.setObjectName("status")
        lay.addWidget(self.status)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        close = QtWidgets.QPushButton("Schließen")
        close.clicked.connect(self.close)
        row.addWidget(close)
        lay.addLayout(row)

        self.entries = []
        self.reload()
        self.timer = QtCore.QTimer(self)          # zeigt Ergebnisse des Hintergrund-Syncs automatisch
        self.timer.timeout.connect(lambda: self.reload(quiet=True))
        self.timer.start(3000)

    # ---------- Anzeige ----------
    def _sync_text(self, rows):
        pending = sum(1 for r in self._all_rows_state() if r)
        google = self.db.google_active()
        base = "Mit Google-Kalender verbunden – Änderungen erscheinen auch auf Handy und Laptop." if google \
            else "Nur lokal/Supabase – Google-Kalender ist nicht eingerichtet (Einstellungen → Sync & Daten)."
        return base + (f"  ·  {pending} Änderung(en) warten auf Sync" if pending else "")

    def _all_rows_state(self):
        try:
            with self.db._lite() as c:
                return [1 for _ in c.execute("SELECT 1 FROM termine WHERE synchronized=0 OR deletflag=1")]
        except Exception:
            return []

    def reload(self, *_a, quiet=False):
        rows = self.db.rows("termine")
        view, query, today = self.view.currentData(), self.search.text(), date.today()
        sig = (repr(rows), view, query, today, len(self._all_rows_state()))
        if quiet and sig == self._sig:
            return
        self._sig = sig
        self.sub.setText(self._sync_text(rows))
        self.entries = build_entries(rows, view, today, query)
        sel = self.table.currentRow()
        scroll = self.table.verticalScrollBar().value()
        self.table.clearSpans()
        self.table.setRowCount(len(self.entries))
        for i, e in enumerate(self.entries):
            if e[0] == "head":
                self._head_row(i, e[1], e[2] == today)
            else:
                self._item_row(i, e[1], e[2], today, view)
        if quiet:
            self.table.verticalScrollBar().setValue(scroll)
            if 0 <= sel < self.table.rowCount():
                self.table.selectRow(sel)
        if not self.entries:
            self.status.setText("Keine Termine in dieser Ansicht.")
        elif not quiet:
            self.status.setText("Doppelklick auf einen Termin bearbeitet ihn.")

    def _head_row(self, i, text, is_today):
        it = QtWidgets.QTableWidgetItem(text)
        f = it.font()
        f.setBold(True)
        it.setFont(f)
        it.setForeground(QtGui.QColor("#2f6fed" if is_today else "#344054"))
        it.setBackground(QtGui.QColor("#e8f0fe" if is_today else "#f2f4f7"))
        it.setFlags(QtCore.Qt.ItemIsEnabled)
        self.table.setItem(i, 0, it)
        self.table.setSpan(i, 0, 1, 5)
        self.table.setRowHeight(i, 30)

    def _item_row(self, i, r, d, today, view):
        s, e = (r.get("uhrzeitstart") or "")[:5], (r.get("uhrzeitende") or "")[:5]
        zeit = f"{s} – {e}" if s and e else (s or "ganztägig")
        if view in ("recurring", "all", "past"):
            zeit = f"{d.strftime('%d.%m.%Y')}\n{zeit}"
        past = d < today
        cells = [zeit, r["name"], r.get("ort") or "", recur.describe(r.get("recurrence"), r.get("repeate"))]
        for j, text in enumerate(cells):
            it = QtWidgets.QTableWidgetItem(text)
            it.setData(QtCore.Qt.UserRole, r["id"])
            if j == 1:
                f = it.font()
                f.setBold(True)
                it.setFont(f)
            if j == 3 and text:
                it.setForeground(QtGui.QColor("#6941c6"))
            elif past:
                it.setForeground(QtGui.QColor("#98a2b3"))
            self.table.setItem(i, j, it)
        w = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        eb = QtWidgets.QPushButton("✎")
        eb.setObjectName("icon")
        eb.setToolTip("Bearbeiten")
        eb.clicked.connect(lambda _=False, rid=r["id"]: self.edit(rid))
        db_ = QtWidgets.QPushButton("🗑")
        db_.setObjectName("icon")
        db_.setToolTip("Löschen")
        db_.clicked.connect(lambda _=False, rid=r["id"]: self.remove(rid))
        h.addWidget(eb)
        h.addWidget(db_)
        self.table.setCellWidget(i, 4, w)
        self.table.setRowHeight(i, 44 if "\n" in zeit else 36)

    def _row(self, rid):
        return next((r for r in self.db.rows("termine") if r["id"] == rid), None)

    # ---------- Aktionen ----------
    def _double(self, row, _col):
        it = self.table.item(row, 1)
        if it is not None:
            self.edit(it.data(QtCore.Qt.UserRole))

    def sync_now(self):
        if self.db.on_change is not None:
            self.status.setText("Synchronisiere …")
            self.db.on_change()
        else:
            self.status.setText("Sync ist in diesem Fenster nicht verfügbar.")

    def remove(self, rid):
        r = self._row(rid)
        if r is None:
            return
        series = (r.get("repeate") or "no") != "no" or bool(r.get("recurrence"))
        msg = f"'{r['name']}' wirklich löschen?" + ("\nDas löscht die ganze Serie." if series else "")
        if QtWidgets.QMessageBox.question(self, "Löschen", msg) != QtWidgets.QMessageBox.Yes:
            return
        self.db.delete_termin(rid)
        self.status.setText(f"'{r['name']}' gelöscht – wird mit Google abgeglichen …"
                            if self.db.google_active() else f"'{r['name']}' gelöscht.")
        self.reload()

    def edit(self, rid):
        values = self._row(rid) if rid else {}
        res = self.form(values or {})
        if res is None:
            return
        if values:
            res["id"] = values["id"]
        self.db.save_termin(res)
        self.status.setText(f"'{res['name']}' gespeichert – wird mit Google abgeglichen …"
                            if self.db.google_active() else f"'{res['name']}' gespeichert.")
        self.reload()

    def form(self, v):
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Termin bearbeiten" if v else "Neuer Termin")
        dlg.setWindowFlags(dlg.windowFlags() | QtCore.Qt.WindowStaysOnTopHint)
        dlg.setStyleSheet(STYLE)
        dlg.setMinimumWidth(400)
        f = QtWidgets.QFormLayout(dlg)
        f.setContentsMargins(18, 16, 18, 14)
        f.setSpacing(10)
        name = QtWidgets.QLineEdit(v.get("name", ""))
        name.setPlaceholderText("Titel")
        datum = QtWidgets.QDateEdit(calendarPopup=True)
        datum.setDisplayFormat("dddd, dd.MM.yyyy")
        d0 = QtCore.QDate.fromString(v.get("datum") or "", "yyyy-MM-dd")
        datum.setDate(d0 if d0.isValid() else QtCore.QDate.currentDate())
        allday = QtWidgets.QCheckBox("Ganztägig")
        von, bis = QtWidgets.QTimeEdit(), QtWidgets.QTimeEdit()
        for w in (von, bis):
            w.setDisplayFormat("HH:mm")
        has_time = bool(v.get("uhrzeitstart"))
        t0 = QtCore.QTime.fromString((v.get("uhrzeitstart") or "09:00")[:5], "HH:mm")
        von.setTime(t0 if t0.isValid() else QtCore.QTime(9, 0))
        t1 = QtCore.QTime.fromString((v.get("uhrzeitende") or "")[:5], "HH:mm")
        bis.setTime(t1 if t1.isValid() else von.time().addSecs(3600))
        allday.setChecked(not has_time and bool(v))
        times = QtWidgets.QHBoxLayout()
        times.addWidget(von)
        times.addWidget(QtWidgets.QLabel("bis"))
        times.addWidget(bis)

        def toggle():
            von.setEnabled(not allday.isChecked())
            bis.setEnabled(not allday.isChecked())
        allday.toggled.connect(toggle)
        toggle()
        ort = QtWidgets.QLineEdit(v.get("ort") or "")
        ort.setPlaceholderText("Ort (optional)")
        rep = QtWidgets.QComboBox()
        for key, text in REPEAT_CHOICES:
            rep.addItem(text, key)
        rep.setCurrentIndex(max(0, [k for k, _ in REPEAT_CHOICES].index(v.get("repeate") or "no")
                                if (v.get("repeate") or "no") in dict(REPEAT_CHOICES) else 0))
        f.addRow("Titel:", name)
        f.addRow("Datum:", datum)
        f.addRow("", allday)
        f.addRow("Uhrzeit:", times)
        f.addRow("Ort:", ort)
        f.addRow("Wiederholen:", rep)
        if v.get("recurrence") and recur.describe(v["recurrence"]) != recur.describe("", v.get("repeate")):
            note = QtWidgets.QLabel(f"Google-Regel: {recur.describe(v['recurrence'])} (bleibt erhalten, "
                                    "solange du die Auswahl nicht änderst)")
            note.setObjectName("sub")
            note.setWordWrap(True)
            f.addRow("", note)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        f.addRow(bb)
        while dlg.exec_() == QtWidgets.QDialog.Accepted:
            if not name.text().strip():
                QtWidgets.QMessageBox.warning(dlg, "Fehler", "Bitte einen Titel eingeben.")
                continue
            if not allday.isChecked() and bis.time() <= von.time():
                QtWidgets.QMessageBox.warning(dlg, "Fehler", "Das Ende muss nach dem Beginn liegen.")
                continue
            return {
                "name": name.text().strip(), "datum": datum.date().toString("yyyy-MM-dd"),
                "uhrzeitstart": "" if allday.isChecked() else von.time().toString("HH:mm") + ":00",
                "uhrzeitende": "" if allday.isChecked() else bis.time().toString("HH:mm") + ":00",
                "ort": ort.text().strip(), "repeate": rep.currentData(),
            }
        return None

    def closeEvent(self, e):
        self.timer.stop()
        super().closeEvent(e)
