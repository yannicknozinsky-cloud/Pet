"""Wake-Word-Erkennung (Vosk). Lädt das Modell im Hintergrund, ignoriert die eigene Stimme."""
import difflib
import json
import queue
import threading
import time


def matches(text, keywords, threshold=0.75):
    """Treffer, wenn ein Schlüsselwort enthalten ist oder ein Wort ihm sehr ähnlich klingt."""
    if not text:
        return False
    words = text.split()
    for kw in keywords:
        if kw in text:
            return True
        if " " not in kw:
            for w in words:
                if difflib.SequenceMatcher(None, w, kw).ratio() >= threshold:
                    return True
    return False


class WakeWordDetector:
    def __init__(self, model_path, keywords, speaker=None, cooldown=2.5):
        self.model_path = str(model_path)
        self.keywords = [k.strip().lower() for k in keywords if k.strip()]
        self.speaker = speaker
        self.cooldown = cooldown
        self.callback = None
        self.running = False
        self.thread = None

    def start(self, callback):
        if self.running or not self.keywords:
            return
        self.callback = callback
        self.running = True
        self.thread = threading.Thread(target=self._listen, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False

    def _listen(self):
        try:
            import sounddevice as sd
            import vosk
            vosk.SetLogLevel(-1)
            rec = vosk.KaldiRecognizer(vosk.Model(self.model_path), 16000)
        except Exception as e:
            print(f"[Wake-Word] nicht verfügbar: {e}")
            self.running = False
            return

        q = queue.Queue()

        def on_audio(indata, frames, t, status):
            q.put(bytes(indata))

        last = 0.0
        try:
            with sd.RawInputStream(samplerate=16000, blocksize=4000, dtype="int16",
                                   channels=1, callback=on_audio):
                while self.running:
                    try:
                        data = q.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    if self.speaker is not None and self.speaker.busy:
                        rec.Reset()  # eigene Stimme nicht auswerten
                        continue
                    if rec.AcceptWaveform(data):
                        text = json.loads(rec.Result()).get("text", "").lower()
                    else:
                        text = json.loads(rec.PartialResult()).get("partial", "").lower()
                    if matches(text, self.keywords):
                        rec.Reset()
                        now = time.time()
                        if now - last >= self.cooldown:
                            last = now
                            self.callback()
        except Exception as e:
            print(f"[Wake-Word] Audio-Fehler: {e}")
            self.running = False
