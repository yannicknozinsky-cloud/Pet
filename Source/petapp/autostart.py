"""Autostart per ~/.config/autostart/desktoppet.desktop (ein/aus über die Einstellungen)."""
import sys
from pathlib import Path

from .paths import PROJECT_DIR

AUTOSTART_FILE = Path.home() / ".config" / "autostart" / "desktoppet.desktop"


def is_enabled():
    return AUTOSTART_FILE.exists()


def set_enabled(enabled):
    if not enabled:
        try:
            AUTOSTART_FILE.unlink()
        except FileNotFoundError:
            pass
        return
    AUTOSTART_FILE.parent.mkdir(parents=True, exist_ok=True)
    main = PROJECT_DIR / "main.py"
    AUTOSTART_FILE.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Desktop Pet\n"
        f'Exec="{sys.executable}" "{main}"\n'
        f"Path={PROJECT_DIR}\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
        "X-GNOME-Autostart-Delay=3\n",
        encoding="utf-8",
    )
