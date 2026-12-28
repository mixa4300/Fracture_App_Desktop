"""Сборка Fracture App Desktop (Windows, PyInstaller) — для PyCharm.

Запуск из PyCharm: открыть папку fracture_desktop как проект,
выбрать интерпретатор Python 3.12, запустить build.py (Run).
Скрипт сам установит зависимости и PyInstaller, затем соберёт
dist\\FractureAppDesktop.exe (--onefile --windowed).

Можно и из CMD:  python build.py
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DIST_EXE = os.path.join(HERE, "dist", "FractureAppDesktop.exe")


def run(cmd):
    print("$", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=HERE)


def run_soft(cmd):
    """Как run(), но отсутствие пакета / уже удалён — не ошибка."""
    print("$", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=HERE)


def preflight() -> None:
    """Проверка импорта Qt до сборки: если QtCore/QtWidgets не загружаются в
    этом интерпретаторе, PyInstaller соберёт битый exe — лучше упасть здесь.
    Типичная причина: conda-venv / конфликт DLL Anaconda. Лечение: свежий venv
    на чистом Python 3.11–3.12 (python -m venv .venv) и повторный запуск."""
    r = subprocess.run(
        [sys.executable, "-c",
         "import PySide6; from PySide6.QtCore import qVersion; "
         "from PySide6.QtWidgets import QApplication; "
         "print('Qt OK', PySide6.__version__, qVersion())"],
        cwd=HERE, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout); print(r.stderr)
        raise SystemExit(
            "QtCore/QtWidgets не импортируются в текущем интерпретаторе — сборка остановлена.\n"
            "Сначала установите Microsoft Visual C++ Redistributable 2015–2022 (x64):\n"
            "  https://aka.ms/vc14/vc_redist.x64.exe  (запуск от администратора, затем повторный запуск build.py)\n"
            "Если не помогло — создайте свежий venv на чистом Python 3.11–3.12 с python.org (не conda):\n"
            "  python -m venv .venv\n"
            "  .venv\\Scripts\\python.exe build.py")


def main() -> int:
    print(f"Python: {sys.executable} ({sys.version.split()[0]})")
    if sys.version_info < (3, 11) or sys.version_info >= (3, 14):
        raise SystemExit(
            f"Нужен Python 3.11–3.13 (сейчас {sys.version.split()[0]}): "
            "PySide6-Essentials==6.8.1 не ставится на Python 3.14+. "
            "Создайте venv на Python 3.12 и запускайте через него:\n"
            "  py -3.12 -m venv .venv\n"
            "  .\\.venv\\Scripts\\python.exe HV_K1C_2\\fracture_desktop\\build.py")
    run([sys.executable, "-m", "pip", "install", "--upgrade", "pip"])
    # Чистим конфликтующие мета-пакеты PySide6 6.12.x (Addons/WebEngine/Pdf),
    # чтобы в venv не смешались DLL двух версий Qt.
    run_soft([sys.executable, "-m", "pip", "uninstall", "-y",
              "pyside6", "pyside6-addons", "pyside6-pdf", "pyside6-webengine"])
    run([sys.executable, "-m", "pip", "install", "-r", os.path.join(HERE, "requirements.txt"),
         "pyinstaller"])
    preflight()
    # Anaconda-DLL, без которых в frozen exe падают _ctypes/_ssl/_hashlib:
    # PyInstaller их не резолвит сам (предупреждения "Library not found").
    # Ищем в корне базового Python (для venv на Anaconda — C:\ProgramData\anaconda3,
    # DLL лежат в Library\bin). На чистом Python с python.org их нет — пропуск.
    extra = []
    search_dirs = []
    for root in (getattr(sys, "base_prefix", sys.prefix), sys.prefix):
        search_dirs += [root, os.path.join(root, "Library", "bin")]
    for dll in ("ffi.dll", "libssl-3-x64.dll", "libcrypto-3-x64.dll",
                "liblzma.dll", "LIBBZ2.dll"):
        for d in search_dirs:
            p = os.path.join(d, dll)
            if os.path.isfile(p):
                extra += ["--add-binary", f"{p};."]
                print(f"Добавляю DLL: {p}")
                break
    run([sys.executable, "-m", "PyInstaller", "--onefile", "--windowed",
         "--name", "FractureAppDesktop", "--clean", "--noconfirm"] + extra +
        (["--icon", os.path.join(HERE, "assets", "logo.ico")]
         if os.path.isfile(os.path.join(HERE, "assets", "logo.ico")) else []) +
        (["--add-data", f"assets{os.pathsep}assets"]
         if os.path.isdir(os.path.join(HERE, "assets")) else []) +
        [os.path.join(HERE, "app.py")])
    print(f"\nГотово: {DIST_EXE} ({os.path.getsize(DIST_EXE)} байт)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
