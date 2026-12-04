# Desktop Pet 2.0

Aufgeteilte, erweiterte Version deines Desktop Pets. Alle alten Funktionen sind drin
(Laufen, Stay, Go Home, Clone, Timer, Wecker, Termine/To-Do/Websites, Offline-SQLite +
Supabase-Sync, Sprache, Wake-Word), dazu vieles Neue.

## Installieren / Umziehen
1. Alten `Source`-Ordner sichern, den Inhalt dieses ZIPs hineinkopieren (`main.py`, `petapp/`, `start_pet.sh`).
2. Sprites (`blue_black_boy/`) und das Vosk-Modell (`vosk-model-small-de-0.15/`) bleiben dort, wo sie waren
   (neben `Source`). Anderer Ort: Einstellungen → Allgemein / Wake-Word.
3. `pip install -r requirements.txt` (im venv).
4. Start: `./start_pet.sh` (oder `python3 main.py`). Mit `--settings` öffnet sich sofort der Einstellungsdialog.

**Zugangsdaten:** Liegt noch eine alte `saveconfig.py` neben `main.py`, werden die Supabase-Daten beim
ersten Start in `~/.config/desktoppet/settings.json` übernommen (Rechte 600). Danach kannst du
`saveconfig.py` löschen – das Passwort steht nirgends mehr im Code.
Die bestehende SQLite-Datenbank wird automatisch weiterverwendet (`Pet/Desktop_pet.db`).

## Einstellungen
Rechtsklick aufs Pet → **⚙ Einstellungen …** oder Tray-Icon. Tabs:
Allgemein (Namen, Größe, Farbe, Autostart) · Sprache (Text+Sprache / nur Text / aus, Stimme, Tempo,
Tonhöhe, Lautstärke) · Verhalten (Tempo, Bildschirmwechsel, Springen, Stolpern, Umziehen, Nickerchen,
werfbar) · Plaudern (Uhrzeit, Witze, Fun-Facts, Pausen-Erinnerung, Häufigkeit) · Freunde & Tiere
(Katze, Hund, 0–4 Freunde, Fangen, Fußball, Unterhaltungen, Häufigkeit) · Sync & Daten · Wake-Word.
Alles wird sofort übernommen. **Autostart ist jetzt aus** und lässt sich dort an-/ausschalten.
Im Menü und Tray gibt es außerdem „Stumm“.

## Neu
- Mehrere Bildschirme: Das Pet bleibt immer am Boden. Bei Höhenunterschieden springt es hinauf,
  hüpft hinunter oder fällt (mit Spruch, hartes Aufkommen = kurz benommen).
- Stolpern, Hüpfer, Hinsetzen, Nickerchen nachts; Mit der Maus hochheben und **werfen**.
- Zieht sich von selbst um (Farbwechsel, ohne Hut). Die Hauptfigur bleibt immer der Junge.
- Spricht von selbst: Uhrzeit, Witze, Fun-Facts, Pausen, Tagesspruch, Kommentare zu Sprüngen/Stürzen.
- Hund (deine Bilder: folgt dir, rennt, sitzt, bellt) und Katze (gezeichnet, streunt, schläft).
- Freunde sind standardmäßig Mädchen (gezeichnet, eigene Haar-/Kleidfarben); in den Einstellungen
  (Freunde & Tiere → „Freunde sind“) auch Jungs oder gemischt. Sie spielen Fangen, Fußball, unterhalten sich.
  Manuell: Rechtsklick → Spielen.
- Termine: tägliche/wöchentliche/monatliche/jährliche Wiederholung wird korrekt erkannt.
  Termin-/To-Do-/Website-Fenster mit Bearbeiten (Doppelklick) und Status-Feld; To-Dos im Menü abhaken.
- Sync läuft im Hintergrund (kein Einfrieren mehr) und gleicht in beide Richtungen ab.
- Wake-Word hört nicht mehr auf die eigene Stimme.

## Aufbau
```
main.py              Einstiegspunkt
petapp/app.py        Verdrahtung, Tray, Sync-Thread, Freunde/Tiere verwalten
petapp/settings.py   Einstellungen + Schema (der Dialog entsteht daraus)
petapp/stage.py      Bildschirme + gemeinsamer 30-fps-Takt
petapp/world.py      Böden/Stufen (ohne Qt)
petapp/entity.py     Physik, Springen, Fallen, Sprechblasen
petapp/character.py  Sprite-Figuren (Outfits, Wandern, Stolpern, Ziehen/Werfen)
petapp/pet.py        Haupt-Pet: Menü, Timer, Wecker, Heimweg
petapp/animals.py    Hund (Bilder aus petapp/assets/dog) & Katze (gezeichnet)
petapp/girl.py       Mädchen-Figur (Pixel-Raster)
petapp/social.py     Unterhaltung, Fangen, Fußball      petapp/ball.py
petapp/chatter.py    Selbstgespräche                    petapp/phrases.py  alle Sprüche
petapp/briefing.py   Begrüßung/Termine/To-Dos beim Start
petapp/db.py         SQLite + Supabase                  petapp/speech.py   edge-tts
petapp/wakeword.py   Vosk                               petapp/autostart.py
petapp/ui/           Sprechblase, Einstellungen, Verwaltungsfenster
```
Neue Sprüche: einfach in `petapp/phrases.py` ergänzen.
