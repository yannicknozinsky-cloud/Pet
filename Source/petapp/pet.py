"""Das Haupt-Pet (und Klone): Kontextmenü, Timer, Wecker, Heimweg, Umziehen, Nickerchen."""
import random
import subprocess
import time
import webbrowser
from datetime import datetime

from PyQt5 import QtCore, QtGui, QtWidgets

from . import phrases
from .character import COLOURS, Character
from .db import occurs_on
from .ui.bubble import Bubble
from .ui.viewers import TerminViewer, ToDoViewer, WebsiteViewer


class Pet(Character):
    def __init__(self, stage, app, clone=False):
        s = stage.settings
        colour = s.general.colour if s.general.colour in COLOURS else random.choice(COLOURS)
        super().__init__(stage, s.general.pet_size, colour, s.general.pet_name)
        self.app = app
        self.is_clone = clone
        self.is_voice = not clone
        self.sleeping = False
        self.sleep_until = 0.0
        self.next_outfit = time.monotonic() + self._outfit_delay()
        self.home_after = False
        # Timer / Wecker
        self.timer_end = None
        self.timer_running_to = False
        self.alarm_time = None
        self.alarm_fired = ""
        self.badge = Bubble(max_width=120)
        self.clock = QtCore.QTimer(self)
        self.clock.timeout.connect(self._clock_tick)
        self.clock.start(500)
        self.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_menu)
        self.setWindowTitle(self.name)

    # ---------- Verhalten ----------
    def _outfit_delay(self):
        m = max(5, self.stage.settings.behavior.outfit_minutes)
        return random.uniform(0.6, 1.4) * m * 60

    def autonomy(self, dt):
        beh = self.stage.settings.behavior
        now = time.monotonic()
        if self.sleeping:
            self.set_frame(self.FRAME_SIT)
            if now >= self.sleep_until:
                self.wake_up(spontaneous=True)
            return
        if self.mode == "walk" and self.sub != "walk":
            if beh.random_outfit and now >= self.next_outfit:
                self.next_outfit = now + self._outfit_delay()
                self.change_outfit(animated=True)
                return
            if beh.sleep_at_night and datetime.now().hour < 5 and self.idle_t < 0.2 \
                    and random.random() < 0.02 and not self.is_clone:
                self.fall_asleep(random.uniform(40, 120))
                return
        super().autonomy(dt)

    def fall_asleep(self, secs):
        self.sleeping = True
        self.sleep_until = time.monotonic() + secs
        self.say(phrases.pick("sleepy"), force=False)

    def wake_up(self, spontaneous=False):
        self.sleeping = False
        self.sub = "idle"
        self.idle_t = 1.0
        if not spontaneous:
            self.say(phrases.pick("wake"), now=True)

    def on_click(self):
        if self.sleeping:
            self.wake_up()
        super().on_click()

    def change_outfit(self, animated=True):
        """Zieht sich um: neue Farbe (kein Hut)."""
        colour = random.choice([c for c in COLOURS if c != self.colour])
        if not animated:
            self.set_outfit(colour)
            return
        self.say(phrases.pick("outfit_start"), now=True)
        self.start_seq([("5", 0.5), ("1", 0.25), ("5", 0.5), ("1", 0.25), ("5", 0.5)],
                       then=lambda: self._outfit_done(colour))

    def _outfit_done(self, colour):
        self.set_outfit(colour)
        self.say(phrases.pick("outfit_done"), now=True)
        self.hop(480)

    # ---------- Heimweg ----------
    def go_home(self):
        self.mode = "walk"
        self.task = None
        tx = self.world.home_cx(self.size_px / 2 + 2)

        def arrived():
            self.facing = -1
            self.mode = "stay"
            self.sub = "idle"
        self.goto(tx, on_done=arrived, timeout=25.0)

    def stay(self):
        self.mode = "stay"
        self.task = None
        self.sub = "idle"

    # ---------- Timer ----------
    def ask_timer(self):
        dlg = QtWidgets.QDialog()
        dlg.setWindowTitle("Timer")
        dlg.setWindowFlags(dlg.windowFlags() | QtCore.Qt.WindowStaysOnTopHint)
        lay = QtWidgets.QFormLayout(dlg)
        mins, secs = QtWidgets.QSpinBox(), QtWidgets.QSpinBox()
        mins.setRange(0, 999)
        secs.setRange(0, 59)
        mins.setValue(5)
        lay.addRow("Minuten", mins)
        lay.addRow("Sekunden", secs)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addRow(bb)
        if dlg.exec_() == QtWidgets.QDialog.Accepted:
            total = mins.value() * 60 + secs.value()
            if total > 0:
                self.timer_end = time.monotonic() + total
                self.timer_running_to = False
                self.say(f"Timer läuft: {total // 60} Minuten {total % 60} Sekunden.", now=True)

    def ask_alarm(self):
        dlg = QtWidgets.QDialog()
        dlg.setWindowTitle("Wecker stellen")
        dlg.setWindowFlags(dlg.windowFlags() | QtCore.Qt.WindowStaysOnTopHint)
        lay = QtWidgets.QFormLayout(dlg)
        te = QtWidgets.QTimeEdit(QtCore.QTime.currentTime().addSecs(3600))
        te.setDisplayFormat("HH:mm")
        lay.addRow("Uhrzeit", te)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addRow(bb)
        if dlg.exec_() == QtWidgets.QDialog.Accepted:
            self.alarm_time = te.time().toString("HH:mm")
            self.alarm_fired = ""
            self.say(f"Wecker gestellt auf {self.alarm_time} Uhr.", now=True)

    def _screen_center(self):
        scr = QtWidgets.QApplication.screenAt(QtGui.QCursor.pos()) or QtWidgets.QApplication.primaryScreen()
        g = scr.availableGeometry() if self.stage.settings.general.use_available_geometry else scr.geometry()
        return g.x() + g.width() / 2

    def _clock_tick(self):
        now = time.monotonic()
        # Timer-Anzeige über dem Pet
        if self.timer_end is not None:
            left = max(0, int(round(self.timer_end - now)))
            self.badge.set_content(f"{left // 60:02}:{left % 60:02}", colour="#d62828", bold=True, size_pt=14)
            if not self.badge.isVisible():
                self.badge.show()
            r = self.world.rect_at(self.cx, self.feet)
            self.badge.anchor(self.cx, self.py + self.size_px * 0.3, r)
            # rechtzeitig losrennen, damit er pünktlich in der Mitte ankommt
            dist = abs(self._screen_center() - self.cx)
            run = max(100.0, self.stage.settings.behavior.run_speed)
            if not self.timer_running_to and left <= dist / run + 1.0:
                self.timer_running_to = True
                self.sleeping = False
                self.start_alert("Timer abgelaufen!", "Dein Timer ist abgelaufen!")
            if left <= 0:
                self.timer_end = None
                self.timer_running_to = False
                self.badge.hide()
        # Wecker
        if self.alarm_time:
            hm = datetime.now().strftime("%H:%M")
            if hm == self.alarm_time and self.alarm_fired != hm:
                self.alarm_fired = hm
                self.alarm_time = None
                self.sleeping = False
                self.start_alert("Wecker!", f"Wecker! Es ist {hm} Uhr.")

    def start_alert(self, text, spoken):
        """Zur Bildschirmmitte rennen und viermal springen."""
        self.mode = "walk"
        run = max(100.0, self.stage.settings.behavior.run_speed)

        def arrived():
            self._alert_jumps(text, spoken, 4)
        self.goto(self._screen_center(), speed=run, on_done=arrived, timeout=15.0)

    def _alert_jumps(self, text, spoken, n):
        if n <= 0:
            self.release()
            return
        self.task = lambda dt: False
        if n == 4:
            self.say(text, spoken=spoken, now=True, force=True, secs=4.0)
        if self.state == "ground":
            self.hop(650)
        QtCore.QTimer.singleShot(650, lambda: self._alert_jumps(text, spoken, n - 1))

    # ---------- Kontextmenü ----------
    def show_menu(self, pos):
        m = QtWidgets.QMenu()
        db = self.app.db
        today = datetime.now().date()
        act = {}
        act["walk"] = m.addAction("Stop walk" if self.mode == "walk" else "Start walk")
        act["stay"] = m.addAction("Stay")
        act["home"] = m.addAction("Go Home")
        act["clone"] = m.addAction("Clone")
        act["sync"] = m.addAction("updateDBs")
        # Webseiten / Termine / To Do
        web_menu = m.addMenu("Website")
        sites = {}
        for r in db.rows("websites"):
            sites[web_menu.addAction(r["name"])] = r["url"]
        web_menu.addSeparator()
        act["edit_web"] = web_menu.addAction("Edit")
        t_menu = m.addMenu("Termine")
        for r in db.rows("termine"):
            if occurs_on(r, today):
                s, e = (r.get("uhrzeitstart") or "")[:5], (r.get("uhrzeitende") or "")[:5]
                t_menu.addAction(f"{r['name']}  {s}-{e} : {r.get('ort') or ''}").setEnabled(False)
        t_menu.addSeparator()
        act["edit_t"] = t_menu.addAction("Edit")
        td_menu = m.addMenu("To Do")
        todos = {}
        for r in db.rows("todo"):
            if r["state"] != "done":
                todos[td_menu.addAction(f"✔ {r['name']}  {r['date']}")] = r["name"]
        td_menu.addSeparator()
        act["edit_td"] = td_menu.addAction("Edit")
        m.addSeparator()
        say_menu = m.addMenu("Sag etwas")
        act["time"] = say_menu.addAction("Uhrzeit")
        act["joke"] = say_menu.addAction("Witz")
        act["fact"] = say_menu.addAction("Fun-Fact")
        act["random"] = say_menu.addAction("Irgendwas")
        play_menu = m.addMenu("Spielen")
        act["chat"] = play_menu.addAction("Unterhaltung")
        act["tag"] = play_menu.addAction("Fangen")
        act["football"] = play_menu.addAction("Fußball")
        m.addSeparator()
        act["change"] = m.addAction("Change (Umziehen)")
        act["timer"] = m.addAction("Timer")
        act["alarm"] = m.addAction("Wecker")
        mute = m.addAction("Stumm")
        mute.setCheckable(True)
        mute.setChecked(self.stage.settings.speech.mode != "voice")
        act["settings"] = m.addAction("⚙ Einstellungen …")
        m.addSeparator()
        act["sleep"] = m.addAction("Sleep")
        act["close"] = m.addAction("Close")

        chosen = m.exec_(self.mapToGlobal(pos))
        if chosen is None:
            return
        if chosen in sites:
            self.open_url(sites[chosen])
        elif chosen in todos:
            db.set_todo_state(todos[chosen], "done")
            self.say("Erledigt! Gut gemacht.", now=True)
        elif chosen is mute:
            self.app.toggle_mute()
        else:
            self.dispatch(next((k for k, v in act.items() if v is chosen), None))

    def dispatch(self, key):
        app = self.app
        if key == "walk":
            if self.mode == "walk":
                self.stay()
            else:
                self.mode, self.task = "walk", None
        elif key == "stay":
            self.stay()
        elif key == "home":
            self.go_home()
        elif key == "clone":
            app.add_clone()
        elif key == "sync":
            app.run_sync(manual=True)
        elif key == "edit_web":
            WebsiteViewer(app.db, None).exec_()
        elif key == "edit_t":
            TerminViewer(app.db, None).exec_()
        elif key == "edit_td":
            ToDoViewer(app.db, None).exec_()
        elif key == "time":
            self.say(phrases.time_phrase(datetime.now()), now=True)
        elif key == "joke":
            self.say(phrases.pick("jokes"), now=True)
        elif key == "fact":
            self.say(phrases.pick("facts"), now=True)
        elif key == "random":
            self.say(phrases.pick("random"), now=True)
        elif key in ("chat", "tag", "football"):
            self.stage.social.start(key)
        elif key == "change":
            self.change_outfit(animated=False)
        elif key == "timer":
            self.ask_timer()
        elif key == "alarm":
            self.ask_alarm()
        elif key == "settings":
            app.open_settings()
        elif key == "sleep":
            self.hide_entity()
        elif key == "close":
            if self.is_clone:
                app.remove_clone(self)
            else:
                app.quit()

    @staticmethod
    def open_url(url):
        try:
            subprocess.Popen(["firefox", "--new-tab", url])
        except FileNotFoundError:
            webbrowser.open(url)

    def closeEvent(self, e):
        self.badge.close()
        super().closeEvent(e)
