"""Hauptprogramm: verdrahtet Einstellungen, Datenbank, Sprache, Pet, Freunde und Tray-Icon."""
import random
import sys

from PyQt5 import QtCore, QtGui, QtWidgets

from . import autostart, briefing, phrases
from .animals import Animal, scale_size
from .character import COLOURS, Friend
from .chatter import Chatter
from .db import Database
from .paths import CONFIG_DIR, find_vosk_model
from .pet import Pet
from .settings import Settings
from .social import Social
from .speech import Speaker
from .stage import Stage
from .ui.settings_dialog import SettingsDialog
from .wakeword import WakeWordDetector


class SyncWorker(QtCore.QThread):
    done = QtCore.pyqtSignal(bool, str)

    def __init__(self, db):
        super().__init__()
        self.db = db

    def run(self):
        try:
            ok, msg = self.db.sync_all()
        except Exception as e:  # nie den Thread mit Exception beenden
            ok, msg = False, str(e)
        self.done.emit(ok, msg)


class PetApp(QtCore.QObject):
    wake_signal = QtCore.pyqtSignal()

    def __init__(self, argv):
        super().__init__()
        self.qt = QtWidgets.QApplication(argv)
        self.qt.setQuitOnLastWindowClosed(False)
        self.qt.setApplicationName("Desktop Pet")
        self.first_run = not Settings.FILE.exists()
        self.settings = Settings.load()
        self.settings.general.autostart = autostart.is_enabled()
        if self.first_run:
            self.settings.save()
        self.no_sync = "--no-sync" in argv
        self.db = Database(self.settings)
        self.stage = Stage(self.settings)
        self.speaker = Speaker(self.settings)
        self.stage.speaker = self.speaker
        self.social = Social(self.stage)
        self.stage.social = self.social
        self.animals, self.friends, self.clones = {}, [], []
        self.detector = None
        self.sync_worker = None
        self.settings_dlg = None
        self.wake_signal.connect(self.on_wake)

        self.pet = Pet(self.stage, self)
        self.stage.pet = self.pet
        self.stage.add(self.pet)
        self.pet.place_on_floor(self.stage.world.home_cx(self.pet.size_px))
        self.pet.show()
        self.chatter = Chatter(self.stage)
        self.apply_companions()
        self.social.schedule()
        self.make_tray()
        QtCore.QTimer.singleShot(1500, self.startup)
        if "--settings" in argv:
            QtCore.QTimer.singleShot(500, self.open_settings)

    # ---------- Start ----------
    def startup(self):
        if self.settings.sync.enabled and self.settings.sync.on_start and not self.no_sync \
                and self.settings.sync.host:
            self.pet.say("Synchronisiere …", spoken="", now=True, colour="#d62828")
            self.run_sync(then=self.run_briefing)
        else:
            self.run_briefing(False)

    def run_briefing(self, synced):
        if self.settings.briefing.on_start:
            for html, spoken in briefing.build(self.db, self.settings, synced=synced):
                self.pet.say(html, spoken=spoken, html=True)
        if self.first_run:
            self.pet.say("Tipp: Rechtsklick auf mich → Einstellungen. Dort kannst du alles anpassen.")
        QtCore.QTimer.singleShot(1000, self.start_wakeword)

    # ---------- Sync ----------
    def run_sync(self, manual=False, then=None):
        if self.sync_worker is not None and self.sync_worker.isRunning():
            return
        if manual and not (self.settings.sync.enabled and self.settings.sync.host):
            self.pet.say("Sync ist nicht eingerichtet (Einstellungen → Sync & Daten).", now=True,
                         colour="#d62828")
            return
        worker = SyncWorker(self.db)
        self.sync_worker = worker

        def finished(ok, msg):
            if msg == "No Internet":
                text, col = "No Internet", "#d62828"
            elif ok:
                text, col = "Synchronised", "#2a9d3f"
            else:
                text, col = "Failed", "#d62828"
                print(f"[Sync] {msg}")
            self.pet.say(text, spoken="synchronisiert." if ok else "fehlgeschlagen.", now=True,
                         colour=col, secs=2.0)
            if then:
                then(ok)
        worker.done.connect(finished)
        worker.start()

    # ---------- Wake-Word ----------
    def start_wakeword(self):
        if self.detector is not None:
            self.detector.stop()
            self.detector = None
        w = self.settings.wakeword
        if not w.enabled:
            return
        model = find_vosk_model(w.model_path)
        if model is None:
            print("[Wake-Word] Kein Vosk-Modell gefunden (vosk-model-small-de-0.15 neben den Sprites).")
            return
        self.detector = WakeWordDetector(model, w.keywords.split(","), speaker=self.speaker)
        self.detector.start(self.wake_signal.emit)   # Signal ist thread-sicher

    def on_wake(self):
        p = self.pet
        if not p.isVisible():
            return
        if p.sleeping:
            p.wake_up(spontaneous=True)
        p.say(random.choice(["Hallo.", "Ja?", "Ich höre!", "Hier bin ich!"]), now=True)
        p.hop(620)

    # ---------- Freunde & Tiere ----------
    def _friend_kind(self, i):
        style = self.settings.companions.friend_style
        if style == "mixed":
            return "girl" if i % 2 == 0 else "boy"
        return "boy" if style == "boy" else "girl"

    def apply_companions(self):
        c, size = self.settings.companions, self.settings.general.pet_size
        for kind in ("dog", "cat"):
            on, cur = getattr(c, kind), self.animals.get(kind)
            if on and cur is None:
                a = Animal(self.stage, scale_size(kind, size), kind)
                self._enter(a)
                self.animals[kind] = a
            elif not on and cur is not None:
                self._leave(cur)
                del self.animals[kind]
        # Stil (Mädchen/Jungs/gemischt) geändert -> ab dem ersten Unterschied neu anlegen
        for i, f in enumerate(self.friends):
            if f.kind != self._friend_kind(i):
                for g in self.friends[i:]:
                    self._leave(g)
                self.friends = self.friends[:i]
                break
        want = int(c.friends)
        while len(self.friends) < want:
            i = len(self.friends)
            used = {self.pet.colour} | {f.colour for f in self.friends}
            free = [x for x in COLOURS if x not in used] or COLOURS
            f = Friend(self.stage, int(size * 0.85), random.choice(free),
                       phrases.FRIEND_NAMES[i % len(phrases.FRIEND_NAMES)],
                       kind=self._friend_kind(i))
            self._enter(f)
            self.friends.append(f)
        while len(self.friends) > want:
            self._leave(self.friends.pop())

    def _enter(self, e):
        e.drop_at(self.pet.cx + random.choice([-1, 1]) * random.uniform(100, 300))
        self.stage.add(e)
        e.show()

    def _leave(self, e):
        if self.social.game is not None and e in self.social.players:
            self.social.stop()
        e.hide_entity()
        e.close()
        self.stage.remove(e)

    def add_clone(self):
        c = Pet(self.stage, self, clone=True)
        c.set_outfit(random.choice([x for x in COLOURS if x != self.pet.colour]))
        self._enter(c)
        self.clones.append(c)

    def remove_clone(self, c):
        if c in self.clones:
            self.clones.remove(c)
        self._leave(c)

    # ---------- Einstellungen ----------
    def open_settings(self):
        if self.settings_dlg is None:
            self.settings_dlg = SettingsDialog(self.settings)
            self.settings_dlg.applied.connect(self.apply_settings)
        self.settings_dlg.load(self.settings.data)
        self.settings_dlg.show()
        self.settings_dlg.raise_()
        self.settings_dlg.activateWindow()

    def apply_settings(self):
        s, g = self.settings, self.settings.general
        autostart.set_enabled(bool(g.autostart))
        self.stage.refresh_world()
        for c in [self.pet] + self.clones:
            c.set_size(g.pet_size)
            c.setWindowTitle(g.pet_name)
            c.clear_cache()
            c.set_frame(c.FRAME_STAND)
        if g.colour in COLOURS:
            self.pet.set_outfit(g.colour)
        for f in self.friends:
            f.set_size(int(g.pet_size * 0.85))
            f.clear_cache()
        for kind, animal in self.animals.items():
            animal.set_size(scale_size(kind, g.pet_size))
        self.apply_companions()
        if s.speech.mode != "voice":
            self.speaker.clear()
        self.chatter.reschedule()
        self.social.schedule()
        self.start_wakeword()
        self.update_tray()

    def toggle_mute(self):
        sp = self.settings.speech
        sp.mode = "text" if sp.mode == "voice" else "voice"
        if sp.mode != "voice":
            self.speaker.clear()
        self.settings.save()
        self.update_tray()
        if self.settings_dlg is not None:
            self.settings_dlg.load(self.settings.data)

    # ---------- Tray ----------
    def make_tray(self):
        self.tray = None
        if not QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.pet.set_frame(self.pet.FRAME_STAND)
        pm = self.pet.pixmap()
        icon = QtGui.QIcon(pm) if pm is not None and not pm.isNull() else QtGui.QIcon()
        self.tray = QtWidgets.QSystemTrayIcon(icon, self)
        menu = QtWidgets.QMenu()
        menu.addAction("⚙ Einstellungen …", self.open_settings)
        self.mute_action = menu.addAction("Stumm (nur Text)")
        self.mute_action.setCheckable(True)
        self.mute_action.triggered.connect(self.toggle_mute)
        menu.addAction("Pet zeigen / aufwecken", self.show_pet)
        menu.addSeparator()
        menu.addAction("Beenden", self.quit)
        self.tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.setToolTip("Desktop Pet")
        self.tray.activated.connect(lambda r: self.show_pet() if r == QtWidgets.QSystemTrayIcon.DoubleClick else None)
        self.tray.show()
        self.update_tray()

    def update_tray(self):
        if self.tray is not None:
            self.mute_action.setChecked(self.settings.speech.mode != "voice")

    def show_pet(self):
        p = self.pet
        if not p.isVisible():
            p.show()
            p.drop_at(self.stage.world.home_cx(p.size_px))
        elif p.sleeping:
            p.wake_up()

    # ---------- Ende ----------
    def quit(self):
        if self.detector is not None:
            self.detector.stop()
        self.speaker.stop()
        self.settings.save()
        self.qt.quit()

    def exec(self):
        return self.qt.exec_()


def run(argv=None):
    argv = list(argv if argv is not None else sys.argv)
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    lock = QtCore.QLockFile(str(CONFIG_DIR / "pet.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        print("Desktop Pet läuft bereits.")
        return 0
    app = PetApp(argv)
    return app.exec()
