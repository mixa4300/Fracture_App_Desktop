# Сборка Fracture Desktop на Windows

## 1. Что скачать (один раз)

| Что | Где | Зачем |
|---|---|---|
| Python 3.12 (64-bit) | https://www.python.org/downloads/ — файл `python-3.12.x-amd64.exe` | запускать и собирать приложение |
| PyInstaller | ставится командой ниже, отдельно не качать | упаковка в `.exe` |
| PySide6, requests | ставятся командой ниже | интерфейс и HTTP-клиент |

Ничего else не нужно: Visual Studio / C++ не требуется (PySide6 — готовые wheels),
приложение работает без GPU и не качает модели.

## 2. Установка Python

1. Откройте скачанный `python-3.12.x-amd64.exe`.
2. На первом экране отметьте **☑ Add python.exe to PATH**, затем **Install Now**.
3. Проверка: откройте **CMD** (`Win+R` → `cmd` → Enter) и введите:
   ```
   python --version
   pip --version
   ```
   Должно показаться `Python 3.12.x` и версия pip.

## 3. Что открыть и куда положить файлы

1. Скачайте/скопируйте папку проекта `fracture_desktop` (вся целиком) на диск,
   например `C:\FractureDesktop\`. В ней должны быть `app.py`, `client.py`,
   `config.py`, `credentials.py`, `calculator.py`, `requirements.txt`,
   `build.py`.
2. Откройте **CMD** и перейдите в папку:
   ```
   cd /d C:\FractureDesktop
   ```

## 4. Первый запуск (проверка, без сборки)

```
pip install -r requirements.txt
python app.py
```

Должно открыться окно «Вход — Fracture Desktop». Введите логин/пароль от сайта
hv-k1c.art — приложение само получит API-ключ. Если окно открылось — можно собирать.

## 5. Сборка .exe (Python-скрипт, для PyCharm)

1. Откройте папку `fracture_desktop` в PyCharm как проект
   (File → Open, выбрать папку).
2. Настройте интерпретатор: Settings → Project → Python Interpreter →
   выбрать Python 3.12 (или создать venv на нём).
3. Запустите `build.py` (правый клик по файлу → Run `build.py`).

Скрипт сам установит зависимости и PyInstaller и соберёт
`dist\FractureDesktop.exe` (один файл, `--windowed` — без консоли).
Готовый exe можно запускать с любого файлового хранилища/флешки — рядом
ничего не нужно.

Эквивалент из CMD: `python build.py`.

## 6. Если что-то пошло не так

- `DLL load failed while importing QtCore: Не найден указанный модуль` —
  не установлен Microsoft Visual C++ Redistributable 2015–2022 (x64):
  скачайте https://aka.ms/vc14/vc_redist.x64.exe, установите от администратора
  и запустите `build.py` заново. Если не помогло — свежий venv на чистом
  Python с python.org (не conda): `python -m venv .venv`, затем
  `.venv\Scripts\python.exe build.py`.
- `No matching distribution found for PySide6-Essentials==6.8.1` — текущий
  `python` моложе 3.13 (например, Python Manager по умолчанию ставит 3.15).
  Установите Python 3.12 и собирайте именно им:
  ```
  $env:PYLAUNCHER_ALLOW_INSTALL='1'
  py -3.12 --version          # первый запуск скачает 3.12 через Python Manager
  py -0                      # список установленных версий (не "py list")
  py -3.12 -m venv .venv     # venv только на 3.12
  .\.venv\Scripts\python.exe HV_K1C_2\fracture_desktop\build.py
  ```
  Активация venv не нужна (вызов `.\.venv\Scripts\python.exe` напрямую);
  если хочется активировать — `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
- `python не является внутренней командой` — Python не добавлен в PATH:
  переустановите с галочкой «Add python.exe to PATH» (или используйте
  `py -3.12 app.py`).
- `ModuleNotFoundError: PySide6` — не выполнена `pip install -r requirements.txt`.
- `pip install` падает с ошибкой сети — повторите, либо запустите CMD
  «от администратора» и повторите установку.
- Окно не открывается, но CMD показывает ошибки — пришлите текст ошибки
  целиком (он нужен для диагностики).
