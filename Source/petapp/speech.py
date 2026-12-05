"""Sprachausgabe (edge-tts) in eigenem Thread. Fehlende Pakete führen nie zum Absturz.

Neu: Die Stimme wird schon beim Planen der Sprechblase erzeugt (prefetch). Die Blase erscheint erst,
wenn der Ton fertig ist (`Job.ready`) – dann starten Blase und Ton gleichzeitig.
Spielt sounddevice nicht, wird auf mpv/ffplay/mpg123/paplay... ausgewichen. Fehler werden angezeigt.
"""
import asyncio
import io
import os
import queue
import shutil
import subprocess
import tempfile
import threading


class Job:
    """Ein Sprechauftrag: wird im Hintergrund erzeugt, `ready` = fertig (auch bei Fehler)."""

    def __init__(self, text):
        self.text = text
        self.event = threading.Event()
        self.audio = None      # (numpy-Array, Samplerate)
        self.mp3 = None        # Rohdaten für externe Player
        self.error = None

    @property
    def ready(self):
        return self.event.is_set()


class Speaker(threading.Thread):
    PLAYERS = [
        ("mpv", ["--no-video", "--really-quiet"]),
        ("ffplay", ["-nodisp", "-autoexit", "-loglevel", "quiet"]),
        ("mpg123", ["-q"]),
        ("cvlc", ["--play-and-exit", "--quiet"]),
    ]

    def __init__(self, settings):
        super().__init__(daemon=True)
        self.s = settings
        self.q = queue.Queue()
        self.running = True
        self._playing = False
        self._last_error = None
        self._proc = None
        self.start()

    # ---------- Schnittstelle ----------
    @property
    def busy(self):
        return self._playing or not self.q.empty()

    def prefetch(self, text):
        """Startet die Erzeugung sofort und liefert einen Job (oder None, wenn nicht gesprochen wird)."""
        if self.s.speech.mode != "voice" or not text or not text.strip():
            return None
        job = Job(text.strip())
        threading.Thread(target=self._synth, args=(job,), daemon=True).start()
        return job

    def speak(self, text_or_job):
        """Text oder bereits vorbereiteten Job in die Abspiel-Warteschlange legen."""
        job = text_or_job if isinstance(text_or_job, Job) else self.prefetch(text_or_job)
        if job is not None and self.s.speech.mode == "voice":
            self.q.put(job)

    def clear(self):
        while not self.q.empty():
            try:
                self.q.get_nowait()
            except queue.Empty:
                break
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass
        if self._proc is not None:
            try:
                self._proc.terminate()
            except Exception:
                pass

    def stop(self):
        self.running = False
        self.clear()

    def _warn(self, msg):
        if msg != self._last_error:          # gleiche Meldung nicht dauernd wiederholen
            print(f"[Sprache] {msg}")
            self._last_error = msg

    # ---------- Erzeugen ----------
    def _synth(self, job):
        try:
            job.mp3 = asyncio.run(self._download(job.text))
            job.audio = self._decode(job.mp3)
        except Exception as e:
            job.error = e
            if job.mp3 is None:
                self._warn(f"edge-tts fehlgeschlagen (Internet? Paket 'edge-tts'?): {e}")
        finally:
            job.event.set()

    async def _download(self, text):
        import edge_tts
        sp = self.s.speech
        rate, pitch = float(sp.rate), float(sp.pitch)
        kwargs = {}
        if not self._have_rubberband():     # ohne rubberband: Tempo/Tonhöhe direkt über edge-tts
            kwargs = {"rate": f"{int(round((rate - 1) * 100)):+d}%", "pitch": f"{int(pitch * 6):+d}Hz"}
        data = bytearray()
        async for chunk in edge_tts.Communicate(text, sp.voice, **kwargs).stream():
            if chunk["type"] == "audio":
                data.extend(chunk["data"])
        if not data:
            raise RuntimeError("keine Audiodaten erhalten (Stimme korrekt? Internet?)")
        return bytes(data)

    @staticmethod
    def _have_rubberband():
        if shutil.which("rubberband") is None:
            return False
        try:
            import pyrubberband  # noqa: F401
            return True
        except Exception:
            return False

    def _decode(self, mp3):
        """mp3 -> numpy. Gibt None zurück, wenn soundfile/sounddevice fehlen (dann externer Player)."""
        try:
            import soundfile as sf
            audio, sr = sf.read(io.BytesIO(mp3), dtype="float32")
        except Exception as e:
            self._warn(f"soundfile kann mp3 nicht lesen ({e}) – versuche externen Player")
            return None
        sp = self.s.speech
        rate, pitch = float(sp.rate), float(sp.pitch)
        if self._have_rubberband():
            try:
                import pyrubberband as pyrb
                if pitch:
                    audio = pyrb.pitch_shift(audio, sr, n_steps=pitch)
                if rate != 1.0:
                    audio = pyrb.time_stretch(audio, sr, rate)
            except Exception as e:
                self._warn(f"pyrubberband fehlgeschlagen ({e}) – spiele unverändert ab")
        return audio * float(sp.volume), sr

    # ---------- Abspielen ----------
    def run(self):
        while self.running:
            try:
                job = self.q.get(timeout=0.2)
            except queue.Empty:
                continue
            if self.s.speech.mode != "voice":
                continue
            self._playing = True
            try:
                job.event.wait(20)
                if job.mp3 is None:
                    continue
                self._play(job)
            except Exception as e:
                self._warn(f"Abspielen fehlgeschlagen: {e}")
            finally:
                self._playing = False

    def _play(self, job):
        if job.audio is not None:
            try:
                import sounddevice as sd
                audio, sr = job.audio
                sd.play(audio, sr)
                sd.wait()
                return
            except Exception as e:
                self._warn(f"sounddevice nicht nutzbar ({e}) – versuche externen Player")
        self._play_external(job.mp3)

    def _play_external(self, mp3):
        for name, args in self.PLAYERS:
            exe = shutil.which(name)
            if not exe:
                continue
            fd, path = tempfile.mkstemp(suffix=".mp3")
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(mp3)
                self._proc = subprocess.Popen([exe, *args, path], stdout=subprocess.DEVNULL,
                                              stderr=subprocess.DEVNULL)
                self._proc.wait()
                return
            finally:
                self._proc = None
                try:
                    os.unlink(path)
                except OSError:
                    pass
        self._warn("Kein Abspielweg gefunden: installiere 'sounddevice'+'soundfile' (pip) und "
                   "libportaudio2, oder einen Player wie mpv/ffmpeg/mpg123.")


