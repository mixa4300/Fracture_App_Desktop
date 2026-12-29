# -*- coding: utf-8 -*-
"""i18n Fracture App Desktop.

Принцип: RU — ключ сам есть русский текст (t("Войти") -> "Войти"),
EN — перевод в словаре EN ниже. Язык хранится в config.json ("language",
по умолчанию ru). Смена языка — ЖИВАЯ: окно входа перестраивается на месте
(реестр _L/_tr), главное окно пересоздаётся (_rebuild_window) — БЕЗ
перезапуска процесса (os.execv ломает certifi в PyInstaller onefile!).

Добавление строки: обернуть литерал в t("...") и добавить перевод в EN.
Этап 1: окно входа + шапка главного окна. Далее: главное тело, дорисовка,
помощь, сообщения об ошибках.
"""

import config as cfg_mod

_LANG = None  # кэш: читать config на каждый вызов t() — дорого (таблицы)

EN = {
    # --- переключатель языка ---
    "Сменить язык?": "Change language?",
    "Язык будет сохранён, приложение перезапустится. Продолжить?":
        "The language will be saved and the app will restart. Continue?",
    "Язык сохранён": "Language saved",
    "Перезапустите приложение, чтобы применить язык.":
        "Restart the app to apply the language.",
    "Язык сохранён. Главное окно перестроится после закрытия профиля.":
        "Language saved. The main window will rebuild after you close the profile.",
    # --- окно входа ---
    "Вход — Fracture App Desktop": "Sign in — Fracture App Desktop",
    "О приложении": "About the app",
    "Приложение помогает в обработке фото отпечатков микротвердости: измеряет диагонали отпечатка и трещины, пересчитывает HV и трещиностойкость K1c.":
        "The app helps process microhardness indentation photos: it measures indentation diagonals and crack lengths, and recalculates HV and fracture toughness K1c.",
    "Пример:": "Example:",
    "d1, мкм": "d1, µm",
    "d2, мкм": "d2, µm",
    "l1, мкм": "l1, µm",
    "l2, мкм": "l2, µm",
    "l3, мкм": "l3, µm",
    "l4, мкм": "l4, µm",
    "P, кгс": "P, kgf",
    "E, ГПа": "E, GPa",
    "HV, кгс/мм²": "HV, kgf/mm²",
    "K1c, МПа·м^0.5 (Анстис / Ниихара)": "K1c, MPa·m^0.5 (Anstis / Niihara)",
    "Вход в систему": "Sign in",
    "Сервер": "Server",
    "Логин": "Username",
    "Пароль": "Password",
    "Показать": "Show",
    "Скрыть": "Hide",
    "Показать/скрыть вводимый пароль": "Show/hide the entered password",
    "API-ключ (не обязательно)": "API key (optional)",
    "fra_… — можно вписать сразу; проверим при входе":
        "fra_… — paste it now; it will be verified on sign-in",
    "Код из Telegram (6 цифр)": "Telegram code (6 digits)",
    "Запомнить меня": "Remember me",
    "Войти": "Sign in",
    "Подтвердить код": "Confirm code",
    "Введите код из Telegram — логин и пароль уже приняты.":
        "Enter the code from Telegram — username and password are already accepted.",
    "Код отправлен в Telegram.": "The code was sent to Telegram.",
    "API-ключ не принят": "API key not accepted",
    "Ключ принят, но не сохранён для следующего запуска.":
        "Key accepted, but not saved for the next launch.",
    # --- шапка главного окна ---
    "Приложение": "App",
    "🎨 Дорисовка": "🎨 Retouch",
    "❓ Помощь": "❓ Help",
    # --- этап 1б: диалог сессии ---
    "Редактировать сессию": "Edit session",
    "Новая сессия": "New session",
    "Название *": "Name *",
    "Материал / марка стали": "Material / steel grade",
    "Нагрузка P (по умолчанию для строк):": "Load P (default for rows):",
    "например 1": "e.g. 1",
    "Ед.:": "Unit:",
    "Заметки": "Notes",
    "Сохранить": "Save",
    "Отмена": "Cancel",
    "Введите название сессии.": "Enter the session name.",
    # --- этап 1б: профиль ---
    "Профиль — Fracture App Desktop": "Profile — Fracture App Desktop",
    "Данные аккаунта": "Account details",
    "ФИО": "Full name",
    "Организация": "Organization",
    "Должность": "Position",
    "Сохранить контактные данные": "Save contact details",
    "Продвинутый режим": "Advanced mode",
    "Продвинутый пользователь (режим Б: анализ с масками)":
        "Advanced user (mode B: analysis with masks)",
    "Формулы трещиностойкости K1c": "K1c fracture toughness formulas",
    "Любой тип": "Any type",
    "Сохранить режим и формулы": "Save mode and formulas",
    "Лимиты": "Limits",
    "Обновить лимиты": "Refresh limits",
    "Смена пароля": "Change password",
    "Старый пароль": "Old password",
    "Новый пароль": "New password",
    "Повторите новый пароль": "Repeat the new password",
    "Сменить пароль": "Change password",
    "API-ключ": "API key",
    "fra_… — вставьте ключ из профиля сайта": "fra_… — paste the key from your site profile",
    "Применить": "Apply",
    "Выйти": "Sign out",
    "Логин: {u}   Роль: {r}   Статус: {s}   Зарегистрирован: {d}":
        "Username: {u}   Role: {r}   Status: {s}   Registered: {d}",
    "Фото за сегодня: {a} / {b}   Параллельные анализы: {c} / {d}   Пачка: ≤ {e} файлов":
        "Photos today: {a} / {b}   Parallel analyses: {c} / {d}   Batch: ≤ {e} files",
    "Контактные данные сохранены.": "Contact details saved.",
    "Сохранено.": "Saved.",
    "Новые пароли не совпадают.": "New passwords do not match.",
    "Пароль изменён. Все сессии на других устройствах отозваны.":
        "Password changed. All sessions on other devices are revoked.",
    "Введите API-ключ.": "Enter the API key.",
    "Ключ применён, но не сохранён для следующего запуска.":
        "Key applied, but not saved for the next launch.",
    # --- этап 1б: просмотр фото / подробнее ---
    "Фото": "Photo",
    "Лупа:": "Magnifier:",
    "⛶ Вписать": "⛶ Fit",
    "✕ Закрыть": "✕ Close",
    "Колесо — приближение к центру кадра; перетаскивание — сдвиг фото; Esc — закрыть":
        "Wheel — zoom toward the frame center; drag — move the photo; Esc — close",
    "Подробнее": "Details",
    "Подробнее — {name}": "Details — {name}",
    "клик по фото — увеличить с лупой": "click a photo to enlarge it with the magnifier",
    "Распознано: {ocr} µm": "Recognized: {ocr} µm",
    "не удалось загрузить": "failed to load",
    "Оригинал": "Original",
    "Трещины+отпечаток": "Cracks+impression",
    "Шкала + цифра": "Scale + number",
    "Финальный оверлей": "Final overlay",
    # --- этап 1б: главное окно ---
    "Сессии": "Sessions",
    "+ Новая сессия": "+ New session",
    "Изменить": "Edit",
    "Удалить": "Delete",
    "📁 Добавить фото": "📁 Add photos",
    "Выбрать все": "Select all",
    "Загрузить маски": "Load masks",
    "Экспорт (сервер)": "Export (server)",
    "Перетаскивайте фото сюда — анализ запускается сразу.":
        "Drop photos here — analysis starts immediately.",
    "Не удалось:": "Failed:",
    "Повторить": "Retry",
    "E, ГПа:": "E, GPa:",
    "API-ключ не настроен — подключите API в профиле.":
        "API key not configured — connect the API in your profile.",
    "API не подключён — подключите API в профиле.":
        "API not connected — connect the API in your profile.",
    "API подключён.": "API connected.",
    "Выберите строку — здесь будет annotated (overlay).":
        "Select a row — the annotated (overlay) image will appear here.",
    "🗑 Удалить": "🗑 Delete",
    "Выберите строку таблицы.": "Select a table row.",
    "Дорисовка": "Retouch",
    "У образца нет sample_id — дорисовка недоступна.":
        "The sample has no sample_id — retouch is unavailable.",
    "Не удалось открыть дорисовку:\n": "Failed to open retouch:\n",
    "Удалить фото": "Delete photo",
    "Удалить «{f}» в корзину?": "Move «{f}» to the trash?",
    "У образца нет sample_id — удаление недоступно.":
        "The sample has no sample_id — delete is unavailable.",
    "Фото удалено в корзину.": "Photo moved to the trash.",
    "Удалить сессию": "Delete session",
    "Удалить сессию «{name}» (только пустые)?": "Delete session «{name}» (empty ones only)?",
    "Сессия": "Session",
    "Загрузка сессий…": "Loading sessions…",
    "Сессии не загружены: {err}": "Sessions failed to load: {err}",
    "Загрузка образцов сессии…": "Loading session samples…",
    "Не удалось загрузить образцы сессии: {err}": "Failed to load session samples: {err}",
    "Сессия: {n} образцов.": "Session: {n} samples.",
    "Маски (пары _impression_cracks / _scale_numbers)":
        "Masks (_impression_cracks / _scale_numbers pairs)",
    "Маски (*.png *.bmp)": "Masks (*.png *.bmp)",
    "Фото отпечатков": "Indentation photos",
    "Изображения (*.bmp *.jpg *.jpeg *.png)": "Images (*.bmp *.jpg *.jpeg *.png)",
    "Подготовка к анализу: {n} фото…": "Preparing analysis: {n} photos…",
    "Анализ: {n} фото, пачка ≤ {m}…": "Analysis: {n} photos, batch ≤ {m}…",
    "Ошибка анализа": "Analysis error",
    "Анализ завершён с ошибками: ": "Analysis finished with errors: ",
    "Готово: {n} фото.": "Done: {n} photos.",
    "Загрузка annotated…": "Loading annotated…",
    "Не удалось загрузить annotated.": "Failed to load annotated.",
    # --- этап 1б: экспорт ---
    "Нет выбора": "Nothing selected",
    "Отметьте галочками строки для экспорта.": "Mark rows with checkboxes for export.",
    "Экспорт": "Export",
    "Строки не отмечены. Экспортировать всю таблицу — {n} шт.?":
        "No rows marked. Export the whole table — {n} items?",
    "Все файлы (*.*)": "All files (*.*)",
    "Готово": "Done",
    "Экспортировано строк: {n} -> {path}": "Exported rows: {n} -> {path}",
    # --- этап 1б: заголовки таблицы ---
    "Файл": "File",
    "P (кгс)": "P (kgf)",
    "P (гс)": "P (gf)",
    "P (Н)": "P (N)",
    "E (ГПа)": "E (GPa)",
    "d1 (мкм)": "d1 (µm)",
    "d2 (мкм)": "d2 (µm)",
    "d_ср (мкм)": "d_avg (µm)",
    "l1 (мкм)": "l1 (µm)",
    "l2 (мкм)": "l2 (µm)",
    "l3 (мкм)": "l3 (µm)",
    "l4 (мкм)": "l4 (µm)",
    "l_ср (мкм)": "l_avg (µm)",
    "Шкала (мкм)": "Scale (µm)",
    "HV (кгс/мм²)": "HV (kgf/mm²)",
    "K1c {name} (МПа·м^0.5)": "K1c {name} (MPa·m^0.5)",
    # --- этап 1б: аварийный обработчик / вход ---
    "Ошибка приложения": "Application error",
    "\n\nПолный текст — в файле FractureAppDesktop_error.log (Домашняя папка)":
        "\n\nFull text — in the file FractureAppDesktop_error.log (home folder)",
    "Сохранённый API-ключ отклонён сервером (ключ отозван или устройство изменилось). Войдите заново.":
        "Saved API key rejected by the server (key revoked or device changed). Sign in again.",
    # --- этап 2: дорисовка ---
    "Дорисовка — Fracture App Desktop": "Retouch — Fracture App Desktop",
    "Образцы": "Samples",
    "Над фото": "Over photo",
    "Прозрачность маски:": "Mask opacity:",
    "Отпечаток и трещины": "Indentation and cracks",
    "Шкала и цифры": "Scale and numbers",
    "🧽 Ластик": "🧽 Eraser",
    "⬠ Перо": "⬠ Pen",
    "🖐 Рука": "🖐 Hand",
    "↩ Шаг назад": "↩ Undo",
    "⟲ Сбросить к сохранённому": "⟲ Reset to saved",
    "Кисть:": "Brush:",
    "🔴 Отпечаток": "🔴 Indentation",
    "🟢 Трещины": "🟢 Cracks",
    "🔵 Шкала": "🔵 Scale",
    "🟡 Цифры": "🟡 Numbers",
    "ширина кисти:": "brush width:",
    "удалить цвет:": "clear color:",
    "Число под шкалой (мкм):": "Number under the scale (µm):",
    "Применить число": "Apply number",
    "Вписать всё изображение в окно: автоматически подобрать масштаб, чтобы фото целиком помещалось в окно":
        "Fit the whole image into the window: automatically pick the scale so the photo fits entirely",
    "Сохранить маску": "Save mask",
    "Пересчитать (CV)": "Recalculate (CV)",
    "Переанализировать ИИ": "Re-analyze with AI",
    "📋 Скопировать маску": "📋 Copy mask",
    "Все образцы ({n})": "All samples ({n})",
    "Без сессии ({n})": "No session ({n})",
    "Название": "Name",
    "статус": "status",
    "Не удалось загрузить: {e}": "Failed to load: {e}",
    "Не удалось загрузить маску: {e}": "Failed to load mask: {e}",
    "Образец {sid}, вкладка: {kind}": "Sample {sid}, tab: {kind}",
    "Маска сохранена.": "Mask saved.",
    "Пересчёт: d1={d1} d2={d2} l1..l4={l1},{l2},{l3},{l4} OCR={ocr}":
        "Recalc: d1={d1} d2={d2} l1..l4={l1},{l2},{l3},{l4} OCR={ocr}",
    "Число шкалы: {v}": "Scale number: {v}",
    "Цвет {emoji} удалён.": "Color {emoji} removed.",
    "Скопировать маску": "Copy mask",
    "Тип: {kind}. Отметьте получателей галочками:": "Type: {kind}. Mark the recipients with checkboxes:",
    "Выбор": "Select",
    "Ничего не выбрано": "Nothing selected",
    "Отметьте получателей галочками в колонке «Выбор»\nили выделите строки в таблице.":
        "Mark recipients with checkboxes in the «Select» column\nor select rows in the table.",
    "Маска скопирована на {n} образцов.": "Mask copied to {n} samples.",
    "Ничего не скопировано.": "Nothing was copied.",
    "\nОшибки:\n": "\nErrors:\n",
    "Копирование маски": "Copy mask",
    "Переанализ ИИ: d1={d1} d2={d2} OCR={ocr}": "AI re-analysis: d1={d1} d2={d2} OCR={ocr}",
    # --- этап 3: помощь ---
    "Помощь — Fracture App Desktop": "Help — Fracture App Desktop",
    "Краткая инструкция по работе с приложением и форма обратной связи.":
        "A quick guide to working with the app and a feedback form.",
    "Как пользоваться приложением": "How to use the app",
    "Создайте сессию": "Create a session",
    "Слева — панель сессий. Кнопка «+ Новая сессия»: название, материал, нагрузка P по умолчанию. Все фото загружаются в выбранную сессию.":
        "On the left is the sessions panel. The «+ New session» button: name, material, default load P. All photos are loaded into the selected session.",
    "Загрузите фотографии": "Upload photos",
    "Кнопка «📁 Добавить фото» или перетащите файлы на окно. Форматы BMP/JPG/PNG, до 10 файлов за раз, каждый не больше 30 МБ.":
        "The «📁 Add photos» button, or drag files onto the window. BMP/JPG/PNG formats, up to 10 files at a time, each no larger than 30 MB.",
    "Дождитесь анализа": "Wait for the analysis",
    "Фото отправляются на сервер: он находит отпечаток и трещины, считывает шкалу. Приложение получает d1, d2, l1–l4 и само считает HV и K1c.":
        "Photos are sent to the server: it finds the indentation and cracks and reads the scale. The app receives d1, d2, l1–l4 and calculates HV and K1c on its own.",
    "Смотрите результаты в таблице": "See the results in the table",
    "Значения отображаются до 3 знаков после запятой; редактируются только P и E. Клик по заголовку колонки — сортировка. Под фото: «Подробнее», «🎨 Дорисовка», «🗑 Удалить».":
        "Values are shown to 3 decimal places; only P and E are editable. Click a column header to sort. Under the photo: «Details», «🎨 Retouch», «🗑 Delete».",
    "При необходимости дорисуйте маску": "Retouch the mask if needed",
    "В редакторе: кисти, ластик, перо, удаление цвета, режим «над фото». После правки нажмите «Пересчитать (CV)» — значения обновятся.":
        "In the editor: brushes, eraser, pen, color removal, «over photo» mode. After editing, press «Recalculate (CV)» — the values will update.",
    "Экспортируйте данные": "Export the data",
    "Отметьте строки галочками → «Экспорт (сервер)»: Excel (значения или с формулами), CSV или TXT.":
        "Mark the rows with checkboxes → «Export (server)»: Excel (values or with formulas), CSV or TXT.",
    "Удаление фото": "Deleting photos",
    "«🗑 Удалить» под фото убирает его в корзину — образец исчезает из таблицы, но файлы сохраняются.":
        "«🗑 Delete» under the photo moves it to the trash — the sample disappears from the table, but the files are kept.",
    "Требования к фотографии": "Photo requirements",
    "Формат файла:": "File format:",
    "Допустимые форматы: <b>JPG / JPEG / PNG / BMP</b>. Один файл — не более <b>30 МБ</b>. За один раз — до <b>10 файлов</b>. Лимит — <b>200 фото в сутки</b> (скользящие 24 часа) на пользователя; параллельно — до <b>3 анализов</b>.":
        "Allowed formats: <b>JPG / JPEG / PNG / BMP</b>. One file — no more than <b>30 MB</b>. At a time — up to <b>10 files</b>. The limit is <b>200 photos per day</b> (rolling 24 hours) per user; in parallel — up to <b>3 analyses</b>.",
    "Содержание кадра:": "Frame content:",
    "Микрофотография отпечатка Виккерса: в кадре отпечаток с трещинами от уголков или сторон; фото в фокусе, отпечаток и трещины занимают больше места в кадре. <b>Шкала находится в правом нижнем углу</b> — именно там её ищет ИИ: горизонтальная линия с рисками и значением в мкм. Цвет шкалы и цифр не должен сливаться с фоном (не чёрный и не белый).":
        "A micrograph of a Vickers indentation: the frame shows the indentation with cracks from the corners or sides; the photo is in focus, the indentation and cracks take up most of the frame. <b>The scale is in the bottom-right corner</b> — that is where the AI looks for it: a horizontal line with ticks and a value in µm. The scale and number colors must not blend with the background (neither black nor white).",
    "Прибор:": "Instrument:",
    "Отпечатки — Micro-Hardness Tester 401/402 MVD (Shanghai), метод Виккерса, нагрузки 98–9800 мН, выдержка 5–99 с; фотографии — лазерный сканирующий конфокальный микроскоп LEXT OLS3100 (Olympus), 10×–100×.":
        "Indentations — Micro-Hardness Tester 401/402 MVD (Shanghai), Vickers method, loads 98–9800 mN, dwell 5–99 s; photographs — laser scanning confocal microscope LEXT OLS3100 (Olympus), 10×–100×.",
    "Хорошие примеры — так должно выглядеть фото:": "Good examples — this is how the photo should look:",
    "Плохие примеры — служебные надписи обведены красным:": "Bad examples — service annotations are circled in red:",
    "Служебные надписи:": "Service annotations:",
    "В настройках микроскопа отключите их отображение при сохранении фото: <font face=\"monospace\">Data name</font>, <font face=\"monospace\">Comment</font>, <font face=\"monospace\">Ob.: 100x</font>, <font face=\"monospace\">Zoom: 1.0x</font>, <font face=\"monospace\">Acq.</font> и блок <font face=\"monospace\">Info.</font>":
        "In the microscope settings, disable their display when saving photos: <font face=\"monospace\">Data name</font>, <font face=\"monospace\">Comment</font>, <font face=\"monospace\">Ob.: 100x</font>, <font face=\"monospace\">Zoom: 1.0x</font>, <font face=\"monospace\">Acq.</font> and the <font face=\"monospace\">Info.</font> block",
    "Продвинутый пользователь": "Advanced user",
    "Загрузка готовых масок:": "Loading ready-made masks:",
    "Кнопка «Загрузить маски» над таблицей принимает пары файлов масок: <font face=\"monospace\">&lt;имя&gt;_impression_cracks</font> (отпечаток и трещины) и <font face=\"monospace\">&lt;имя&gt;_scale_numbers</font> (шкала и цифры). Формат PNG/BMP, разрешение 1024×1024 пикселей. Цвета: <font color=\"#dc3545\">красный</font> — отпечаток, <font color=\"#198754\">зелёный</font> — трещины, <font color=\"#0d6efd\">синий</font> — шкала, <font color=\"#b8860b\">жёлтый</font> — цифры. Режим включается в Профиле (галка «Продвинутый пользователь»).":
        "The «Load masks» button above the table accepts pairs of mask files: <font face=\"monospace\">&lt;name&gt;_impression_cracks</font> (indentation and cracks) and <font face=\"monospace\">&lt;name&gt;_scale_numbers</font> (scale and numbers). PNG/BMP format, resolution 1024×1024 pixels. Colors: <font color=\"#dc3545\">red</font> — indentation, <font color=\"#198754\">green</font> — cracks, <font color=\"#0d6efd\">blue</font> — scale, <font color=\"#b8860b\">yellow</font> — numbers. The mode is enabled in the Profile («Advanced user» checkbox).",
    "API-ключ и расчёт": "API key and calculation",
    "Получите ключ на сайте (Профиль → «Получить API-ключ»), вставьте его в Профиль и нажмите «Применить». Первый «Применить» привязывает ключ к этому компьютеру; на сайте рядом появится «активирован».<br><br>HV и K1c (Анстис, Niihara) считаются в приложении из d и l при введённых P и E. Niihara применима только при 0,25 &lt; l/a &lt; 2,5 — иначе показывается условие. Финальный экспорт пересчитывает значения на сервере.":
        "Get the key on the site (Profile → «Get API key»), paste it into the Profile and press «Apply». The first «Apply» binds the key to this computer; «activated» will appear next to it on the site.<br><br>HV and K1c (Anstis, Niihara) are calculated in the app from d and l with the entered P and E. Niihara is applicable only when 0.25 &lt; l/a &lt; 2.5 — otherwise the condition is shown. The final export recalculates the values on the server.",
    "Сообщить о проблеме": "Report a problem",
    "Опишите проблему (минимум 10 символов)…": "Describe the problem (at least 10 characters)…",
    "Отправить сообщение": "Send message",
    "Чтобы проблему было проще воспроизвести, укажите: что делали, какое фото (имя файла), какой браузер.<br>Если сайт недоступен или проблема не даёт отправить сообщение — напишите на почте <a href=\"mailto:hv_k1c@bk.ru\">hv_k1c@bk.ru</a>.":
        "To make the problem easier to reproduce, specify: what you were doing, which photo (file name), which browser.<br>If the site is unavailable or the problem prevents you from sending a message — write to <a href=\"mailto:hv_k1c@bk.ru\">hv_k1c@bk.ru</a>.",
    "Опишите проблему подробнее (минимум 10 символов).": "Describe the problem in more detail (at least 10 characters).",
    "Сообщение отправлено администратору.": "The message was sent to the administrator.",
    # --- этап 3: сообщения-фолбэки клиента (когда сервер не прислал свой текст) ---
    "Неверное имя или пароль": "Invalid username or password",
    "Код неверен": "Invalid code",
    "Смена пароля не удалась (HTTP {code})": "Password change failed (HTTP {code})",
    "Сохранение сессии не удалось (HTTP {code})": "Saving session failed (HTTP {code})",
    "Превью недоступно (HTTP {code})": "Preview unavailable (HTTP {code})",
    "Удаление сессии не удалось (HTTP {code})": "Deleting session failed (HTTP {code})",
    "Удаление не удалось (HTTP {code})": "Delete failed (HTTP {code})",
    "Перемещение не удалось (HTTP {code})": "Move failed (HTTP {code})",
    "Сохранение P/E не удалось (HTTP {code})": "Saving P/E failed (HTTP {code})",
    "Копирование маски не удалось (HTTP {code})": "Copying mask failed (HTTP {code})",
    "Профиль недоступен": "Profile unavailable",
    "Сохранение не удалось (HTTP {code})": "Saving failed (HTTP {code})",
    "Смена языка не удалась (HTTP {code})": "Language change failed (HTTP {code})",
    "Нет API-ключа.": "No API key.",
    "Активация не удалась (HTTP {code})": "Activation failed (HTTP {code})",
    "Регистрация устройства не удалась (HTTP {code})": "Device registration failed (HTTP {code})",
    "Выдача ключа не удалась (HTTP {code})": "Key issuance failed (HTTP {code})",
    "Нет API-ключа: войдите один раз на сайте и создайте ключ.":
        "No API key: sign in on the site once and create a key.",
    "Ключ отклонён сервером (отозван или чужое устройство). Войдите по паролю и получите новый ключ.":
        "Key rejected by the server (revoked or another device). Sign in with your password and get a new key.",
    "Создание сессии не удалось (HTTP {code})": "Creating session failed (HTTP {code})",
    "Сохранение маски не удалось (HTTP {code})": "Saving mask failed (HTTP {code})",
    "Пересчёт не удался (HTTP {code})": "Recalculation failed (HTTP {code})",
    "Переанализ ИИ не удался (HTTP {code})": "AI re-analysis failed (HTTP {code})",
    "Сохранение числа шкалы не удалось (HTTP {code})": "Saving scale number failed (HTTP {code})",
    "Отправка не удалась (HTTP {code})": "Sending failed (HTTP {code})",
    # --- понятные сетевые ошибки вместо traceback'ов (-26) ---
    "Ошибка сети — сервер не ответил (соединение прервано). Повторите запрос: возможно, связь пропала случайно. Если ошибка повторяется, попробуйте сменить сеть или переподключиться. Если это не поможет — напишите нам через сайт или в поддержку: hv_k1c@bk.ru":
        "Network error — the server did not respond (the connection was interrupted). Please retry: the connection may have dropped by chance. If the error persists, try changing your network or reconnecting. If that doesn't help — contact us via the site or write to support: hv_k1c@bk.ru",
    "Сервер ответил ошибкой (HTTP {code}). Повторите запрос; если ошибка повторяется — напишите в поддержку: hv_k1c@bk.ru":
        "The server returned an error (HTTP {code}). Please retry; if it persists — contact support: hv_k1c@bk.ru",
    "Необработанная ошибка приложения. Полный текст записан в файл FractureAppDesktop_error.log (домашняя папка). Если ошибка повторяется — напишите в поддержку: hv_k1c@bk.ru":
        "Unhandled application error. The full text was written to the file FractureAppDesktop_error.log (home folder). If it persists — contact support: hv_k1c@bk.ru",
    "Не удалось открыть дорисовку. Повторите запрос; если ошибка повторяется — напишите в поддержку: hv_k1c@bk.ru":
        "Failed to open retouch. Please retry; if it persists — contact support: hv_k1c@bk.ru",
    "Не удалось сохранить файл. Проверьте, что папка не защищена от записи, и повторите.":
        "Failed to save the file. Check that the folder is not write-protected, and try again.",
}


