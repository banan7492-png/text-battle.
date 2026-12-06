"""Де програма тримає свої файли: у системній папці для даних додатків."""
import os
import sys
from pathlib import Path

APP_NAME = "TextBattle"


def app_dir() -> Path:
    """
    Windows: %LOCALAPPDATA%/TextBattle
    macOS:   ~/Library/Application Support/TextBattle
    Linux:   $XDG_DATA_HOME/TextBattle або ~/.local/share/TextBattle

    Змінна середовища TEXTBATTLE_HOME перекриває все це (зручно для тестів).
    """
    custom = os.environ.get("TEXTBATTLE_HOME")
    if custom:
        return Path(custom)

    home = Path.home()
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = home / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
    return base / APP_NAME


def resource_path(*parts) -> Path:
    """
    Файли, що йдуть разом із грою (наприклад data/characters.json).

    Зі сирців це папка проєкту. У зібраному через PyInstaller додатку
    ресурси розпаковуються в sys._MEIPASS (або лежать поруч із exe).
    """
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", None) or Path(sys.executable).parent)
    else:
        base = Path(__file__).resolve().parent.parent
    return base.joinpath(*parts)
