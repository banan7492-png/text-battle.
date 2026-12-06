"""Збірка гри в готові до запуску файли (PyInstaller).

    pip install -r requirements-build.txt
    python build.py

Результат у папці dist/:
    TextBattle/       графічна версія (TextBattle.exe)
    TextBattleCLI/    консольна версія (TextBattleCLI.exe)
    *.zip             ті самі папки в архівах, їх можна роздавати користувачам

Збирати треба на тій системі, для якої потрібен результат:
exe з Windows не запуститься на Linux і навпаки.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
BUILD = ROOT / "build"

# (назва, головний скрипт, без консольного вікна?)
TARGETS = [
    ("TextBattle", "run_gui.py", True),
    ("TextBattleCLI", "cli.py", False),
]

# PyInstaller розділяє "звідки" і "куди" тим самим символом, що й PATH
CHARACTERS = f"{ROOT / 'data' / 'characters.json'}{os.pathsep}data"


def check_pyinstaller():
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        sys.exit("Немає PyInstaller. Виконайте: pip install -r requirements-build.txt")


def build(name, script, windowed):
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onedir",
        "--name", name,
        "--distpath", str(DIST),
        "--workpath", str(BUILD),
        "--specpath", str(BUILD),
        "--add-data", CHARACTERS,
    ]
    if windowed:
        cmd.append("--windowed")
    cmd.append(str(ROOT / script))

    print(f"\n=== {name} ===")
    subprocess.run(cmd, check=True)


def exe_path(name):
    suffix = ".exe" if sys.platform == "win32" else ""
    return DIST / name / (name + suffix)


def smoke_test():
    """Запускає зібрану консольну версію й одразу виходить з меню (команда 0)."""
    exe = exe_path("TextBattleCLI")
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, TEXTBATTLE_HOME=tmp)
        result = subprocess.run([exe], input="0\n", text=True, encoding="utf-8",
                                capture_output=True, timeout=60, env=env)
    if result.returncode != 0:
        print(result.stdout, result.stderr)
        sys.exit("Зібрана консольна версія не запустилася")
    print("Перевірка запуску: ок")


def pack():
    system = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    for name, _, _ in TARGETS:
        archive = shutil.make_archive(str(DIST / f"{name}-{system}"), "zip", DIST, name)
        print("Архів:", archive)


def main():
    check_pyinstaller()
    shutil.rmtree(DIST, ignore_errors=True)
    for name, script, windowed in TARGETS:
        build(name, script, windowed)
    smoke_test()
    pack()
    print("\nГотово, дивіться папку dist/")


if __name__ == "__main__":
    main()
