"""Помощь внутри приложения — оформление как на странице /help сайта:
карточки с цветными заголовками, пронумерованные шаги в синих кружках,
хорошие/плохие примеры фото, продвинутый режим, API-ключ и форма обратной
связи (POST /api/help)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QScrollArea, QTextEdit, QVBoxLayout, QWidget)

import os, sys
import client as client_mod
from i18n import t

BLUE = "#0d6efd"
GREEN = "#198754"
RED = "#dc3545"
PURPLE = "#6f42c1"
ORANGE = "#fd7e14"
TEAL = "#20c997"
BODY = "#445"
MUTED = "#6c757d"


def asset_path(name: str) -> str:
    """Путь к файлу из assets/: в frozen exe ресурсы лежат в sys._MEIPASS."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", name)


class HelpDialog(QDialog):
    def __init__(self, api: client_mod.ApiClient, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("Помощь — Fracture App Desktop"))
        self.resize(860, 720)
        self.api = api
        _inner = QWidget()
        self._main = QVBoxLayout(_inner)
        _scroll = QScrollArea(self); _scroll.setWidgetResizable(True); _scroll.setWidget(_inner)
        _outer = QVBoxLayout(self); _outer.addWidget(_scroll)
        m = self._main
        m.setSpacing(10)

        title = QLabel(t("❓ Помощь")); title.setStyleSheet("font-size:20px; font-weight:700;")
        m.addWidget(title)
        sub = QLabel(t("Краткая инструкция по работе с приложением и форма обратной связи."))
        sub.setStyleSheet(f"color:{MUTED};")
        m.addWidget(sub)

        # --- Карточка 1: как пользоваться (нумерованные шаги, как ol.steps на сайте) ---
        v = self._card(t("Как пользоваться приложением"), BLUE)
        steps = [
            ("📁", t("Создайте сессию"),
             t("Слева — панель сессий. Кнопка «+ Новая сессия»: название, материал, нагрузка P "
               "по умолчанию. Все фото загружаются в выбранную сессию.")),
            ("📷", t("Загрузите фотографии"),
             t("Кнопка «📁 Добавить фото» или перетащите файлы на окно. Форматы BMP/JPG/PNG, "
               "до 10 файлов за раз, каждый не больше 30 МБ.")),
            ("⚙️", t("Дождитесь анализа"),
             t("Фото отправляются на сервер: он находит отпечаток и трещины, считывает шкалу. "
               "Приложение получает d1, d2, l1–l4 и само считает HV и K1c.")),
            ("📊", t("Смотрите результаты в таблице"),
             t("Значения отображаются до 3 знаков после запятой; редактируются только P и E. "
               "Клик по заголовку колонки — сортировка. Под фото: «Подробнее», «🎨 Дорисовка», "
               "«🗑 Удалить».")),
            ("🎨", t("При необходимости дорисуйте маску"),
             t("В редакторе: кисти, ластик, перо, удаление цвета, режим «над фото». После правки "
               "нажмите «Пересчитать (CV)» — значения обновятся.")),
            ("📤", t("Экспортируйте данные"),
             t("Отметьте строки галочками → «Экспорт (сервер)»: Excel (значения или с формулами), "
               "CSV или TXT.")),
            ("🗑", t("Удаление фото"),
             t("«🗑 Удалить» под фото убирает его в корзину — образец исчезает из таблицы, "
               "но файлы сохраняются.")),
        ]
        # переменная ttl, а НЕ t: t() — функция перевода, затенять её нельзя
        for i, (ico, ttl, d) in enumerate(steps, 1):
            self._step(v, i, ico, ttl, d)

        # --- Карточка 2: требования к фотографии ---
        v = self._card(t("Требования к фотографии"), TEAL)
        self._sect(v, t("Формат файла:"), GREEN,
                   t("Допустимые форматы: <b>JPG / JPEG / PNG / BMP</b>. Один файл — не более "
                     "<b>30 МБ</b>. За один раз — до <b>10 файлов</b>. Лимит — <b>200 фото в сутки</b> "
                     "(скользящие 24 часа) на пользователя; параллельно — до <b>3 анализов</b>."))
        self._sect(v, t("Содержание кадра:"), GREEN,
                   t("Микрофотография отпечатка Виккерса: в кадре отпечаток с трещинами от уголков "
                     "или сторон; фото в фокусе, отпечаток и трещины занимают больше места в кадре. "
                     "<b>Шкала находится в правом нижнем углу</b> — именно там её ищет ИИ: "
                     "горизонтальная линия с рисками и значением в мкм. Цвет шкалы и цифр не должен "
                     "сливаться с фоном (не чёрный и не белый)."))
        self._sect(v, t("Прибор:"), GREEN,
                   t("Отпечатки — Micro-Hardness Tester 401/402 MVD (Shanghai), метод Виккерса, "
                     "нагрузки 98–9800 мН, выдержка 5–99 с; фотографии — лазерный сканирующий "
                     "конфокальный микроскоп LEXT OLS3100 (Olympus), 10×–100×."))
        self._photos(v, ("example-photo-good1.jpg", "example-photo-good2.jpg"),
                     caption=t("Хорошие примеры — так должно выглядеть фото:"), color=GREEN)
        self._photos(v, ("example-photo-bad1.jpg", "example-photo-bad2.jpg"),
                     caption=t("Плохие примеры — служебные надписи обведены красным:"), color=RED)
        self._sect(v, t("Служебные надписи:"), RED,
                   t("В настройках микроскопа отключите их отображение при сохранении фото: "
                     "<font face=\"monospace\">Data name</font>, <font face=\"monospace\">Comment</font>, "
                     "<font face=\"monospace\">Ob.: 100x</font>, <font face=\"monospace\">Zoom: 1.0x</font>, "
                     "<font face=\"monospace\">Acq.</font> и блок <font face=\"monospace\">Info.</font>"))

        # --- Карточка 3: продвинутый пользователь (маски) ---
        v = self._card(t("Продвинутый пользователь"), PURPLE)
        self._sect(v, t("Загрузка готовых масок:"), PURPLE,
                   t("Кнопка «Загрузить маски» над таблицей принимает пары файлов масок: "
                     "<font face=\"monospace\">&lt;имя&gt;_impression_cracks</font> (отпечаток и трещины) "
                     "и <font face=\"monospace\">&lt;имя&gt;_scale_numbers</font> (шкала и цифры). "
                     "Формат PNG/BMP, разрешение 1024×1024 пикселей. Цвета: "
                     "<font color=\"#dc3545\">красный</font> — отпечаток, "
                     "<font color=\"#198754\">зелёный</font> — трещины, "
                     "<font color=\"#0d6efd\">синий</font> — шкала, "
                     "<font color=\"#b8860b\">жёлтый</font> — цифры. Режим включается в Профиле "
                     "(галка «Продвинутый пользователь»)."))

        # --- Карточка 4: API-ключ и расчёт ---
        v = self._card(t("API-ключ и расчёт"), ORANGE)
        self._body(v,
                   t("Получите ключ на сайте (Профиль → «Получить API-ключ»), вставьте его в Профиль "
                     "и нажмите «Применить». Первый «Применить» привязывает ключ к этому компьютеру; "
                     "на сайте рядом появится «активирован».<br><br>"
                     "HV и K1c (Анстис, Niihara) считаются в приложении из d и l при введённых P и E. "
                     "Niihara применима только при 0,25 &lt; l/a &lt; 2,5 — иначе показывается условие. "
                     "Финальный экспорт пересчитывает значения на сервере."))

        # --- Карточка 5: сообщить о проблеме ---
        v = self._card(t("Сообщить о проблеме"), RED)
        self.edit = QTextEdit()
        self.edit.setPlaceholderText(t("Опишите проблему (минимум 10 символов)…"))
        self.edit.setMinimumHeight(110)
        v.addWidget(self.edit)
        b = QPushButton(t("Отправить сообщение"))
        b.clicked.connect(self._send)
        row = QHBoxLayout(); row.addWidget(b); row.addStretch(1)
        v.addLayout(row)
        self.msg = QLabel(""); v.addWidget(self.msg)
        note = QLabel(t("Чтобы проблему было проще воспроизвести, укажите: что делали, какое фото "
                        "(имя файла), какой браузер.<br>Если сайт недоступен или проблема не даёт "
                        "отправить сообщение — напишите на почте "
                        "<a href=\"mailto:hv_k1c@bk.ru\">hv_k1c@bk.ru</a>."))
        note.setWordWrap(True); note.setTextFormat(Qt.RichText)
        note.setStyleSheet(f"color:{MUTED}; font-size:0.9em; background:#fff8e6; "
                           "border:1px solid #ffeeba; border-radius:8px; padding:8px;")
        v.addWidget(note)

    # ----------helpers----------
    def _card(self, title_text, color):
        """Карточка как .card на сайте: белый фон, рамка, цветной заголовок."""
        frame = QFrame()
        frame.setStyleSheet(
            "QFrame { background: white; border: 1px solid #e3e7ee; border-radius: 10px; }")
        v = QVBoxLayout(frame)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(8)
        h = QLabel(title_text)
        h.setStyleSheet(f"color:{color}; font-size:15px; font-weight:700;")
        v.addWidget(h)
        self._main.addWidget(frame)
        return v

    def _step(self, v, n, ico, title, desc):
        """Шаг с нумерованным кружком — как ol.steps li на сайте."""
        row = QHBoxLayout()
        row.setSpacing(10)
        circle = QLabel(str(n))
        circle.setFixedSize(30, 30)
        circle.setAlignment(Qt.AlignCenter)
        circle.setStyleSheet(
            f"background:{BLUE}; color:white; border-radius:15px; font-weight:bold; font-size:14px;")
        row.addWidget(circle, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(2)
        t = QLabel(f"{ico} <b>{title}</b>")
        t.setTextFormat(Qt.RichText); t.setWordWrap(True)
        d = QLabel(desc)
        d.setWordWrap(True); d.setTextFormat(Qt.RichText)
        d.setStyleSheet(f"color:{BODY}; font-size:0.93em;")
        col.addWidget(t); col.addWidget(d)
        row.addLayout(col)
        v.addLayout(row)

    def _sect(self, v, header, color, html):
        h = QLabel(header)
        h.setStyleSheet(f"color:{color}; font-weight:700;")
        v.addWidget(h)
        b = QLabel(html)
        b.setWordWrap(True); b.setTextFormat(Qt.RichText)
        b.setStyleSheet(f"color:{BODY}; font-size:0.93em;")
        v.addWidget(b)

    def _body(self, v, html):
        b = QLabel(html)
        b.setWordWrap(True); b.setTextFormat(Qt.RichText)
        b.setStyleSheet(f"color:{BODY}; font-size:0.93em;")
        v.addWidget(b)

    def _photos(self, v, fnames, caption, color):
        cap = QLabel(caption)
        cap.setStyleSheet(f"color:{color}; font-weight:700;")
        v.addWidget(cap)
        row = QHBoxLayout()
        any_pic = False
        for fname in fnames:
            pix = QPixmap(asset_path(fname))
            if pix.isNull():
                continue
            lbl = QLabel()
            lbl.setPixmap(pix.scaled(300, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            lbl.setStyleSheet("border:1px solid #dee2e6; border-radius:8px; background:#000;")
            row.addWidget(lbl)
            any_pic = True
        if any_pic:
            row.addStretch(1)
            v.addLayout(row)

    def _send(self):
        text = self.edit.toPlainText().strip()
        if len(text) < 10:
            self.msg.setText(t("Опишите проблему подробнее (минимум 10 символов)."))
            return
        try:
            self.api.send_help(text)
            self.msg.setText(t("Сообщение отправлено администратору."))
            self.edit.clear()
        except client_mod.ApiError as e:
            self.msg.setText(str(e))