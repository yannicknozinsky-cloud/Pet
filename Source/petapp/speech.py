"""Sprachausgabe (edge-tts) in eigenem Thread. Fehlende Pakete führen nie zum Absturz."""
import asyncio
import io
import queue
import threading


class Speaker(threading.Thread):
    def __init__(self, settings):
        super().__init__(daemon=True)
        self.s = settings
        self.q = queue.Queue()
        self.running = True
        self._playing = False
        self._warned = False
        self.start()

    @property
    def busy(self):
        return self._playing or not self.q.empty()

    def speak(self, text):
        if self.s.speech.mode == "voice" and text.strip():
            self.q.put(text)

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

    def stop(self):
        self.running = False

    def run(self):
        while self.running:
            try:
                text = self.q.get(timeout=0.2)
            except queue.Empty:
                continue
            if self.s.speech.mode != "voice":
                continue
            self._playing = True
            try:
                asyncio.run(self._say(text))
            except Exception as e:
                if not self._warned:
                    print(f"[Sprache] nicht verfügbar: {e}")
                    self._warned = True
            finally:
                self._playing = False

    async def _say(self, text):
        import edge_tts
        import sounddevice as sd
        import soundfile as sf

        sp = self.s.speech
        rate, pitch = float(sp.rate), float(sp.pitch)
        try:
            import pyrubberband as pyrb
        except Exception:
            pyrb = None

        kwargs = {}
        if pyrb is None:  # Fallback: Prosodie direkt über edge-tts
            kwargs = {"rate": f"{int(round((rate - 1) * 100)):+d}%", "pitch": f"{int(pitch * 6):+d}Hz"}
        comm = edge_tts.Communicate(text, sp.voice, **kwargs)
        data = bytearray()
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                data.extend(chunk["data"])
        audio, sr = sf.read(io.BytesIO(bytes(data)), dtype="float32")
        if pyrb is not None:
            if pitch:
                audio = pyrb.pitch_shift(audio, sr, n_steps=pitch)
            if rate != 1.0:
                audio = pyrb.time_stretch(audio, sr, rate)
        audio = audio * float(sp.volume)
        if self.s.speech.mode != "voice":
            return
        sd.play(audio, sr)
        sd.wait()
