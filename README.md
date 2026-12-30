# Fracture App Desktop

**Fracture App Desktop** — Windows-клиент сервиса **hv-k1c.art**: обработка фотографий отпечатков микротвёрдости (метод Виккерса). Приложение измеряет диагонали отпечатка и длины трещин, рассчитывает твёрдость **HV** и вязкость трещиностойкость **K1c**, выгружает результаты в Excel/CSV/TXT.

> **Важно:** в приложении нет ИИ-моделей — весь анализ фотографий выполняется на стороне сервера. Приложение общается с сайтом по API.

## English

**Features**
- Upload photos (BMP/JPG/PNG, up to 10 files at a time) → server-side analysis: indentation, cracks, scale reading (OCR).
- Table: d1/d2, l1–l4, average values, HV, K1c; P and E are editable; sorting by any column.
- **Dynamic K1c columns** according to the formulas in your profile: Anstis, Niihara, Casellas, Palmqvist, Shetty, Evans–Charles, Tanaka, NMH, Lankford.
- Export: Excel (values or with formulas), CSV, TXT; file name is «session_date_Nrows».
- **Mask retouching**: color brushes, eraser, pen, hand tool, magnifier, «Recalculate (CV)», AI re-analysis, copying masks to other samples.
- **Russian/English interface** — switch instantly on the login screen and in the header.
- Auto-login via API key; the password is saved only if «Remember me» is checked.

**Getting started**
1. Register on the site **hv-k1c.art** (the «Sign up» button, confirm your email).
2. Create an **API key** in your profile.
3. Log in to the app with your **username and password** — you can enter the API key right away, or do it in the app's profile after logging in.

**Installation**
Download **FractureAppDesktop.exe** from the Releases section and run it. No installation required; Windows 10/11.

**Settings and data**
- App settings: `%APPDATA%\FractureDesktop` (`config.json`, `startup_log.txt`).
- Error log: `FractureAppDesktop_error.log` (home folder).
- The password is saved only if «Remember me» is checked (Windows Credential Manager + fallback file).

**Support:** hv_k1c@bk.ru or the feedback form on the site (Help → Report a problem).

## Русский

**Возможности**
- Загрузка фото (BMP/JPG/PNG, до 10 файлов за раз) → анализ на сервере: отпечаток, трещины, считывание шкалы (OCR).
- Таблица: d1/d2, l1–l4, средние значения, HV, K1c; P и E редактируемые; сортировка по любому столбцу.
- **Динамические колонки K1c** по формулам из вашего профиля: Анстис, Ниихара, Казеллас, Пальмквист, Шетти, Эванс–Чарльз, Танака, NMH, Лангфорд.
- Экспорт: Excel (значения или с формулами), CSV, TXT; имя файла — «сессия_дата_Nстрок».
- **Дорисовка масок**: кисти по цветам, ластик, перо, рука, лупа, «Пересчитать (CV)», переанализ ИИ, копирование маски на другие образцы.
- **Русский/английский интерфейс** — переключение мгновенно на входе и в шапке.
- Автологин по API-ключу; пароль сохраняется только по галочке «Запомнить меня».

**Начало работы**
1. Зарегистрируйтесь на сайте **hv-k1c.art** (кнопка «Регистрация», подтвердите почту).
2. Создайте **API-ключ** в профиле.
3. Войдите в приложение **логином и паролем** — API-ключ можно вписать сразу или сделать это в профиле приложения после входа.

**Установка**
Скачайте **FractureAppDesktop.exe** из раздела Releases и запустите. Установка не требуется; Windows 10/11.

**Настройки и данные**
- Настройки приложения: `%APPDATA%\FractureDesktop` (`config.json`, `startup_log.txt`).
- Лог ошибок: `FractureAppDesktop_error.log` (домашняя папка).
- Пароль сохраняется только по галочке «Запомнить меня» (Credential Manager Windows + резервный файл).

**Поддержка:** hv_k1c@bk.ru или форма обратной связи на сайте (Помощь → Сообщить о проблеме).

## Для разработчиков / For developers

- Python 3.12 (64-bit) + PySide6 + requests: `pip install -r requirements.txt`, запуск — `python app.py`.
- Сборка exe: `python build.py` (PyInstaller `--onefile --windowed`) → `dist\FractureAppDesktop.exe`. Подробности — в `BUILD_GUIDE.md`.
- Тесты: `test_mvp.py` — калькулятор (сверка с эталонами сервера) + UI-диагностика.
- Ключ API: Credential Manager Windows (резерв — `%APPDATA%\FractureDesktop\key_fallback.txt`); настройки — `config.json`; логи — `startup_log.txt` и `FractureAppDesktop_error.log`.

**Версия / Version: v1.00** (метка сборки — в заголовке окна приложения).

## License / Лицензия

MIT — см. файл LICENSE. / MIT — see the LICENSE file.