def diagnose(settings):
    """`python3 main.py --speech-test`: prüft jede Stufe der Sprachausgabe und spricht einen Satz."""
    import importlib
    print("== Sprach-Diagnose ==")
    for mod in ("edge_tts", "sounddevice", "soundfile", "pyrubberband"):
        try:
            importlib.import_module(mod)
            print(f"  Paket {mod}: ok")
        except Exception as e:
            print(f"  Paket {mod}: FEHLT/Fehler ({e})")
    print("  rubberband-Programm:", "ok" if shutil.which("rubberband") else "fehlt (optional)")
    print("  externe Player:", [n for n, _ in Speaker.PLAYERS if shutil.which(n)] or "keine")
    try:
        import sounddevice as sd
        print("  Ausgabegeräte:", [d["name"] for d in sd.query_devices() if d["max_output_channels"] > 0][:6])
    except Exception as e:
        print("  Ausgabegeräte: nicht abfragbar:", e)
    settings.speech.mode = "voice"
    sp = Speaker(settings)
    job = sp.prefetch("Hallo, ich bin Taro. Hörst du mich?")
    job.event.wait(20)
    print("  Erzeugen:", "ok" if job.mp3 else f"FEHLER ({job.error})")
    print("  Dekodieren:", "ok" if job.audio is not None else "über externen Player")
    sp.speak(job)
    import time
    time.sleep(0.5)
    while sp.busy:
        time.sleep(0.2)
    print("== fertig (Fehler stehen oben als [Sprache] …) ==")
