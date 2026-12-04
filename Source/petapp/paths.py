"""Pfade: Config, Daten, Sprites, Datenbank, Vosk-Modell."""
import os
from pathlib import Path

APP = "desktoppet"
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / APP
DATA_DIR = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / APP
PROJECT_DIR = Path(__file__).resolve().parent.parent

SPRITE_DIRNAME = "blue_black_boy"
VOSK_DIRNAME = "vosk-model-small-de-0.15"

# Orte, an denen die alte Datenbank liegen konnte (wird weiter benutzt, falls vorhanden)
LEGACY_DBS = [
    Path.home() / "Projects/DesktopPet/Pet/Desktop_pet.db",
    Path.home() / "Projekts/Desktop_Pet/Desktop_pet.db",
]


def find_db(configured=""):
    if configured:
        return Path(configured).expanduser()
    for p in LEGACY_DBS:
        if p.exists():
            return p
    return DATA_DIR / "Desktop_pet.db"


def find_sprite_dir(configured=""):
    cands = []
    if configured:
        cands.append(Path(configured).expanduser())
    cands += [
        PROJECT_DIR / SPRITE_DIRNAME,
        PROJECT_DIR.parent / SPRITE_DIRNAME,
        Path.home() / "Projects/DesktopPet/Pet" / SPRITE_DIRNAME,
    ]
    for c in cands:
        if c.is_dir():
            return c
    return cands[0]


def find_vosk_model(configured=""):
    cands = []
    if configured:
        cands.append(Path(configured).expanduser())
    cands += [PROJECT_DIR / VOSK_DIRNAME, PROJECT_DIR.parent / VOSK_DIRNAME]
    for c in cands:
        if c.is_dir():
            return c
    return None
