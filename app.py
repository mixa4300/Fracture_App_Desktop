"""Fracture App Desktop — MVP (PySide6).

Вход один раз по логину/паролю (cookie) -> сервер выдаёт API-ключ устройству ->
дальше только Bearer. Пароль не хранится; ключ — в Credential Manager (Windows).

Запуск: python app.py   (PySide6, requests)
Сборка: PyInstaller --onefile --windowed --name FractureAppDesktop app.py
"""
import base64
import os
import re
import sys

from PySide6.QtCore import QPoint, Qt, QThread, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox,
                               QPlainTextEdit, QPushButton, QSpinBox,
                               QScrollArea, QSizePolicy,
                               QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget)

import calculator
import client as client_mod
import config as cfg_mod
import credentials
import i18n
from i18n import t


def asset_path(name: str) -> str:
    """Путь к файлу из assets/: в frozen exe ресурсы лежат в sys._MEIPASS."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", name)


def _lang_switcher(on_pick=None):
    """🌐 RU|EN — компактный переключатель языка (правый верхний угол).
    on_pick(btn, code) — свой обработчик (живая перестройка окна входа);
    по умолчанию — _switch_lang (сохранить + попросить перезапуск)."""
    row = QHBoxLayout()
    row.addStretch(1)
    row.addWidget(QLabel("🌐"))
    for code, label in (("ru", "RU"), ("en", "EN")):
        b = QPushButton(label)
        b.setCheckable(True)
        b.setChecked(i18n.lang() == code)
        b.setToolTip("Русский" if code == "ru" else "English")
        b.setStyleSheet("font-weight:700;" if i18n.lang() == code else "")
        b.clicked.connect(lambda _=False, c=code: (on_pick or _switch_lang)(b, c))
        row.addWidget(b)
    return row


def _switch_lang(btn, code):
    """Запасной обработчик переключателя (окна без своего on_pick): сохранить
    язык + попросить ручной перезапуск. САМОПЕРЕЗАПУСКА через os.execv НЕТ:
    в PyInstaller onefile новый процесс стартует без certifi\\cacert.pem →
    TLS-краш при входе (ошибка пользователя, сборка -18)."""
    if i18n.lang() == code:
        return
    i18n.set_lang(code)
    parent = btn.window() or btn
    QMessageBox.information(parent, t("Язык сохранён"),
                            t("Перезапустите приложение, чтобы применить язык."))


# Держим ссылку на перестроенное главное окно (иначе GC закроет его — у окна
# нет родителя, а main() держит ссылку только на ПЕРВОЕ окно)
MAIN_WINDOW = None


APP_BUILD = "2026-12-28-26"   # метка сборки — видна в заголовке окна; помогла
                              # понять, что exe собран из устаревшей копии кода


def _global_excepthook(typ, val, tb):
    """Глобальный обработчик ошибок: у --windowed exe НЕТ консоли, и любое
    исключение в слоте выглядело как «ничего не произошло». Теперь ошибка
    показывается окном и пишется в файл FractureAppDesktop_error.log (Дом. папка)."""
    import traceback, datetime
    txt = "".join(traceback.format_exception(typ, val, tb))
    try:
        log = os.path.join(os.path.expanduser("~"), "FractureAppDesktop_error.log")
        with open(log, "a", encoding="utf-8") as f:
            f.write("\n=== %s ===\n%s" % (datetime.datetime.now(), txt))
    except Exception:
        pass
    try:
        # В диалоге — ТОЛЬКО понятный текст: traceback'ы пользователю не показываем
        # (заказ 2026-12-29); полный текст уже записан в файл выше — его можно
        # попросить прислать в поддержку.
        QMessageBox.critical(None, t("Ошибка приложения"),
                             t("Необработанная ошибка приложения. Полный текст записан "
                               "в файл FractureAppDesktop_error.log (домашняя папка). "
                               "Если ошибка повторяется — напишите в поддержку: hv_k1c@bk.ru"))
    except Exception:
        pass
    sys.__excepthook__(typ, val, tb)


class _BgThread(QThread):
    """Одноразовый фоновый вызов: сетевые запросы не должны висеть на GUI-потоке
    (при VPN/медленном сервере окно раньше подвисало на десятки секунд)."""
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn())
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))


class WrapButtons(QWidget):
    """Кнопки под фото: широкое окно — 3 в ряд; уже — 2+1; ещё уже — по одной
    в строку (адаптивная раскладка; перестраивается при ресайзе)."""
    BTN_MIN = 108   # минимальная комфортная ширина кнопки, px
    GAP = 6

    def __init__(self, items, parent=None):
        super().__init__(parent)
        self.btns = []
        for text, slot in items:
            b = QPushButton(text)
            b.clicked.connect(slot)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.btns.append(b)
        self._per_row = None
        self._relayout()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._relayout()

    def _relayout(self):
        w = self.width()
        if w <= 0:
            return
        need3 = 3 * self.BTN_MIN + 2 * self.GAP
        need2 = 2 * self.BTN_MIN + self.GAP
        per = 3 if w >= need3 else (2 if w >= need2 else 1)
        if per == self._per_row:
            return
        self._per_row = per
        old = self.layout()
        if old is not None:
            while old.count():
                old.takeAt(0)           # отцепляем кнопки от старого layout
            QWidget().setLayout(old)   # старый layout — временному виджету, удалится сборщиком
        lay = QGridLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(self.GAP)
        for i, b in enumerate(self.btns):
            lay.addWidget(b, i // per, i % per)
        for c in range(per):
            lay.setColumnStretch(c, 1)


def rounded_pixmap(pix: QPixmap, radius: int) -> QPixmap:
    """Пликсмарк со скруглёнными углами (логотип в шапке — «скруглить»)."""
    if pix.isNull():
        return pix
    out = QPixmap(pix.size())
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(0, 0, pix.width(), pix.height(), radius, radius)
    p.setClipPath(path)
    p.drawPixmap(0, 0, pix)
    p.end()
    return out


class AnalyzeWorker(QThread):
    done = Signal(object, object)   # (results, errors)
    failed = Signal(str)

    def __init__(self, api, paths, batch_max, session_id=None):
        super().__init__()
        self.api, self.paths, self.batch_max, self.session_id = api, paths, batch_max, session_id

    def run(self):
        try:
            self.done.emit(*self.api.analyze(self.paths, self.batch_max, self.session_id))
        except Exception as e:  # noqa: BLE001 — в UI показываем текст ошибки
            self.failed.emit(str(e))


class MasksWorker(QThread):
    done = Signal(object, object)
    failed = Signal(str)

    def __init__(self, api, paths, session_id=None):
        super().__init__()
        self.api, self.paths, self.session_id = api, paths, session_id

    def run(self):
        try:
            self.done.emit(*self.api.analyze_masks(self.paths, self.session_id))
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))


class LoginDialog(QDialog):
    """Вход — оформление как на сайте: текст «О приложении», примеры
    (оригинал -> annotated) со стрелками, таблица значений, затем форма."""

    def __init__(self, base_url: str, parent=None, resume_api=None, resume_user: str = ""):
        super().__init__(parent)
        self.setWindowTitle(f"{t('Вход — Fracture App Desktop')} {APP_BUILD}")
        self.resize(760, 720)
        self.base_url = base_url
        # resume_api — тихий вход по сохранённым логину/паролю, дошёл до шага 2FA:
        # cookie-сессия уже есть, остаётся ввести код
        self._api = resume_api
        self._resume = resume_api is not None
        self._stage = "code" if self._resume else "password"
        # Реестр для живой перестройки языка без перезапуска (поля сохраняются)
        self._tr = []        # [(QLabel, ключ, html)]
        self._tr_hdr = []    # [(row, col, ключ)] заголовков таблицы примеров
        if not self._resume:
            # Обычный вход: подставим remembered-логин, если он сохранён
            try:
                _saved = credentials.load_login()
            except Exception:
                _saved = None
            if _saved and _saved.get("username"):
                resume_user = _saved["username"]
        _inner = QWidget()
        layout = QVBoxLayout(_inner)
        _scroll = QScrollArea(self); _scroll.setWidgetResizable(True); _scroll.setWidget(_inner)
        _outer = QVBoxLayout(self); _outer.addWidget(_scroll)
        # Переключатель языка 🌐 RU|EN — правый верхний угол (заказ 2026-12-29);
        # в окне входа — живая перестройка (без перезапуска и потери полей)
        layout.addLayout(_lang_switcher(on_pick=self._pick_login))
        logo = QLabel()
        pix = QPixmap(asset_path("logo.png"))
        if not pix.isNull():
            logo.setPixmap(rounded_pixmap(pix.scaled(96, 96, Qt.KeepAspectRatio,
                                                      Qt.SmoothTransformation), 20))
        layout.addWidget(logo, alignment=Qt.AlignCenter)
        h = QLabel("Fracture App"); h.setStyleSheet("font-size:22px; font-weight:700;")
        h.setAlignment(Qt.AlignCenter)
        layout.addWidget(h)
        layout.addWidget(self._L("О приложении", html=True))
        layout.addWidget(self._L("Приложение помогает в обработке фото отпечатков "
                                 "микротвердости: измеряет диагонали отпечатка и трещины, "
                                 "пересчитывает HV и трещиностойкость K1c."))
        layout.addWidget(self._L("Пример:"))
        # Раскладка как на сайте (login.html): два фото со стрелкой между ними,
        # крупная стрелка ВНИЗ под вторым фото и таблица значений под ними.
        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        for col, fname in ((0, "example-indent.jpg"), (2, "example-overlay.jpg")):
            lbl = QLabel()
            pix = QPixmap(asset_path(fname))
            if not pix.isNull():
                lbl.setPixmap(pix.scaled(200, 200, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            grid.addWidget(lbl, 0, col)
        arrow = QLabel("───────────────►")
        arrow.setAlignment(Qt.AlignCenter)
        grid.addWidget(arrow, 0, 1)
        down = QLabel("↓")
        down.setAlignment(Qt.AlignCenter)
        down.setStyleSheet("font-size:52px; font-weight:700; color:#000000;")
        grid.addWidget(down, 1, 2)   # под вторым фото
        layout.addLayout(grid)
        # Таблица примерных значений — как ex-table на сайте: d/l, затем P/E/HV/K1c.
        tbl = QTableWidget(4, 6)
        tbl.setEditTriggers(QTableWidget.NoEditTriggers)
        tbl.verticalHeader().setVisible(False)
        tbl.horizontalHeader().setVisible(False)
        tbl.setFrameShape(QTableWidget.NoFrame)   # таблица без рамки-«окна»
        # Прозрачный фон: таблица сливается с фоном окна, остаются только тонкие
        # линейки ячеек (как ex-table сайта) — никакого «белого прямоугольника»
        tbl.setStyleSheet("QTableWidget { border: none; background: transparent; }")

        def _cell(r, c, text, header=False, span=1):
            it = QTableWidgetItem(text)
            it.setTextAlignment(Qt.AlignCenter)
            if header:
                it.setBackground(QColor("#f1f3f5"))
                f = it.font(); f.setBold(True); it.setFont(f)
            tbl.setItem(r, c, it)
            if span > 1:
                tbl.setItem(r, c + 1, QTableWidgetItem(""))
                tbl.setSpan(r, c, 1, span)

        for c, h in enumerate(("d1, мкм", "d2, мкм", "l1, мкм", "l2, мкм", "l3, мкм", "l4, мкм")):
            self._tr_hdr.append((0, c, h))
            _cell(0, c, t(h), header=True)
        for c, v in enumerate(("31.0", "31.3", "15.9", "10.7", "9.5", "16.4")):
            _cell(1, c, v)
        for r, c, key in ((2, 0, "P, кгс"), (2, 1, "E, ГПа"), (2, 2, "HV, кгс/мм²"),
                          (2, 3, "K1c, МПа·м^0.5 (Анстис / Ниихара)")):
            self._tr_hdr.append((r, c, key))
        _cell(2, 0, t("P, кгс"), header=True)
        _cell(2, 1, t("E, ГПа"), header=True)
        _cell(2, 2, t("HV, кгс/мм²"), header=True)
        _cell(2, 3, t("K1c, МПа·м^0.5 (Анстис / Ниихара)"), header=True, span=3)
        _cell(3, 0, "1")
        _cell(3, 1, "200")
        _cell(3, 2, "1910.64")
        _cell(3, 3, "3.335 / 3.988", span=3)
        tbl.setFixedHeight(150)
        self._ex_tbl = tbl   # для живой перестройки заголовков примеров
        # Скролллы выключены: 4 строки помещаются, а полосатая рамка прокрутки
        # давала бы эффект «таблица в окне»
        tbl.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout.addWidget(tbl)
        layout.addWidget(self._L("Вход в систему", html=True))
        layout.addWidget(self._L("Сервер"))
        self.base_edit = QLineEdit(base_url); layout.addWidget(self.base_edit)
        layout.addWidget(self._L("Логин"))
        self.user_edit = QLineEdit()
        if resume_user:
            self.user_edit.setText(resume_user)
        layout.addWidget(self.user_edit)
        self.pass_row = QWidget()
        pl = QVBoxLayout(self.pass_row); pl.setContentsMargins(0, 0, 0, 0)
        pl.addWidget(self._L("Пароль"))
        prow = QHBoxLayout(); prow.setContentsMargins(0, 0, 0, 0)
        self.pass_edit = QLineEdit(); self.pass_edit.setEchoMode(QLineEdit.Password)
        prow.addWidget(self.pass_edit, stretch=1)
        # Переключение видимости пароля — текстовая кнопка с явным состоянием
        # (эмодзи-глаз 👁 на Windows рисовался неразборчиво, состояние не было видно)
        self.eye_btn = QPushButton(t("Показать"))
        self.eye_btn.setCheckable(True)
        self.eye_btn.setFixedWidth(92)
        self.eye_btn.setToolTip(t("Показать/скрыть вводимый пароль"))
        self.eye_btn.toggled.connect(self._toggle_pass_visible)
        prow.addWidget(self.eye_btn)
        pl.addLayout(prow)
        layout.addWidget(self.pass_row)
        layout.addWidget(self._L("API-ключ (не обязательно)"))
        self.api_edit = QLineEdit()
        self.api_edit.setPlaceholderText(t("fra_… — можно вписать сразу; проверим при входе"))
        try:
            saved_key = credentials.load_key() or ""
        except Exception:
            saved_key = ""
        if saved_key:
            self.api_edit.setText(saved_key)
        layout.addWidget(self.api_edit)
        self.key_warning = None
        self.applied_key = None   # проверенный ключ — применится сразу, даже без сохранения
        self.code_row = QWidget()
        cl = QVBoxLayout(self.code_row); cl.setContentsMargins(0, 0, 0, 0)
        cl.addWidget(self._L("Код из Telegram (6 цифр)"))
        self.code_edit = QLineEdit(); self.code_edit.setMaxLength(6)
        cl.addWidget(self.code_edit)
        self.code_row.setVisible(False)
        layout.addWidget(self.code_row)
        self.remember_chk = QCheckBox(t("Запомнить меня"))
        self.remember_chk.setChecked(True)
        layout.addWidget(self.remember_chk)
        self.msg = QLabel(""); layout.addWidget(self.msg)
        self.btn = QPushButton(t("Войти")); self.btn.clicked.connect(self._go)
        self.pass_edit.returnPressed.connect(self._go)   # Enter — войти
        self.code_edit.returnPressed.connect(self._go)   # Enter — код 2FA
        layout.addWidget(self.btn)
        if self._resume:
            # Возобновление после тихого входа: пароль уже принят, спрашиваем только код
            self.pass_row.setVisible(False)
            self.code_row.setVisible(True)
            self.btn.setText(t("Подтвердить код"))
            self.msg.setText(t("Введите код из Telegram — логин и пароль уже приняты."))

    def _toggle_pass_visible(self, on):
        """Показать/скрыть пароль; надпись и жёлтая подсветка — явное состояние."""
        self.pass_edit.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password)
        self.eye_btn.setText(t("Скрыть") if on else t("Показать"))
        self.eye_btn.setStyleSheet("background: #ffc107; color: #212529;" if on else "")

    def _L(self, key, html=False):
        """QLabel, зарегистрированный для живой перестройки языка."""
        lb = QLabel((f"<b>{t(key)}</b>") if html else t(key))
        self._tr.append((lb, key, html))
        return lb

    def _pick_login(self, btn, code):
        """Клик переключателя в окне входа: живая перестройка БЕЗ перезапуска —
        введённые логин/пароль/API сохраняются (основная боль юзера: «два раза
        вводить» после перезапуска)."""
        if i18n.lang() == code:
            return
        i18n.set_lang(code)
        self._retranslate()

    def _retranslate(self):
        """Перевести все элементы окна входа на текущий язык."""
        self.setWindowTitle(f"{t('Вход — Fracture App Desktop')} {APP_BUILD}")
        for lb, key, html in self._tr:
            lb.setText((f"<b>{t(key)}</b>") if html else t(key))
        for r, c, key in getattr(self, "_tr_hdr", []):
            it = self._ex_tbl.item(r, c)
            if it is not None:
                it.setText(t(key))
        self.api_edit.setPlaceholderText(t("fra_… — можно вписать сразу; проверим при входе"))
        self.remember_chk.setText(t("Запомнить меня"))
        self.btn.setText(t("Подтвердить код") if self._stage == "code" else t("Войти"))
        self.eye_btn.setText(t("Скрыть") if self.eye_btn.isChecked() else t("Показать"))
        for b in self.findChildren(QPushButton):
            if b.text() in ("RU", "EN"):
                on = (b.text() == "RU") == (i18n.lang() == "ru")
                b.setChecked(on)
                b.setStyleSheet("font-weight:700;" if on else "")

    def _go(self):
        if self._stage == "code":
            try:
                self._api.login_2fa(self.user_edit.text().strip(), self.code_edit.text().strip())
            except client_mod.ApiError as e:
                self.msg.setText(str(e)); return
            if self._resume:
                # Тихий вход прошёл 2FA: выдать и сохранить API-ключ (если сервер позволяет)
                if not self.remember_chk.isChecked():
                    try:
                        credentials.delete_login()
                    except Exception:
                        pass
                try:
                    k = self._api.issue_key("Fracture App Desktop")
                    credentials.store_key(k)
                    self.applied_key = k
                except Exception:
                    pass
        else:
            self._api = client_mod.ApiClient(self.base_edit.text().strip(),
                                             cfg_mod.get_device_id(), cfg_mod.fingerprint_hash())
            try:
                d = self._api.login(self.user_edit.text().strip(), self.pass_edit.text())
            except client_mod.ApiError as e:
                self.msg.setText(str(e)); return
            # Запомнить логин/пароль — только по галочке «Запомнить меня»
            if self.remember_chk.isChecked():
                try:
                    credentials.store_login(self.user_edit.text().strip(), self.pass_edit.text())
                    _startup_log(f"вход: логин '{self.user_edit.text().strip()}' сохранён (запомнить меня)")
                except Exception as e:
                    _startup_log(f"вход: НЕ удалось сохранить логин: {e}")
            else:
                try:
                    credentials.delete_login()
                except Exception:
                    pass
                _startup_log("вход: галочка «Запомнить меня» выключена — логин не сохранён")
            if d.get("two_factor_required"):
                self._stage = "code"
                self.pass_row.setVisible(False)
                self.code_row.setVisible(True)
                self.btn.setText(t("Подтвердить код"))
                self.msg.setText(t("Код отправлен в Telegram."))
                return
        # API-ключ (необязательный): если введён — проверим и сохраним, как в
        # «Настройках» -> «Применить». Ошибочный ключ вход НЕ блокирует.
        key = self.api_edit.text().strip()
        if key:
            probe = client_mod.ApiClient(self.base_edit.text().strip(),
                                         cfg_mod.get_device_id(), cfg_mod.fingerprint_hash())
            probe.set_key(key)
            try:
                probe.activate_key()
                probe.me_limits()
            except client_mod.ApiError as e:
                self.key_warning = f"{t('API-ключ не принят')}: {e}"
            else:
                # Ключ принят — он будет применён сразу, даже если сохранение не удастся
                self.applied_key = key
                try:
                    credentials.store_key(key)
                except Exception:
                    self.key_warning = t("Ключ принят, но не сохранён для следующего запуска.")
        cfg = cfg_mod.load_config()
        cfg["base_url"] = self.base_edit.text().strip()
        cfg["username"] = self.user_edit.text().strip()
        cfg_mod.save_config(cfg)
        self.accept()


class SessionDialog(QDialog):
    """Создание/редактирование сессии — те же поля, что в sessionModal сайта:
    название, материал/марка стали, нагрузка P, единицы, заметки."""

    def __init__(self, api, session: dict = None, parent=None):
        super().__init__(parent)
        self.api = api
        self.session = session
        self.setWindowTitle(t("Редактировать сессию") if session else t("Новая сессия"))
        self.resize(480, 470)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(t("Название *")))
        self.name_edit = QLineEdit(session.get("name", "") if session else "")
        lay.addWidget(self.name_edit)
        lay.addWidget(QLabel(t("Материал / марка стали")))
        self.material_edit = QLineEdit((session.get("material") or "") if session else "")
        lay.addWidget(self.material_edit)
        row = QHBoxLayout()
        row.addWidget(QLabel(t("Нагрузка P (по умолчанию для строк):")))
        self.p_edit = QLineEdit()
        pv = session.get("p_value") if session else None
        if pv is not None:
            self.p_edit.setText(str(pv))
        self.p_edit.setPlaceholderText(t("например 1"))
        row.addWidget(self.p_edit, stretch=1)
        row.addWidget(QLabel(t("Ед.:")))
        self.unit_combo = QComboBox()
        self.unit_combo.addItems(["kgf", "gf", "N"])
        cur = session.get("p_unit") if session else "kgf"
        self.unit_combo.setCurrentText(cur if cur in ("kgf", "gf", "N") else "kgf")
        row.addWidget(self.unit_combo)
        lay.addLayout(row)
        lay.addWidget(QLabel(t("Заметки")))
        self.notes_edit = QPlainTextEdit()
        self.notes_edit.setPlainText((session.get("notes") or "") if session else "")
        self.notes_edit.setMaximumHeight(90)
        lay.addWidget(self.notes_edit)
        self.msg = QLabel("")
        self.msg.setStyleSheet("color:#dc3545;")
        lay.addWidget(self.msg)
        btns = QHBoxLayout()
        b = QPushButton(t("Сохранить")); b.clicked.connect(self._save); btns.addWidget(b)
        c = QPushButton(t("Отмена")); c.clicked.connect(self.reject); btns.addWidget(c)
        lay.addLayout(btns)

    def p_value(self):
        try:
            return float(self.p_edit.text().replace(",", "."))
        except ValueError:
            return None

    def p_unit(self) -> str:
        return self.unit_combo.currentText()

    def _save(self):
        name = self.name_edit.text().strip()
        if not name:
            self.msg.setText(t("Введите название сессии."))
            return
        try:
            if self.session:
                self.api.update_session(self.session["id"], name,
                                        self.material_edit.text().strip(),
                                        self.p_value(), self.p_unit(),
                                        self.notes_edit.toPlainText().strip())
            else:
                self.api.create_session(name, self.material_edit.text().strip(),
                                        self.p_value(), self.p_unit(),
                                        self.notes_edit.toPlainText().strip())
        except client_mod.ApiError as e:
            self.msg.setText(str(e)); return
        self.accept()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and e.modifiers() & Qt.ControlModifier:
            self._save()   # Ctrl+Enter — сохранить
            return
        super().keyPressEvent(e)


class ProfileDialog(QDialog):
    """Профиль — тот же функционал, что и /profile на сайте: данные аккаунта,
    продвинутый режим + формулы K1c, лимиты, язык, ввод API-ключа, выход."""

    K1C_GROUPS = [("Palmqvist", ["casellas", "palmqvist", "shetty", "niihara"]),
                  ("Median", ["anstis", "evans_charles", "tanaka", "nmh"]),
                  ("Любой тип", ["lankford"])]
    K1C_NAMES = {"casellas": "Casellas", "palmqvist": "Palmqvist", "shetty": "Shetty",
                 "niihara": "Niihara", "anstis": "Anstis", "evans_charles": "Evans–Charles",
                 "tanaka": "Tanaka", "nmh": "NMH", "lankford": "Lankford"}

    def __init__(self, api: client_mod.ApiClient, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("Профиль — Fracture App Desktop"))
        self.resize(680, 760)
        self._api = api
        self._me = {}
        _inner = QWidget()
        layout = QVBoxLayout(_inner)
        _scroll = QScrollArea(self); _scroll.setWidgetResizable(True); _scroll.setWidget(_inner)
        _outer = QVBoxLayout(self); _outer.addWidget(_scroll)
        layout.addWidget(QLabel(f"<b>{t('Данные аккаунта')}</b>"))
        self.info = QLabel("…"); layout.addWidget(self.info)
        for label, attr in [("ФИО", "full_name"), ("Email", "email"),
                            ("Организация", "organization"), ("Должность", "position")]:
            layout.addWidget(QLabel(t(label)))
            e = QLineEdit(); e.setProperty("field", attr); layout.addWidget(e)
            setattr(self, "f_" + attr, e)
        b = QPushButton(t("Сохранить контактные данные")); b.clicked.connect(self._save_contact)
        layout.addWidget(b)
        layout.addWidget(QLabel(f"<b>{t('Продвинутый режим')}</b>"))
        self.adv_chk = QCheckBox(t("Продвинутый пользователь (режим Б: анализ с масками)"))
        layout.addWidget(self.adv_chk)
        layout.addWidget(QLabel(f"<b>{t('Формулы трещиностойкости K1c')}</b>"))
        self.k1c_checks = {}
        for title, keys in self.K1C_GROUPS:
            layout.addWidget(QLabel(f"— {t(title)} —"))
            for k in keys:
                c = QCheckBox(f"{self.K1C_NAMES[k]} ({k})")
                layout.addWidget(c)
                self.k1c_checks[k] = c
        b = QPushButton(t("Сохранить режим и формулы")); b.clicked.connect(self._save_settings)
        layout.addWidget(b)
        layout.addWidget(QLabel(f"<b>{t('Лимиты')}</b>"))
        self.limits_lbl = QLabel("…"); layout.addWidget(self.limits_lbl)
        b = QPushButton(t("Обновить лимиты")); b.clicked.connect(self._load_limits)
        layout.addWidget(b)
        layout.addWidget(QLabel("<b>Язык / Language</b>"))
        from PySide6.QtWidgets import QComboBox
        self.lang_combo = QComboBox()
        self.lang_combo.addItems(["Русский (ru)", "English (en)"])
        self.lang_combo.currentIndexChanged.connect(self._on_language)
        layout.addWidget(self.lang_combo)
        layout.addWidget(QLabel(f"<b>{t('Смена пароля')}</b>"))
        self.pw_old = QLineEdit(); self.pw_old.setEchoMode(QLineEdit.Password)
        self.pw_old.setPlaceholderText(t("Старый пароль"))
        layout.addWidget(self.pw_old)
        self.pw_new = QLineEdit(); self.pw_new.setEchoMode(QLineEdit.Password)
        self.pw_new.setPlaceholderText(t("Новый пароль"))
        layout.addWidget(self.pw_new)
        self.pw_new2 = QLineEdit(); self.pw_new2.setEchoMode(QLineEdit.Password)
        self.pw_new2.setPlaceholderText(t("Повторите новый пароль"))
        layout.addWidget(self.pw_new2)
        b = QPushButton(t("Сменить пароль")); b.clicked.connect(self._change_password)
        layout.addWidget(b)
        layout.addWidget(QLabel(f"<b>{t('API-ключ')}</b>"))
        self.key_edit = QLineEdit(); self.key_edit.setEchoMode(QLineEdit.Password)
        self.key_edit.setPlaceholderText(t("fra_… — вставьте ключ из профиля сайта"))
        try:
            self.key_edit.setText(credentials.load_key() or "")
        except Exception:
            pass
        layout.addWidget(self.key_edit)
        b = QPushButton(t("Применить")); b.clicked.connect(self._save_api)
        layout.addWidget(b)
        out = QPushButton(t("Выйти")); out.clicked.connect(self._logout)
        layout.addWidget(out)
        self.msg = QLabel(""); layout.addWidget(self.msg)
        self._load()

    def _load(self):
        try:
            self._me = self._api.me()
        except client_mod.ApiError as e:
            self.msg.setText(str(e)); return
        m = self._me
        self.info.setText(t("Логин: {u}   Роль: {r}   Статус: {s}   Зарегистрирован: {d}",
                            u=m.get("username", ""), r=m.get("role", ""),
                            s=m.get("status", ""), d=m.get("created_at", "—")))
        self.f_full_name.setText(m.get("full_name") or "")
        self.f_email.setText(m.get("email") or "")
        self.f_organization.setText(m.get("organization") or "")
        self.f_position.setText(m.get("position") or "")
        self.adv_chk.setChecked(bool(m.get("advanced_user")))
        selected = set(m.get("k1c_formulas") or ["anstis", "niihara"])
        for k, c in self.k1c_checks.items():
            c.setChecked(k in selected)
        self.lang_combo.blockSignals(True)   # программная установка — не триггерить _on_language
        self.lang_combo.setCurrentIndex(1 if m.get("language") == "en" else 0)
        self.lang_combo.blockSignals(False)
        self._load_limits()

    def _load_limits(self):
        try:
            d = self._api.me_limits()
            self.limits_lbl.setText(t("Фото за сегодня: {a} / {b}   Параллельные анализы: {c} / {d}   Пачка: ≤ {e} файлов",
                                      a=d.get("photos_today"), b=d.get("daily_limit"),
                                      c=d.get("parallel_now"), d=d.get("parallel_max"),
                                      e=d.get("batch_max")))
        except client_mod.ApiError as e:
            self.limits_lbl.setText(str(e))

    def _save_contact(self):
        try:
            self._api.update_profile(self.f_full_name.text(), self.f_email.text(),
                                     self.f_organization.text(), self.f_position.text())
            self.msg.setText(t("Контактные данные сохранены."))
        except client_mod.ApiError as e:
            self.msg.setText(str(e))

    def _save_settings(self):
        try:
            self._api.set_settings(self.adv_chk.isChecked(),
                                  [k for k, c in self.k1c_checks.items() if c.isChecked()])
            self.msg.setText(t("Сохранено."))
            # Закрыть диалог — open_settings перезагрузит таблицу с новыми
            # формулами. Без этого «сохранено», но колонки не меняются, пока
            # диалог открыт (жалоба: «нажал сохранить — колонки не появились»).
            from PySide6.QtCore import QTimer
            QTimer.singleShot(500, self.accept)
        except client_mod.ApiError as e:
            self.msg.setText(str(e))

    def _on_language(self, idx):
        """Язык профиля = язык ПРИЛОЖЕНИЯ + языка САЙТА (раньше только сайт —
        отсюда вопрос юзера «смысл кнопки?»). Перестройка главного окна —
        после закрытия профиля (open_settings сравнивает _build_lang)."""
        code = "en" if idx == 1 else "ru"
        try:
            self._api.set_language(code)
        except client_mod.ApiError:
            pass
        i18n.set_lang(code)
        self.msg.setText(t("Язык сохранён. Главное окно перестроится после закрытия профиля."))

    def _change_password(self):
        if self.pw_new.text() != self.pw_new2.text():
            self.msg.setText(t("Новые пароли не совпадают.")); return
        try:
            self._api.change_password(self.pw_old.text(), self.pw_new.text())
            self.msg.setText(t("Пароль изменён. Все сессии на других устройствах отозваны."))
        except client_mod.ApiError as e:
            self.msg.setText(str(e))

    def _save_api(self):
        key = self.key_edit.text().strip()
        if not key:
            self.msg.setText(t("Введите API-ключ.")); return
        api = client_mod.ApiClient(self._api.base_url, self._api.device_id, self._api.fingerprint)
        api.set_key(key)
        try:
            api.activate_key()
            api.me_limits()
        except client_mod.ApiError as e:
            self.msg.setText(str(e)); return
        try:
            credentials.store_key(key)
        except Exception:
            self.msg.setText(t("Ключ применён, но не сохранён для следующего запуска."))
        self._api.set_key(key)
        self.accept()

    def _logout(self):
        try:
            credentials.delete_key()
        except Exception:
            pass
        cfg = cfg_mod.load_config(); cfg.pop("username", None); cfg_mod.save_config(cfg)
        self.accept()
        if self.parent() is not None:
            self.parent().close()


class ZoomLabel(QLabel):
    """Фото, которое можно увеличить: клик — полностраничный просмотр."""
    clicked = Signal()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()


class ZoomPixmapWidget(QWidget):
    """Фото с лупой: колесо/кнопки увеличивают К ЦЕНТРУ кадра (точка под центром
    остаётся на месте), перетаскивание двигает фото."""

    changed = Signal()

    def __init__(self, pix: QPixmap, parent=None):
        super().__init__(parent)
        self.pix = pix
        self.zoom = 1.0
        self.pan = QPoint(0, 0)
        self._drag = None
        self.setMinimumSize(480, 380)
        self.setMouseTracking(True)
        self._refit()

    def _refit(self):
        """Вписать всё фото в виджет и отцентровать."""
        if self.pix.isNull():
            return
        self.zoom = min(self.width() / max(1, self.pix.width()),
                        self.height() / max(1, self.pix.height()))
        self.pan = QPoint(int((self.width() - self.pix.width() * self.zoom) / 2),
                          int((self.height() - self.pix.height() * self.zoom) / 2))
        self.update()
        self.changed.emit()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._refit()

    def zoom_at(self, factor, cx=None, cy=None):
        """Приблизить к точке (cx, cy) — по умолчанию центр кадра:
        точка изображения под центром остаётся на месте (не к левому верхнему углу)."""
        if self.pix.isNull():
            return
        cx = self.width() / 2.0 if cx is None else cx
        cy = self.height() / 2.0 if cy is None else cy
        ix = (cx - self.pan.x()) / self.zoom
        iy = (cy - self.pan.y()) / self.zoom
        self.zoom = max(0.05, min(16.0, self.zoom * factor))
        self.pan = QPoint(int(cx - ix * self.zoom), int(cy - iy * self.zoom))
        self.update()
        self.changed.emit()

    def zoom_to(self, z):
        """Фиксированный масштаб + фото по центру."""
        if self.pix.isNull():
            return
        self.zoom = max(0.05, min(16.0, z))
        self.pan = QPoint(int((self.width() - self.pix.width() * self.zoom) / 2),
                          int((self.height() - self.pix.height() * self.zoom) / 2))
        self.update()
        self.changed.emit()

    def wheelEvent(self, e):
        self.zoom_at(1.25 if e.angleDelta().y() > 0 else 1 / 1.25)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.position().toPoint()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            d = e.position().toPoint() - self._drag
            self.pan += d
            self._drag = e.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, e):
        self._drag = None

    def paintEvent(self, e):
        if self.pix.isNull():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform, self.zoom <= 1.0)
        p.translate(self.pan)
        p.scale(self.zoom, self.zoom)
        p.drawPixmap(0, 0, self.pix)


class ImagePreviewDialog(QDialog):
    """Полноразмерное фото с лупой: колесо/кнопки — приближение к центру кадра,
    перетаскивание — сдвиг; Esc или «✕ Закрыть» — выход."""

    def __init__(self, pix: QPixmap, title: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle(title or t("Фото"))
        self.resize(960, 760)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.view = ZoomPixmapWidget(pix)
        top.addWidget(QLabel(t("Лупа:")))
        for text, slot in [("🔍−", lambda: self.view.zoom_at(1 / 1.25)),
                           (t("⛶ Вписать"), self.view._refit),
                           ("100%", lambda: self.view.zoom_to(1.0)),
                           ("🔍+", lambda: self.view.zoom_at(1.25))]:
            b = QPushButton(text)
            b.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            b.clicked.connect(slot)
            top.addWidget(b)
        self.zoom_lbl = QLabel("100%")
        self.zoom_lbl.setMinimumWidth(44)
        top.addWidget(self.zoom_lbl)
        top.addStretch(1)
        close = QPushButton(t("✕ Закрыть"))
        close.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        close.clicked.connect(self.accept)
        top.addWidget(close)
        lay.addLayout(top)
        lay.addWidget(self.view, stretch=1)
        hint = QLabel(t("Колесо — приближение к центру кадра; перетаскивание — сдвиг фото; Esc — закрыть"))
        hint.setStyleSheet("color:#6c757d;")
        lay.addWidget(hint)
        self.view.changed.connect(self._sync_zoom_lbl)
        self._sync_zoom_lbl()

    def _sync_zoom_lbl(self):
        self.zoom_lbl.setText(f"{int(self.view.zoom * 100)}%")

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Escape:
            self.accept()
        elif k in (Qt.Key_Plus, Qt.Key_Equal):
            self.view.zoom_at(1.25)      # + — приближить
        elif k == Qt.Key_Minus:
            self.view.zoom_at(1 / 1.25)  # - — отдалить
        elif k == Qt.Key_0:
            self.view.zoom_to(1.0)       # 0 — 100%
        elif k == Qt.Key_F:
            self.view._refit()           # F — вписать
        else:
            super().keyPressEvent(e)


class DetailsDialog(QDialog):
    """«Подробнее» по строке (правка 2026-12-28, как галерея сайта):
    заглавие с именем файла, фото СЕТКОЙ 2×2 с цветными подписями, клик —
    полноэкранный просмотр с лупой. «Трещины+отпечаток» — с точками U1–U4,
    L1–L4 и линиями трещин; «Шкала + цифра» — обрезанный кадр с красной линией
    шкалы, под ним «Распознано: X µm» (голубым, как на сайте). Изображения
    берутся из кэша превью сервера (/api/samples/{id}/preview — тот же источник,
    что у галереи сайта), фолбэк — эндпоинт /image. Таблица измерений и нижние
    кнопки убраны — дублируют главное окно и редактор масок."""

    PANELS = [("Оригинал", "original", "original", "#0d6efd"),
              ("Трещины+отпечаток", "cracks_ann", "annotated", "#dc3545"),
              ("Шкала + цифра", "scale_crop", "scale", "#198754"),
              ("Финальный оверлей", "overlay", "overlay_ai", "#6f42c1")]

    def __init__(self, api: client_mod.ApiClient, row: dict, parent=None):
        super().__init__(parent)
        self.api = api
        self.row = row
        self.setWindowTitle(t("Подробнее"))
        self.resize(1000, 800)
        layout = QVBoxLayout(self)
        title = QLabel(f"📄 {row.get('filename', '')}")
        title.setStyleSheet("font-size:16px; font-weight:800;")
        title.setWordWrap(True)
        layout.addWidget(title)
        sub = QLabel(f"sample_id: {row.get('sample_id') or '—'}   •   {t('клик по фото — увеличить с лупой')}")
        sub.setStyleSheet("color:#6c757d; font-size:0.9em;")
        layout.addWidget(sub)
        grid = QGridLayout()
        grid.setSpacing(14)
        self._lbls = {}
        self._ocr_lbl = None
        for idx, (cap, key, img_type, color) in enumerate(self.PANELS):
            cell = QVBoxLayout()
            cell.setSpacing(4)
            cap_lbl = QLabel(t(cap))
            cap_lbl.setAlignment(Qt.AlignCenter)
            cap_lbl.setStyleSheet(f"color:{color}; font-weight:700; font-size:12.5px;")
            cell.addWidget(cap_lbl)
            lbl = ZoomLabel("…")
            lbl.setFixedSize(300, 300)
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setCursor(Qt.PointingHandCursor)
            lbl.setStyleSheet("border:1px solid #dee2e6; border-radius:8px; background:#f8f9fa;")
            lbl.clicked.connect(lambda l=lbl: self._zoom_in(l))
            cell.addWidget(lbl, alignment=Qt.AlignCenter)
            self._lbls[key] = lbl
            if key == "scale_crop":
                # «Распознано: X µm» — как mod-ocr-text на сайте (голубой, жирный)
                self._ocr_lbl = QLabel("")
                self._ocr_lbl.setAlignment(Qt.AlignCenter)
                self._ocr_lbl.setStyleSheet("color:#0dcaf0; font-size:1.05em; font-weight:700;")
                cell.addWidget(self._ocr_lbl)
            grid.addLayout(cell, idx // 2, idx % 2)
        layout.addLayout(grid)
        layout.addStretch(1)
        try:
            prev = self.api.preview(self.row["sample_id"])
        except Exception:
            prev = None
        anns = (prev or {}).get("annotated_images") or {}
        for cap, key, img_type, color in self.PANELS:
            self._load_one(key, img_type, prev, anns)
        ocr = (prev or {}).get("ocr_text")
        if ocr is None:
            ocr = self.row.get("ocr_text")
        if self._ocr_lbl is not None and ocr is not None and str(ocr) != "":
            self._ocr_lbl.setText(t("Распознано: {ocr} µm", ocr=ocr))

    def _load_one(self, key, img_type, prev, anns):
        lbl = self._lbls[key]
        try:
            data = None
            if key == "overlay":
                # «Финальный оверлей» — полноразмерный annotated с маркерами
                # U1–U4 и L1–L4: превью-оверлей строится из 512 px, на нём точки
                # не различимы (правка пользователя 2026-12-28). Фолбэки:
                # overlay_b64 строки -> превью-оверлей -> /image overlay_ai.
                try:
                    data = self.api.sample_image(self.row["sample_id"], "annotated")
                except Exception:
                    data = None
                if not data and self.row.get("overlay_b64"):
                    data = base64.b64decode(self.row["overlay_b64"])
                if not data:
                    data = base64.b64decode(anns.get("overlay") or "")
            elif prev:
                if key == "original":
                    data = base64.b64decode(prev.get("original") or "")
                elif key == "cracks_ann":
                    data = base64.b64decode(anns.get("cracks") or "")
                elif key == "scale_crop":
                    data = base64.b64decode(anns.get("scale_crop") or "")
                elif key == "overlay":
                    data = base64.b64decode(anns.get("overlay") or "")
            if not data:
                data = self.api.sample_image(self.row["sample_id"], img_type)
            pix = QPixmap()
            pix.loadFromData(data)
            if pix.isNull():
                raise ValueError("пустое изображение")
            lbl._full = pix
            lbl.setPixmap(pix.scaled(292, 292, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        except Exception:
            lbl._full = None
            lbl.setText(t("не удалось загрузить"))

    def _zoom_in(self, lbl):
        pix = getattr(lbl, "_full", None)
        if pix is not None and not pix.isNull():
            ImagePreviewDialog(pix, t("Подробнее — {name}", name=self.row.get("filename", "")), self).exec()


class MainWindow(QWidget):
    # Базовые колонки — порядок ячеек как в главной таблице сайта; размерности —
    # как в заголовках сайта. K1c-колонки добавляются ДИНАМИЧЕСКИ по формулам
    # профиля (self._formulas), как renderK1cHeaders() на сайте.
    BASE_COLS = ["✓", "№", "Файл", "P (кгс)", "E (ГПа)", "d1 (мкм)", "d2 (мкм)", "d_ср (мкм)",
                 "l1 (мкм)", "l2 (мкм)", "l3 (мкм)", "l4 (мкм)", "l_ср (мкм)",
                 "Шкала (мкм)", "HV (кгс/мм²)"]

    def __init__(self, api: client_mod.ApiClient):
        super().__init__()
        self.api = api
        self._build_lang = i18n.lang()   # язык при постройке — для сравнения после профиля
        # Формулы K1c из профиля /api/me (дефолт — как на сайте: Anstis + Niihara)
        self._formulas = list(calculator.DEFAULT_K1C_FORMULAS)
        self.COLS = list(MainWindow.BASE_COLS) + self._k1c_headers()   # экземпляр: заголовок «P» зависит от единиц
        self.rows = []          # dict на строку таблицы (sample_id, d/l, P, E, overlay_b64)
        self.pending_files = []
        self.setWindowTitle(f"Fracture App Desktop {APP_BUILD}")
        self.setMinimumSize(900, 560)
        self.resize(1280, 720)
        outer = QVBoxLayout(self)
        self._root = QWidget()
        layout = QVBoxLayout(self._root)
        layout.addLayout(self._header())
        body = QHBoxLayout()
        body.addWidget(self._left_panel())
        body.addWidget(self._center_panel(), stretch=2)
        body.addWidget(self._right_panel(), stretch=1)
        layout.addLayout(body)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._root)
        outer.addWidget(scroll)
        self.setAcceptDrops(True)
        # Дочерние виджеты (скролл-область, таблицы, списки, поля) по умолчанию
        # глотают перетаскивание файлов — выключаем им DnD, чтобы сброс фото
        # в любом месте окна доходил до MainWindow и запускал анализ
        scroll.setAcceptDrops(False)
        scroll.viewport().setAcceptDrops(False)
        for t in (QTableWidget, QListWidget, QTextEdit, QPlainTextEdit, QLineEdit):
            for ch in self.findChildren(t):
                ch.setAcceptDrops(False)
        self.failed = []
        self.sessions = []
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self.load_sessions)
        QTimer.singleShot(0, self._reload_formulas)   # K1c-колонки — по формулам профиля

    # --- шапка, как на сайте: скруглённый логотип + жирный заголовок (единый блок,
    #     не «ездит» при изменении размера) + компактные кнопки + пользователь справа ---
    def _header(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        brand = QWidget()
        bl = QHBoxLayout(brand)
        bl.setContentsMargins(0, 0, 0, 0); bl.setSpacing(8)
        logo_path = asset_path("logo.png")
        if os.path.isfile(logo_path):
            pix = QPixmap(logo_path).scaled(34, 34, Qt.KeepAspectRatio,
                                            Qt.SmoothTransformation)
            logo_lbl = QLabel(); logo_lbl.setPixmap(rounded_pixmap(pix, 9))
            bl.addWidget(logo_lbl)
        title = QLabel("Fracture App Desktop")
        title.setStyleSheet("font-size:17px; font-weight:800; color:#0d6efd;")
        bl.addWidget(title)
        bar.addWidget(brand)
        compact = "QPushButton { padding: 5px 10px; font-size: 9.5pt; }"
        for text, path in [(t("Приложение"), None), (t("🎨 Дорисовка"), "/retouch"),
                           (t("❓ Помощь"), "/help")]:
            b = QPushButton(text)
            b.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)  # ширина — по содержимому
            b.setStyleSheet(compact)
            if path is None:
                b.setEnabled(False)  # текущая вкладка
            elif path == "/retouch":
                b.clicked.connect(self.open_retouch)
            elif path == "/help":
                b.clicked.connect(self.open_help)
            else:
                b.clicked.connect(lambda p=path: self.open_web(p))
            bar.addWidget(b)
        bar.addStretch(1)
        user_btn = QPushButton("👤 " + cfg_mod.load_config().get("username", ""))
        user_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        user_btn.setStyleSheet(compact)
        user_btn.clicked.connect(self.open_settings); bar.addWidget(user_btn)
        # Переключатель языка 🌐 RU|EN — правый край шапки (заказ 2026-12-29);
        # живая смена: перестройка окна на месте, без перезапуска процесса
        bar.addLayout(_lang_switcher(on_pick=self._pick_main))
        return bar

    def _pick_main(self, btn, code):
        """Живая смена языка на главной странице: перестроить окно НА МЕСТЕ —
        новый экземпляр MainWindow с тем же api показывается, старый закрывается.
        Перезапуск процесса НЕ используется (onefile + os.execv = TLS-краш).
        Данные на сервере: новое окно само перезагрузит сессии и таблицу в фоне;
        выделение строки и прокрутка не сохраняются."""
        if i18n.lang() == code:
            return
        i18n.set_lang(code)
        self._rebuild_window()

    def _rebuild_window(self):
        """Перестроить главное окно на месте. Если перестройка не удалась —
        ЗАКРЫТЬ окно (заказ юзера -21: «если само не может открыться, пусть
        хотя бы закрывается само»): старый UI на неверном языке бесполезен."""
        global MAIN_WINDOW
        try:
            new_w = MainWindow(self.api)
            MAIN_WINDOW = new_w
            new_w.show()
            self.close()
        except Exception:
            import traceback
            _startup_log("язык: перестройка окна не удалась:\n" + traceback.format_exc()[-800:])
            self.close()

    def open_help(self):
        from help_dialog import HelpDialog
        HelpDialog(self.api, self).exec()

    def open_retouch(self):
        """Дорисовка внутри приложения: список образцов, холст, сохранение,
        пересчёт CV, переанализ ИИ, число шкалы — как на сайте."""
        from retouch import RetouchDialog
        sid = None
        if hasattr(self, "rows") and self.table.currentRow() >= 0:
            sid = self.rows[self.table.currentRow()].get("sample_id")
        try:
            RetouchDialog(self.api, sid or "", self).exec()
        except Exception:
            import traceback
            _startup_log("дорисовка: не открылась:\n" + traceback.format_exc()[-1200:])
            QMessageBox.critical(self, t("Дорисовка"),
                                 t("Не удалось открыть дорисовку. Повторите запрос; "
                                   "если ошибка повторяется — напишите в поддержку: hv_k1c@bk.ru"))

    def open_web(self, path: str):
        import webbrowser
        webbrowser.open(self.api.base_url.rstrip("/") + path)

    def logout(self):
        try:
            credentials.delete_key()
        except Exception:
            pass
        cfg = cfg_mod.load_config(); cfg.pop("username", None); cfg_mod.save_config(cfg)
        self.close()

    # --- колонка 1: сессии и параметры ---
    def _left_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.addWidget(QLabel(t("Сессии")))
        self.session_list = QListWidget()
        self.session_list.currentRowChanged.connect(self._on_session_selected)
        layout.addWidget(self.session_list)
        b = QPushButton(t("+ Новая сессия")); b.clicked.connect(self.new_session)
        layout.addWidget(b)
        row_btns = QHBoxLayout()
        b = QPushButton(t("Изменить")); b.clicked.connect(self.edit_session); row_btns.addWidget(b)
        b = QPushButton(t("Удалить")); b.clicked.connect(self.delete_session); row_btns.addWidget(b)
        layout.addLayout(row_btns)
        layout.addStretch(1)
        return panel

    # --- колонка 2: загрузка над таблицей + таблица + неудачные файлы ---
    def _center_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        top = QHBoxLayout()
        b = QPushButton(t("📁 Добавить фото")); b.clicked.connect(self.add_files)
        top.addWidget(b)
        b = QPushButton(t("Выбрать все")); b.clicked.connect(self._toggle_all)
        top.addWidget(b)
        b = QPushButton(t("Загрузить маски")); b.clicked.connect(self.add_masks)
        top.addWidget(b)
        from PySide6.QtWidgets import QComboBox
        self.export_fmt = QComboBox()
        self.export_fmt.addItems(["xlsx_values", "xlsx_formulas", "csv", "txt"])
        top.addWidget(self.export_fmt)
        b = QPushButton(t("Экспорт (сервер)")); b.clicked.connect(self.export)
        top.addWidget(b)
        top.addWidget(QLabel(t("Перетаскивайте фото сюда — анализ запускается сразу.")))
        layout.addLayout(top)
        # Полоса неудачных файлов: видна только когда есть что повторить
        self.failed_bar = QWidget()
        fb = QHBoxLayout(self.failed_bar)
        fb.addWidget(QLabel(t("Не удалось:")))
        self.failed_list = QLabel("—"); self.failed_list.setWordWrap(True)
        fb.addWidget(self.failed_list, stretch=1)
        b = QPushButton(t("Повторить")); b.clicked.connect(self.retry_failed)
        fb.addWidget(b)
        self.failed_bar.setVisible(False)
        layout.addWidget(self.failed_bar)
        params = QHBoxLayout()
        params.addWidget(QLabel("P:"))
        self.p_default = QSpinBox(); self.p_default.setMaximum(10000); self.p_default.setValue(1)
        self.p_default.setMinimumWidth(140); self.p_default.setMinimumHeight(32)
        self.p_default.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        params.addWidget(self.p_default)
        from PySide6.QtWidgets import QComboBox
        self.p_unit_combo = QComboBox(); self.p_unit_combo.addItems(["gf", "kgf", "N"])
        self.p_unit_combo.setCurrentIndex(1)  # kgf
        params.addWidget(self.p_unit_combo)
        params.addWidget(QLabel(t("E, ГПа:")))
        self.e_default = QSpinBox(); self.e_default.setMaximum(10000); self.e_default.setValue(200)
        self.e_default.setMinimumWidth(140); self.e_default.setMinimumHeight(32)
        self.e_default.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        params.addWidget(self.e_default)
        params.addStretch(1)
        layout.addLayout(params)
        self.status = QLabel("")
        if not getattr(self.api, "_key", None):
            self.status.setText(t("API-ключ не настроен — подключите API в профиле."))
        layout.addWidget(self.status)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels([t(c) for c in self.COLS])
        self.table.horizontalHeader().setSortIndicatorShown(False)
        self.table.horizontalHeader().sectionClicked.connect(self._sort_by_col)
        self._sort_col = None
        self._sort_desc = True
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.currentCellChanged.connect(self._on_row_selected)
        layout.addWidget(self.table)
        # Размерность в заголовке «P» следует за единицами (как thP на сайте)
        self.p_unit_combo.currentTextChanged.connect(self._on_p_unit_changed)
        self._on_p_unit_changed(self.p_unit_combo.currentText())
        return panel

    def _on_p_unit_changed(self, unit):
        """Заголовок колонки P — с текущей размерностью; все строки пересчитываются
        (как onUnitChange на сайте)."""
        names = {"gf": "гс", "kgf": "кгс", "N": "Н"}
        self.COLS[3] = f"P ({names.get(unit, unit)})"
        it = self.table.horizontalHeaderItem(3)
        if it is not None:
            it.setText(t(self.COLS[3]))
        for r in self.rows:
            r["unit"] = unit
        for i in range(len(self.rows)):
            self._fill_calc_cells(i)

    # --- колонка 3: фото (annotated) + кнопки под ним — как на сайте:
    #     «Подробнее», «🎨 Дорисовка» (именно этого изображения), «🗑 Удалить».
    #     Кнопки адаптивные: широкое окно — 3 в ряд, уже — 2+1, ещё уже — вертикально.
    def _right_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.addWidget(QLabel("Annotated"))
        self.preview = QLabel(t("Выберите строку — здесь будет annotated (overlay)."))
        self.preview.setFixedHeight(220); self.preview.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.preview)
        self.photo_btns = WrapButtons([(t("Подробнее"), self.show_details),
                                       (t("🎨 Дорисовка"), self.retouch_selected),
                                       (t("🗑 Удалить"), self.trash_selected)])
        layout.addWidget(self.photo_btns)
        layout.addStretch(1)
        return panel

    def _selected_row(self, what):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.rows):
            QMessageBox.information(self, what, t("Выберите строку таблицы."))
            return None, -1
        return self.rows[row], row

    def retouch_selected(self):
        """«Дорисовка» под фото — открывает дорисовку именно этого изображения."""
        r, _ = self._selected_row(t("Дорисовка"))
        if r is None:
            return
        sid = r.get("sample_id")
        if not sid:
            QMessageBox.information(self, t("Дорисовка"),
                                    t("У образца нет sample_id — дорисовка недоступна.")); return
        from retouch import RetouchDialog
        try:
            RetouchDialog(self.api, sid, self).exec()
        except Exception:
            import traceback
            _startup_log("дорисовка: не открылась:\n" + traceback.format_exc()[-1200:])
            QMessageBox.critical(self, t("Дорисовка"),
                                 t("Не удалось открыть дорисовку. Повторите запрос; "
                                   "если ошибка повторяется — напишите в поддержку: hv_k1c@bk.ru"))

    def trash_selected(self):
        """«Удалить» под фото — убирает выбранный образец в корзину (как trashSample на сайте)."""
        r, row = self._selected_row(t("Удалить"))
        if r is None:
            return
        sid = r.get("sample_id")
        if not sid:
            QMessageBox.information(self, t("Удалить"),
                                    t("У образца нет sample_id — удаление недоступно.")); return
        if QMessageBox.question(self, t("Удалить фото"),
                                t("Удалить «{f}» в корзину?", f=r.get("filename", ""))) != QMessageBox.Yes:
            return
        try:
            self.api.trash_sample(sid)
        except client_mod.ApiError as e:
            QMessageBox.critical(self, t("Удалить"), str(e)); return
        self.rows.pop(row)
        self._render()
        self.preview.setText(t("Выберите строку — здесь будет annotated (overlay)."))
        self.status.setText(t("Фото удалено в корзину."))

    def show_details(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.rows):
            QMessageBox.information(self, t("Подробнее"), t("Выберите строку таблицы."))
            return
        dlg = DetailsDialog(self.api, self.rows[row], self)
        dlg.exec()

    def open_settings(self):
        dlg = ProfileDialog(self.api, self)
        result = dlg.exec()
        # Смена языка в профиле (комбо) — живая перестройка окна НЕЗАВИСИМО от
        # Accepted/Cancelled: язык уже сохранён в config и на сервере
        if i18n.lang() != getattr(self, "_build_lang", i18n.lang()):
            self._rebuild_window()
            return
        if result == QDialog.Accepted:
            if getattr(self.api, "_key", None):
                self.status.setText(t("API подключён."))
                self.load_sessions()
                self._reload_formulas()   # формулы K1c — сразу в таблицу (жалоба: «ничего не поменялось»)
            else:
                self.status.setText(t("API-ключ не настроен — подключите API в профиле."))

    # --- сессии (с сайта, при первом включении подгружаются) ---
    def load_sessions(self):
        """Сессии грузим В ФОНЕ: сетевой запрос не должен висеть на GUI-потоке
        (при VPN/медленном сервере окно раньше подвисало на таймауте)."""
        self.status.setText(t("Загрузка сессий…"))
        self._bg(self.api.list_sessions, self._sessions_loaded, self._sessions_failed)

    def _bg(self, fn, on_done, on_fail=None):
        """Запустить fn в фоновом потоке; держим ссылку на поток до завершения."""
        alive = getattr(self, "_bg_alive", None)
        if alive is None:
            alive = self._bg_alive = []
        t = _BgThread(fn, self)
        if on_done is not None:
            t.done.connect(on_done)
        if on_fail is not None:
            t.failed.connect(on_fail)
        t.finished.connect(lambda tt=t: alive.remove(tt) if tt in alive else None)
        alive.append(t)
        t.start()

    def _sessions_loaded(self, sessions):
        self.sessions = sessions
        self.session_list.clear()
        for s in sessions:
            self.session_list.addItem(f"{s.get('name', '')} ({s.get('sample_count', 0)})")
        if sessions:
            self.session_list.setCurrentRow(0)

    def _sessions_failed(self, err):
        self.session_list.clear()
        self.session_list.addItem(t("API не подключён — подключите API в профиле."))
        self.status.setText(t("Сессии не загружены: {err}", err=err))

    def _on_session_selected(self, row):
        if row >= 0 and hasattr(self, "sessions") and row < len(self.sessions):
            s = self.sessions[row]
            if s.get("p_value") is not None:
                self.p_default.setValue(int(s["p_value"]))
            if s.get("p_unit") in ("gf", "kgf", "N"):
                self.p_unit_combo.setCurrentText(s["p_unit"])
            self._load_session_samples(s.get("id"))

    def _load_session_samples(self, session_id):
        """Клик по сессии — показать её прошлые картинки из таблицы на сайте.
        Загрузка в фоне; результат применяется только для последнего клика."""
        self._samples_token = getattr(self, "_samples_token", 0) + 1
        token = self._samples_token
        self.status.setText(t("Загрузка образцов сессии…"))
        self._bg(lambda: self.api.list_samples(session_id=session_id),
                 lambda samples: self._session_samples_loaded(token, samples),
                 self._session_samples_failed)

    def _session_samples_failed(self, err):
        self.status.setText(t("Не удалось загрузить образцы сессии: {err}", err=err))

    def _session_samples_loaded(self, token, samples):
        if token != getattr(self, "_samples_token", 0):
            return   # пользователь уже кликнул другую сессию — игнорируем устаревший ответ
        self.rows = []
        for r in samples:
            self.rows.append({
                "sample_id": r.get("sample_id"),
                "session_seq": r.get("session_seq"),
                "filename": os.path.basename(r.get("filename") or ""),
                "d1": r.get("d1"), "d2": r.get("d2"), "d_avg": r.get("d_avg"),
                **{f"l{i}": r.get(f"l{i}") for i in range(1, 5)},
                "l_avg": r.get("l_avg"), "ocr_text": r.get("ocr_text"),
                "issues": r.get("issues") or "", "overlay_b64": None,
                "P": float(r.get("p") if r.get("p") is not None else self.p_default.value()),
                "unit": self.p_unit_combo.currentText(),
                "E": float(r.get("e") if r.get("e") is not None else self.e_default.value()),
                "_hv": None,
            })
        # Пустую колонку «№» заполняем позиционными номерами — сортировка по номеру работает
        for i, r in enumerate(self.rows):
            if r.get("session_seq") is None:
                r["session_seq"] = i + 1
        self._render()
        self.status.setText(t("Сессия: {n} образцов.", n=len(self.rows)))

    def new_session(self):
        dlg = SessionDialog(self.api, None, self)
        if dlg.exec() == QDialog.Accepted:
            p = dlg.p_value()
            if p is not None:
                self.p_default.setValue(int(p))
            self.p_unit_combo.setCurrentText(dlg.p_unit())
            self.load_sessions()

    def edit_session(self):
        row = self.session_list.currentRow()
        if row < 0 or row >= len(getattr(self, "sessions", [])):
            return
        s = self.sessions[row]
        dlg = SessionDialog(self.api, s, self)
        if dlg.exec() == QDialog.Accepted:
            p = dlg.p_value()
            if p is not None:
                self.p_default.setValue(int(p))
            self.p_unit_combo.setCurrentText(dlg.p_unit())
            self.load_sessions()

    def delete_session(self):
        row = self.session_list.currentRow()
        if row < 0 or row >= len(getattr(self, "sessions", [])):
            return
        if QMessageBox.question(self, t("Удалить сессию"),
                                t("Удалить сессию «{name}» (только пустые)?", name=self.sessions[row].get("name"))) != QMessageBox.Yes:
            return
        try:
            self.api.delete_session(self.sessions[row]["id"])
            self.load_sessions()
        except client_mod.ApiError as e:
            QMessageBox.critical(self, t("Сессия"), str(e))

    # --- файлы: добавление = сразу анализ; перетаскивание фото в окно ---
    def dragEnterEvent(self, e):
        paths = [u.toLocalFile().lower() for u in e.mimeData().urls()]
        if any(p.endswith((".bmp", ".jpg", ".jpeg", ".png")) for p in paths):
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls()
                 if u.toLocalFile().lower().endswith((".bmp", ".jpg", ".jpeg", ".png"))]
        if paths:
            self._queue_files(paths)

    # --- горячие клавиши главного окна ---
    def keyPressEvent(self, e):
        """Ctrl+O — добавить фото; Ctrl+S — экспорт; Ctrl+D — дорисовка; F1 — помощь;
        F5 — обновить сессии; Delete — удалить выбранный образец в корзину;
        Enter — «Подробнее» по выбранной строке."""
        ctrl = bool(e.modifiers() & Qt.ControlModifier)
        key = e.key()
        if ctrl:
            if key == Qt.Key_O:
                self.add_files()
            elif key == Qt.Key_S:
                self.export()
            elif key == Qt.Key_D:
                self.open_retouch()
            return
        if key == Qt.Key_F1:
            self.open_help()
        elif key == Qt.Key_F5:
            self.load_sessions()
        elif key == Qt.Key_Delete:
            self.trash_selected()
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            self.show_details()
        else:
            super().keyPressEvent(e)

    def add_masks(self):
        """Продвинутый режим: готовые маски _impression_cracks + _scale_numbers."""
        paths, _ = QFileDialog.getOpenFileNames(
            self, t("Маски (пары _impression_cracks / _scale_numbers)"), "",
            t("Маски (*.png *.bmp)"))
        if not paths:
            return
        if not getattr(self.api, "_key", None):
            self.status.setText(t("API не подключён — подключите API в профиле."))
            self._add_failed(paths); return
        session_id = None
        if hasattr(self, "sessions") and self.session_list.currentRow() >= 0:
            session_id = self.sessions[self.session_list.currentRow()].get("id")
        self.worker = MasksWorker(self.api, list(paths), session_id)
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, t("Фото отпечатков"), "", t("Изображения (*.bmp *.jpg *.jpeg *.png)"))
        if paths:
            self._queue_files(paths)

    def _queue_files(self, paths):
        if not getattr(self.api, "_key", None):
            self.status.setText(t("API не подключён — подключите API в профиле."))
            self._add_failed(paths)
            return
        self.status.setText(t("Подготовка к анализу: {n} фото…", n=len(paths)))
        # Лимиты — в фоне: GUI не виснет, даже если сервер отвечает медленно
        self._bg(self.api.me_limits,
                 lambda limits: self._start_analyze(paths, limits),
                 lambda err: self._limits_failed(paths, err))

    def _limits_failed(self, paths, err):
        self.status.setText(str(err))
        self._add_failed(paths)

    def _start_analyze(self, paths, limits):
        batch_max = int(limits.get("batch_max") or 10)
        session_id = None
        if hasattr(self, "sessions") and self.session_list.currentRow() >= 0:
            session_id = self.sessions[self.session_list.currentRow()].get("id")
        self.status.setText(t("Анализ: {n} фото, пачка ≤ {m}…", n=len(paths), m=batch_max))
        self.worker = AnalyzeWorker(self.api, list(paths), batch_max, session_id)
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _add_failed(self, paths):
        self.failed = getattr(self, "failed", []) + list(paths)
        self.failed_list.setText(", ".join(os.path.basename(p) for p in self.failed) or "—")
        self.failed_bar.setVisible(bool(self.failed))

    def retry_failed(self):
        paths = list(getattr(self, "failed", []))
        if not paths:
            return
        self.failed = []
        self.failed_list.setText("—")
        self.failed_bar.setVisible(False)
        self._queue_files(paths)

    def _on_failed(self, msg):
        QMessageBox.critical(self, t("Ошибка анализа"), msg)

    def _on_done(self, results, errors):
        for res in results:
            seq = res.get("session_seq")
            if seq is None:
                # Фолбэк — номер строки: сервер не всегда присылает session_seq,
                # а пустая колонка «№» делала сортировку по номеру бессмысленной
                seq = len(self.rows) + 1
            self.rows.append({"sample_id": res.get("sample_id"),
                               "session_seq": seq,
                               "filename": os.path.basename(res.get("filename", "")),
                               "d1": res.get("d1"), "d2": res.get("d2"),
                               "d_avg": res.get("d_avg"),
                               **{f"l{i}": res.get(f"l{i}") for i in range(1, 5)},
                               "l_avg": res.get("l_avg"), "ocr_text": res.get("ocr_text"),
                               "issues": res.get("issues") or "",
                               "overlay_b64": (res.get("annotated_images") or {}).get("overlay"),
                               "P": float(self.p_default.value()),
                               "unit": self.p_unit_combo.currentText(),
                               "E": float(self.e_default.value())})
            self._fill_calc_cells(len(self.rows) - 1)
        if errors:
            self.status.setText(t("Анализ завершён с ошибками: ") + "; ".join(errors))
        else:
            self.status.setText(t("Готово: {n} фото.", n=len(results)))
        self._render()

    def _toggle_all(self):
        any_unchecked = any(self.table.item(r, 0).checkState() != Qt.Checked
                            for r in range(self.table.rowCount()))
        for r in range(self.table.rowCount()):
            self.table.item(r, 0).setCheckState(Qt.Checked if any_unchecked else Qt.Unchecked)

    def _fmt(self, v):
        try:
            return f"{float(v):.3f}"
        except (TypeError, ValueError):
            return "" if v is None else str(v)

    def _render(self):
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.rows))
        for r, row in enumerate(self.rows):
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            # Галка сохранения: отметки не теряются при пересчёте/сортировке
            chk.setCheckState(Qt.Checked if row.get("_checked") else Qt.Unchecked)
            self.table.setItem(r, 0, chk)
            vals = [row.get("session_seq", ""), row["filename"],
                    row["P"], row["E"], row["d1"], row["d2"], row["d_avg"],
                    row["l1"], row["l2"], row["l3"], row["l4"], row["l_avg"],
                    row["ocr_text"]]
            for i, v in enumerate(vals):
                # Измеренные значения (d, l) — до 3 знаков после запятой;
                # P, E и число шкалы — как есть (вводные/опознанные).
                if 4 <= i <= 11:
                    text = self._fmt(v)
                else:
                    text = "" if v is None else str(v)
                item = QTableWidgetItem(text)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                if i + 1 in (3, 4):  # P и E — единственные редактируемые
                    item.setFlags(item.flags() | Qt.ItemIsEditable)
                self.table.setItem(r, i + 1, item)
            if row.get("issues"):
                for c in range(self.table.columnCount()):
                    it = self.table.item(r, c)
                    if it is not None:
                        it.setBackground(QColor("#fff3cd"))
            self._fill_calc_cells(r)
        self.table.blockSignals(False)

    def _sort_by_col(self, col):
        """Сортировка по заголовку, как на сайте: первый клик — по возрастанию,
        повторный — в обратную сторону; пустые значения («—») всегда внизу.
        Клик по шапке колонки «Выбор» (0) — отметит/снимет ВСЕ галочки сразу."""
        if col == 0:
            self._toggle_all()
            return
        if col in (3, 4):  # P, E — не сортируем
            return
        key_map = {1: "session_seq", 2: "filename", 5: "d1", 6: "d2", 7: "d_avg",
                   8: "l1", 9: "l2", 10: "l3", 11: "l4", 12: "l_avg",
                   13: "ocr_text", 14: "_hv"}
        # K1c-колонки динамические: 15+i — это i-я формула из self._formulas
        for _i, _k in enumerate(self._formulas):
            key_map[15 + _i] = "_k_" + _k
        key = key_map.get(col)
        if key is None:
            return
        if self._sort_col == col:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_col, self._sort_desc = col, False

        def _val(r):
            v = self.rows[r].get(key)
            if v is None or v == "":
                return None
            if key == "filename":
                return str(v).lower()
            try:
                return float(v)
            except (TypeError, ValueError):
                return str(v)

        pairs = [(r, _val(r)) for r in range(len(self.rows))]
        good = [(r, v) for r, v in pairs if v is not None]
        empties = [r for r, v in pairs if v is None]
        try:
            good.sort(key=lambda t: t[1], reverse=self._sort_desc)
        except TypeError:  # смешанные типы в колонке — сортируем как строки
            good.sort(key=lambda t: str(t[1]), reverse=self._sort_desc)
        self.rows = [self.rows[r] for r, _ in good] + [self.rows[r] for r in empties]
        self._refresh_headers()
        self._render()

    def _k1c_headers(self):
        return [t("K1c {name} (МПа·м^0.5)", name=calculator.K1C_NAMES[k]) for k in self._formulas]

    def _rebuild_columns(self):
        """Пересобрать заголовки/число колонок под текущий набор формул K1c."""
        self.COLS = list(MainWindow.BASE_COLS) + self._k1c_headers()
        self.table.setColumnCount(len(self.COLS))
        self.table.setHorizontalHeaderLabels([t(c) for c in self.COLS])
        self._sort_col = None    # индексы колонок изменились — сортировку сбрасываем
        self._sort_desc = False

    def _set_formulas(self, formulas):
        formulas = [k for k in (formulas or []) if k in calculator.K1C_FORMULAS]
        if not formulas:
            formulas = list(calculator.DEFAULT_K1C_FORMULAS)
        if formulas == self._formulas:
            return
        self._formulas = formulas
        self._rebuild_columns()
        self._render()           # перерисовать строки под новую раскладку

    def _reload_formulas(self):
        """Взять k1c_formulas из /api/me В ФОНЕ и применить к таблице."""
        self._bg(self.api.me, self._formulas_loaded, None)

    def _formulas_loaded(self, me):
        self._set_formulas((me or {}).get("k1c_formulas"))

    def _refresh_headers(self):
        """Тексты заголовков из self.COLS + стрелка сортировки только у активной колонки."""
        for c in range(self.table.columnCount()):
            it = self.table.horizontalHeaderItem(c)
            if it is None:
                continue
            text = t(self.COLS[c])
            if c == self._sort_col and c not in (0, 3, 4):
                text += " ▼" if self._sort_desc else " ▲"
            it.setText(text)

    def _fill_calc_cells(self, r):
        row = self.rows[r]
        bad = any(x in (row["issues"] or "").split(",") for x in ("scale", "imp"))
        if bad:
            calc = {"hv": "—"}
            for k in self._formulas:
                calc["k1c_" + k] = "—"
        else:
            l_sum = sum(row.get(f"l{i}") or 0 for i in (1, 2, 3, 4)) or None
            calc = calculator.compute_all(row["d_avg"], row.get("l_avg"), l_sum,
                                          row["P"], row.get("unit", "kgf"), row["E"],
                                          self._formulas)
        item = QTableWidgetItem(self._fmt(calc["hv"]) if isinstance(calc["hv"], (int, float)) else str(calc["hv"]))
        item.setFlags(item.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(r, 14, item)
        row["_hv"] = calc["hv"] if isinstance(calc["hv"], (int, float)) else None
        # K1c-колонки: число или текст условия применимости — как на сайте/в экспорте
        for i, k in enumerate(self._formulas):
            v = calc.get("k1c_" + k, "—")
            item = QTableWidgetItem(self._fmt(v) if isinstance(v, (int, float)) else str(v))
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(r, 15 + i, item)
            row["_k_" + k] = v if isinstance(v, (int, float)) else None

    def _on_item_changed(self, item):
        if item.column() == 0:  # галочка — запоминаем отметку (переживает сортировку)
            if 0 <= item.row() < len(self.rows):
                self.rows[item.row()]["_checked"] = (item.checkState() == Qt.Checked)
            return
        if item.column() not in (3, 4):  # только P и E редактируются
            return
        try:
            value = float(item.text().replace(",", "."))
        except ValueError:
            return
        self.rows[item.row()]["P" if item.column() == 3 else "E"] = value
        self._fill_calc_cells(item.row())
        # Автосохранение P/E на сервере (как на сайте: samples.p / samples.e)
        try:
            r = self.rows[item.row()]
            self.api.save_batch_values([{"sample_id": r["sample_id"], "p": r["P"], "e": r["E"]}])
        except Exception:
            pass

    def _on_row_selected(self, row, *_):
        if row < 0 or row >= len(self.rows):
            return
        r = self.rows[row]
        b64 = r.get("overlay_b64")
        if b64:
            self._show_overlay(b64)
            return
        # Образцы из сессии загружаются без превью: тянем overlay_ai с сервера —
        # В ФОНЕ (сеть не вешает таблицу); результат — только для текущего ряда
        sid = r.get("sample_id")
        self.preview.setText(t("Загрузка annotated…"))
        self._bg(lambda: self.api.sample_image(sid, "overlay_ai"),
                 lambda data: self._overlay_loaded(row, sid, data),
                 lambda err: self.preview.setText(t("Не удалось загрузить annotated.")))

    def _overlay_loaded(self, row, sid, data):
        if row < 0 or row >= len(self.rows) or self.rows[row].get("sample_id") != sid:
            return   # пользователь уже перешёл на другую строку
        import base64 as _b64
        self.rows[row]["overlay_b64"] = _b64.b64encode(data).decode()
        self._show_overlay(self.rows[row]["overlay_b64"])

    def _show_overlay(self, b64):
        pix = QPixmap()
        pix.loadFromData(base64.b64decode(b64))
        self.preview.setPixmap(pix.scaled(440, 220, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    # --- экспорт выбранных строк через сервер ---
    def export(self):
        """Экспорт отмеченных строк; если ничего не отмечено — предложение
        экспортировать всю таблицу (сессию) сразу. В payload идут filename/p/e
        каждой строки — без них колонки «Файл»/P/E в файле пустые (сервер берёт
        из клиента только P и E, d/l/HV/K1c пересчитывает из БД); имя файла по
        умолчанию — как на сайте: {сессия}_{дата}_{N}строк[_formulas].ext."""
        checked = [r for r in range(self.table.rowCount())
                   if self.table.item(r, 0).checkState() == Qt.Checked
                   and self.rows[r].get("sample_id")]
        if checked:
            chosen = [self.rows[r] for r in checked]
        else:
            chosen = [rr for rr in self.rows if rr.get("sample_id")]
            if not chosen:
                QMessageBox.warning(self, t("Нет выбора"), t("Отметьте галочками строки для экспорта."))
                return
            resp = QMessageBox.question(self, t("Экспорт"),
                                        t("Строки не отмечены. Экспортировать всю таблицу — {n} шт.?", n=len(chosen)))
            if resp != QMessageBox.Yes:
                return
        ids = [rr.get("sample_id") for rr in chosen]
        fmt = self.export_fmt.currentText()
        ext = "xlsx" if fmt.startswith("xlsx") else fmt
        # Текущая сессия — из левого списка (у MainWindow НЕТ атрибута session_id —
        # из-за этого экспорт падал с AttributeError, сборка -16)
        cur_sid = None
        _srow = self.session_list.currentRow()
        if 0 <= _srow < len(getattr(self, "sessions", [])):
            cur_sid = self.sessions[_srow].get("id")
        import datetime as _dt
        date_s = _dt.datetime.now().strftime("%Y-%m-%d")
        sname = ""
        for s in getattr(self, "sessions", []):
            if isinstance(s, dict) and s.get("id") == cur_sid:
                sname = re.sub(r'[\\/:*?"<>|\s]+', "_", str(s.get("name") or "").strip())[:48].strip("_")
                break
        suffix = "_formulas" if "formulas" in fmt else ""
        default = (f"{sname}_{date_s}_{len(ids)}строк{suffix}.{ext}" if sname
                   else f"export_{date_s}_{len(ids)}{suffix}.{ext}")
        path, _ = QFileDialog.getSaveFileName(self, t("Экспорт"), default, t("Все файлы (*.*)"))
        if not path:
            return
        try:
            payload = [{"sample_id": rr.get("sample_id"), "filename": rr.get("filename"),
                        "p": rr.get("P"), "e": rr.get("E")} for rr in chosen]
            data = self.api.export(ids, fmt=fmt, unit=self.p_unit_combo.currentText(),
                                   rows=payload, session_id=cur_sid)
        except client_mod.ApiError as e:
            QMessageBox.critical(self, t("Экспорт"), str(e)); return
        try:
            with open(path, "wb") as fh:
                fh.write(data)
        except OSError:
            QMessageBox.critical(self, t("Экспорт"),
                                 t("Не удалось сохранить файл. Проверьте, что папка не "
                                   "защищена от записи, и повторите."))
            return
        QMessageBox.information(self, t("Готово"), t("Экспортировано строк: {n} -> {path}", n=len(ids), path=path))


def _startup_log(line: str) -> None:
    """Маленький лог запуска в каталоге конфига — диагностика «почему опять
    страница входа»: найден ли ключ, что ответил сервер, какой путь выбран."""
    try:
        import datetime as _dt
        p = os.path.join(cfg_mod.config_dir(), "startup_log.txt")
        with open(p, "a", encoding="utf-8") as f:
            f.write(f"{_dt.datetime.now():%Y-%m-%d %H:%M:%S} {line}\n")
        with open(p, encoding="utf-8") as f:
            lines = f.readlines()
        if len(lines) > 60:      # не раздуваем: храним последние 60 строк
            with open(p, "w", encoding="utf-8") as f:
                f.writelines(lines[-60:])
    except Exception:
        pass


def main() -> int:
    sys.excepthook = _global_excepthook   # ошибки видны и в windowed-exe
    app = QApplication(sys.argv)
    # Иконка приложения: титульная панель, панель задач, Alt-Tab — у всех окон
    _icon_p = asset_path("logo.png")
    if os.path.isfile(_icon_p):
        app.setWindowIcon(QIcon(_icon_p))
    app.setStyleSheet("""
        QWidget { font-family: "Segoe UI", Arial, sans-serif; font-size: 10pt; color: #212529; }
        QPushButton { background: #0d6efd; color: white; border: none; border-radius: 6px; padding: 7px 14px; }
        QPushButton:hover { background: #0b5ed7; }
        QPushButton:disabled { background: #adb5bd; }
        QTableWidget { background: white; gridline-color: #dee2e6; alternate-background-color: #f8f9fa; }
        QHeaderView::section { background: #343a40; color: white; padding: 6px; border: none; }
        QLineEdit, QSpinBox, QComboBox { border: 1px solid #ced4da; border-radius: 5px; padding: 5px 8px; background: white; }
        QListWidget { background: white; border: 1px solid #ced4da; border-radius: 5px; }
        QLabel { color: #212529; }
    """)
    cfg = cfg_mod.load_config()
    base_url = cfg.get("base_url") or "https://hv-k1c.art"
    api = client_mod.ApiClient(base_url, cfg_mod.get_device_id(), cfg_mod.fingerprint_hash())
    try:
        key = credentials.load_key()
    except Exception as e:
        key = None
        _startup_log(f"load_key исключение: {e}")
    if not key:
        try:
            _kp = os.path.join(cfg_mod.config_dir(), "key_fallback.txt")
            _startup_log(f"ключ не загружен; файл key_fallback.txt {'ЕСТЬ' if os.path.isfile(_kp) else 'нет'}")
        except Exception:
            pass
    try:
        _sl0 = credentials.load_login()
        _startup_log(f"сохранённый логин: {'есть (' + str(_sl0.get('username')) + ')' if _sl0 else 'НЕТ'}")
    except Exception:
        _startup_log("сохранённый логин: ошибка проверки")
    window = None
    login_reason = ""
    if key:
        # Сохранённый ключ: проверяем, прежде чем открывать рабочее окно.
        # ВАЖНО: сетевая недоступность (VPN, сервер лёг, таймаут) — НЕ причина
        # отправлять на страницу входа: открываем окно, проблемы API покажет статус.
        api.set_key(key)
        _startup_log(f"start: ключ найден ({key[:7]}...)")
        try:
            api.me_limits()
        except client_mod.ApiError as e:
            # EN-альтернатива: в английском режиме сообщение клиента переводится
            if ("отклонён сервером" in str(e)) or ("rejected by the server" in str(e)):
                login_reason = t("Сохранённый API-ключ отклонён сервером (ключ отозван "
                                 "или устройство изменилось). Войдите заново.")
                _startup_log(f"ключ отклонён: {e}")
            else:
                window = MainWindow(api)
                _startup_log(f"me_limits: {e} -> окно открыто без повторного входа")
        except Exception as e:
            window = MainWindow(api)
            _startup_log(f"me_limits исключение ({e}) -> окно открыто без повторного входа")
        else:
            window = MainWindow(api)
            _startup_log("me_limits ok -> MainWindow")
    if window is None:
        # Нет ключа или ключ отклонён — пробуем сохранённые логин/пароль (авто-логин).
        # Пароль хранится только по галочке «Запомнить меня» (Credential Manager).
        try:
            saved_login = credentials.load_login()
        except Exception:
            saved_login = None
        if saved_login:
            api_try = client_mod.ApiClient(base_url, cfg_mod.get_device_id(),
                                           cfg_mod.fingerprint_hash())
            _startup_log(f"авто-логин: {saved_login.get('username')}")
            try:
                d = api_try.login(saved_login["username"], saved_login["password"])
            except client_mod.ApiError as e:
                d = None   # неверный логин/пароль — обычная форма входа
                _startup_log(f"авто-логин: вход не пройден: {e}")
            except Exception as e:
                d = None
                window = MainWindow(api_try)   # сеть недоступна — открываем без ключа
                _startup_log(f"авто-логин: исключение ({e}) -> окно открыто без ключа")
            if d is not None and not d.get("two_factor_required"):
                # Тихий вход: выдаём и сохраняем API-ключ (если сервер позволяет)
                try:
                    api_try.issue_key("Fracture App Desktop")
                    credentials.store_key(api_try._key)
                    _startup_log("авто-логин: ключ выдан и сохранён")
                except Exception as e:
                    _startup_log(f"авто-логин: ключ не выдан: {e}")
                window = MainWindow(api_try)
            elif d is not None:
                # Нужен код 2FA — открываем вход на шаге кода (логин уже известен)
                dlg = LoginDialog(base_url, resume_api=api_try,
                                  resume_user=saved_login["username"])
                if dlg.exec() == QDialog.Accepted:
                    k = getattr(dlg, "applied_key", None)
                    if k:
                        api_try.set_key(k)
                    window = MainWindow(api_try)
                    if getattr(dlg, "key_warning", None):
                        QMessageBox.warning(window, t("API-ключ"), dlg.key_warning)
    if window is None:
        # Вход по логину и паролю (API-ключ — в Настройках, кнопка «Применить»).
        dlg = LoginDialog(base_url)
        if login_reason:
            dlg.msg.setText(login_reason)
        if dlg.exec() != QDialog.Accepted:
            return 0
        api = client_mod.ApiClient(dlg.base_edit.text().strip(), cfg_mod.get_device_id(), cfg_mod.fingerprint_hash())
        # Ключ, вписанный на входе (приоритет) или сохранённый ранее — применяем сразу
        k = getattr(dlg, "applied_key", None)
        if not k:
            try:
                k = credentials.load_key()
            except Exception:
                k = None
        if k:
            api.set_key(k)
        window = MainWindow(api)
        if getattr(dlg, "key_warning", None):
            QMessageBox.warning(window, t("API-ключ"), dlg.key_warning)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