def lang() -> str:
    """Текущий язык ('ru'/'en'); читается из config.json один раз (кэш)."""
    global _LANG
    if _LANG is None:
        try:
            _LANG = str(cfg_mod.load_config().get("language") or "ru").lower()
        except Exception:
            _LANG = "ru"
        if _LANG not in ("ru", "en"):
            _LANG = "ru"
    return _LANG


def t(key: str, **kw) -> str:
    """Строка текущего языка. Ключ — русский текст; EN берётся из EN.
    Неизвестный ключ возвращается как есть (в UI это видно — сигнал
    о неполном переводе). Параметр назван key, а НЕ s: формат-аргументы
    ({s}, {d}...) не должны конфликтовать с позиционным именем (TypeError
    в профиле, сборка -22)."""
    v = EN.get(key, key) if lang() == "en" else key
    if kw:
        try:
            v = v.format(**kw)
        except Exception:
            pass
    return v


def set_lang(code: str) -> str:
    """Сохранить язык в config.json (применится после перезапуска приложения)."""
    global _LANG
    code = code if code in ("ru", "en") else "ru"
    _LANG = code
    try:
        cfg = cfg_mod.load_config()
        cfg["language"] = code
        cfg_mod.save_config(cfg)
    except Exception:
        pass
    return code
