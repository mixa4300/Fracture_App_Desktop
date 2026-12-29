"""Дорисовка масок внутри приложения (эквивалент /retouch на сайте).

Холст: фото (JPEG) под маской (PNG). Инструменты: кисти по цветам вкладки,
ластик, перо (полигон кликами, Enter/двойной клик — закрыть и залить),
рука (панорама), колесо — зум. Сохранение -> POST /api/samples/{sid}/mask,
пересчёт -> /recalc, переанализ ИИ -> /reanalyze, число шкалы -> /ocr.
"""
import os
import sys

from PySide6.QtCore import QBuffer, QPoint, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap, QPolygon
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QMessageBox, QPushButton, QSlider, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

import client as client_mod
from i18n import t


def _asset_path(name: str) -> str:
    """Путь к assets/ (в frozen exe — sys._MEIPASS), как в app.py."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", name)


def _rounded_pix(pix: QPixmap, radius: int) -> QPixmap:
    canvas = QPixmap(pix.size())
    canvas.fill(Qt.transparent)
    p = QPainter(canvas)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(pix)
    p.drawRoundedRect(QRectF(0, 0, pix.width(), pix.height()), radius, radius)
    p.end()
    return canvas

COLORS = {"cracks": [(255, 0, 0), (0, 255, 0)],      # красный=отпечаток, зелёный=трещины
          "scale": [(0, 0, 255), (255, 255, 0)]}    # синий=шкала, жёлтый=цифры


class RetouchCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.photo = QPixmap()
        self.mask = QImage()          # рабочая маска, тот же размер, что фото
        self.kind = "cracks"
        self.tool = "brush_red"       # brush_red | brush_green | brush_blue | brush_yellow | eraser | pen | hand
        self.brush = 6
        self.show_photo = True
        self.overlay_alpha = 0.75
        self.zoom = 1.0
        self.pan = QPoint(0, 0)
        self._drawing = False
        self._last = None
        self._undo = []
        self._pen_points = []
        self._cursor = None      # позиция курсора (видж.-координаты) — для кружка кисти
        self.pen_color = QColor(255, 0, 0)   # цвет заливки пера = последний цвет кисти
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)   # Enter/Esc работают на холсте
        self.setMinimumSize(480, 480)

    # --- загрузка ---
    def load(self, photo_bytes: bytes, mask_bytes: bytes):
        pix = QPixmap()
        pix.loadFromData(photo_bytes)
        self.photo = pix
        img = QImage()
        img.loadFromData(mask_bytes)
        if img.size() != pix.size():
            img = img.scaled(pix.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.mask = self._black_to_transparent(img)
        self._undo.clear()
        self._pen_points = []
        self.zoom = 1.0
        self.pan = QPoint(0, 0)
        self._fit()
        self.update()

    @staticmethod
    def _black_to_transparent(img: QImage) -> QImage:
        """Чёрный фон маски -> прозрачность (как makeMaskTransparent на сайте:
        только чисто чёрные пиксели). Без этого маска лежала бы на фото
        чёрным прямоугольником, а наложение выглядело тусклым. Результат —
        Format_ARGB32: рабочая маска для рисования, стирания и сохранения."""
        a = img.convertToFormat(QImage.Format_ARGB32)
        for y in range(a.height()):
            for x in range(a.width()):
                if a.pixel(x, y) == 0xFF000000:   # непрозрачный чёрный
                    a.setPixel(x, y, 0)           # -> прозрачный
        return a

    def _fit(self):
        """Вписать всё фото в виджет и отцентровать."""
        if not self.photo.isNull():
            self.zoom = min(self.width() / self.photo.width(), self.height() / self.photo.height())
            self.pan = QPoint(int((self.width() - self.photo.width() * self.zoom) / 2),
                              int((self.height() - self.photo.height() * self.zoom) / 2))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.update()

    # --- координаты ---
    def _to_image(self, pos: QPoint) -> QPoint:
        return QPoint(int((pos.x() - self.pan.x()) / self.zoom),
                      int((pos.y() - self.pan.y()) / self.zoom))

    # --- рисование ---
    def paintEvent(self, e):
        p = QPainter(self)
        # Серым — только фон ВНЕ фото; под областью фото — чёрный прямоугольник
        # (правка 2026-12-28: раньше при выключенной галке «над фото» всё было серым)
        p.fillRect(self.rect(), Qt.darkGray)
        if self.photo.isNull():
            return
        p.save()
        p.translate(self.pan)
        p.scale(self.zoom, self.zoom)
        # Плавная интерполяция при масштабе (как в браузере/Photoshop): быстрая
        # трансформация Qt при уменьшении даёт «странное размытие» и алиасинг
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.fillRect(QRect(0, 0, self.photo.width(), self.photo.height()), Qt.black)
        if self.show_photo:
            p.drawPixmap(QPoint(0, 0), self.photo)
        if not self.mask.isNull():
            # Маска ARGB32: чёрный фон уже прозрачный (load()), цветные сегменты
            # ложатся НА ФОТО обычной прозрачностью — как на сайте (прозрачный
            # canvas маски поверх фото), цвета яркие, фото видно под ними.
            alpha = self.overlay_alpha if self.show_photo else 1.0
            p.setOpacity(alpha)
            p.drawImage(QPoint(0, 0), self.mask)
            p.setOpacity(1.0)
        if self._pen_points:
            p.setPen(QPen(Qt.yellow, 2 / self.zoom))
            for pt in self._pen_points:
                p.drawEllipse(pt.x() - 4 / self.zoom, pt.y() - 4 / self.zoom,
                              8 / self.zoom, 8 / self.zoom)
            if len(self._pen_points) > 1:
                p.drawPolyline(self._pen_points)
        p.restore()
        self._paint_brush_ring(p)

    def _paint_brush_ring(self, p):
        """Кружок кисти/ластика — следует за курсором (как #brushRing на сайте)."""
        if self._cursor is None or self.tool not in ("eraser", "brush_red", "brush_green",
                                                      "brush_blue", "brush_yellow"):
            return
        r = max(2.0, self.brush * self.zoom / 2.0)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(0, 0, 0), 3))
        p.drawEllipse(self._cursor, r, r)
        p.setPen(QPen(QColor(255, 255, 255), 1.5))
        p.drawEllipse(self._cursor, r, r)

    def _push_undo(self):
        if not self.mask.isNull():
            self._undo.append(self.mask.copy())
            if len(self._undo) > 10:
                self._undo.pop(0)

    def undo(self):
        if self._undo:
            self.mask = self._undo.pop()
            self.update()

    def _color(self) -> QColor:
        if self.tool == "pen":
            # Перо заливается ПОСЛЕДНИМ выбранным цветом кисти (по умолчанию красный):
            # раньше брался чёрный по умолчанию — полигон закрашивался в чёрный
            # и на чёрной маске его не было видно («перо не заполняет»).
            return self.pen_color
        return {"brush_red": QColor(255, 0, 0), "brush_green": QColor(0, 255, 0),
                "brush_blue": QColor(0, 0, 255), "brush_yellow": QColor(255, 255, 0)
                }.get(self.tool, QColor(0, 0, 0))

    def set_tool(self, tool):
        """Выбрать инструмент; для цветов кисти запомнить цвет для заливки пера."""
        self.tool = tool
        if tool.startswith("brush_"):
            self.pen_color = self._color()

    def _stroke(self, a: QPoint, b: QPoint):
        if self.mask.isNull():
            return
        p = QPainter(self.mask)
        if self.tool == "eraser":
            # Маска ARGB: ластик делает пиксели ПРОЗРАЧНЫМИ (Clear), а не чёрными —
            # под стёртым участком снова видно фото.
            p.setCompositionMode(QPainter.CompositionMode_Clear)
            p.setPen(QPen(QColor(0, 0, 0, 0), self.brush, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        else:
            p.setPen(QPen(self._color(), self.brush, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(a, b)
        if a == b:
            # Одиночный клик: нулевой отрезок Qt не рисует (даже с RoundCap) —
            # рисуем точку вручную, как кликом кисти на сайте
            r = self.brush / 2.0
            rect = QRectF(a.x() - r, a.y() - r, float(self.brush), float(self.brush))
            if self.tool == "eraser":
                p.setCompositionMode(QPainter.CompositionMode_Clear)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 0))
            else:
                col = self._color()
                p.setPen(col)
                p.setBrush(col)
            p.drawEllipse(rect)
        p.end()
        # Зелёный не перекрывает красный (как на сайте): восстанавливаем красные
        # пиксели вдоль сегмента из предыдущей версии маски.
        if self.tool == "brush_green" and self._undo:
            prev = self._undo[-1]
            steps = max(1, int((a - b).manhattanLength()))
            for i in range(steps + 1):
                x = a.x() + (b.x() - a.x()) * i // steps
                y = a.y() + (b.y() - a.y()) * i // steps
                if 0 <= x < self.mask.width() and 0 <= y < self.mask.height():
                    c = prev.pixelColor(x, y)
                    if c.red() == 255 and c.green() == 0 and c.blue() == 0:
                        self.mask.setPixelColor(x, y, c)

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        self.setFocus()
        self._cursor = e.position().toPoint()
        pt = self._to_image(self._cursor)
        if self.tool == "hand":
            self._pan_start = e.position().toPoint()
            return
        if self.tool == "pen":
            self._pen_points.append(pt)
            self.update()
            return
        self._push_undo()
        self._drawing = True
        self._last = pt
        self._stroke(pt, pt)
        self.update()

    def mouseMoveEvent(self, e):
        self._cursor = e.position().toPoint()
        pt = self._to_image(self._cursor)
        if self.tool == "hand" and hasattr(self, "_pan_start"):
            self.pan += e.position().toPoint() - self._pan_start
            self._pan_start = e.position().toPoint()
            self.update()
            return
        if self._drawing and self._last is not None:
            self._stroke(self._last, pt)
            self._last = pt
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drawing = False
            self._last = None
            if hasattr(self, "_pan_start"):
                del self._pan_start
            self.update()

    def leaveEvent(self, e):
        self._cursor = None
        self.update()

    def mouseDoubleClickEvent(self, e):
        if self.tool == "pen" and len(self._pen_points) >= 3:
            self._push_undo()
            p = QPainter(self.mask)
            col = self._color()
            p.setBrush(col)
            p.setPen(col)
            p.drawPolygon(QPolygon(self._pen_points))
            p.end()
            self._pen_points = []
            self.update()

    def wheelEvent(self, e):
        self.zoom_at(1.1 if e.angleDelta().y() > 0 else 0.9)

    def zoom_at(self, factor):
        """Лупа К ЦЕНТРУ КАДРА: точка изображения под центром виджета
        остаётся на месте (раньше зум шёл к левому верхнему углу)."""
        if self.photo.isNull():
            return
        cx, cy = self.width() / 2.0, self.height() / 2.0
        ix = (cx - self.pan.x()) / self.zoom
        iy = (cy - self.pan.y()) / self.zoom
        self.zoom = max(0.1, min(8.0, self.zoom * factor))
        self.pan = QPoint(int(cx - ix * self.zoom), int(cy - iy * self.zoom))
        self.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Return and self.tool == "pen" and len(self._pen_points) >= 3:
            self.mouseDoubleClickEvent(e)
            return
        if e.key() == Qt.Key_Escape and self._pen_points:
            self._pen_points = []   # Esc — отменить незакрытый полигон пера
            self.update()
            return
        # Горячие клавиши — делегируем диалогу: после рисования фокус на холсте,
        # и клавиши с него сами по себе до диалога не доходили (на Windows
        # Ctrl+Z/Пробел после штриха «не работали», пока фокус не уходил).
        top = self.window()
        if top is not self and hasattr(top, "_hotkey") and top._hotkey(e):
            e.accept()

    def keyReleaseEvent(self, e):
        # Отпускание Пробела (временная рука) тоже обрабатывает диалог
        top = self.window()
        if top is not self and hasattr(top, "_key_release") and top._key_release(e):
            e.accept()
            return
        super().keyReleaseEvent(e)

    def mask_png(self) -> bytes:
        buf = QBuffer()
        buf.open(QBuffer.WriteOnly)
        self.mask.save(buf, "PNG")
        data = bytes(buf.data())
        buf.close()
        return data


class RetouchDialog(QDialog):
    def __init__(self, api: client_mod.ApiClient, sample_id: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("Дорисовка — Fracture App Desktop"))
        self.resize(1200, 760)
        self.api = api
        self.sid = sample_id
        # Кэш фото и масок (sample_id, kind): при переключении вкладок несохранённые
        # правки не теряются и нет повторной закачки с сервера.
        self._photo_cache = {}
        self._mask_cache = {}
        # Активный инструмент виден явно (отмеченная кнопка — темнее + жёлтая рамка)
        self.setStyleSheet("QPushButton:checked { background: #0a58ca; border: 2px solid #ffc107; }")
        layout = QHBoxLayout(self)
        left = QVBoxLayout()
        # Сессии сверху (фильтр), образцы снизу — заказ 2026-12-29
        self._session_ids = []      # индекс строки списка -> session_id / "none" / None(все)
        self._sess_filter = None
        left.addWidget(QLabel(t("Сессии")))
        self.session_list = QListWidget()
        self.session_list.setMaximumHeight(170)
        self.session_list.currentRowChanged.connect(self._apply_session_filter)
        left.addWidget(self.session_list)
        left.addWidget(QLabel(t("Образцы")))
        # Список с сортировкой: клик по заголовку «№»/«Название» (колонка «Сессия»
        # убрана — сессии теперь отдельным списком сверху)
        self.list = QTableWidget(0, 2)
        self.list.verticalHeader().setVisible(False)
        self.list.setEditTriggers(QTableWidget.NoEditTriggers)
        self.list.setSelectionBehavior(QTableWidget.SelectRows)
        self.list.setSelectionMode(QTableWidget.SingleSelection)
        self.list.horizontalHeader().setSectionsClickable(True)
        self.list.horizontalHeader().sectionClicked.connect(self._sort_list)
        # У QTableWidget нет currentRowChanged — берём номер строки из currentCellChanged
        self.list.currentCellChanged.connect(lambda r, *_: self._on_select(r))
        left.addWidget(self.list, stretch=1)
        layout.addLayout(left)
        right = QVBoxLayout()
        self.canvas = RetouchCanvas()
        right.addWidget(self.canvas, stretch=1)
        # 1) Над фото + прозрачность
        top = QHBoxLayout()
        self.overlay_chk = QCheckBox(t("Над фото"))
        self.overlay_chk.setChecked(True)
        # «Над фото» — фото снизу + маска поверх (как на сайте); выкл — маска
        # отдельно в полной непрозрачности. Холст обязан перерисоваться (раньше не вызывался).
        self.overlay_chk.toggled.connect(
            lambda on: (setattr(self.canvas, "show_photo", on), self.canvas.update()))
        top.addWidget(self.overlay_chk)
        top.addWidget(QLabel(t("Прозрачность маски:")))
        self.alpha_slider = QSlider(Qt.Horizontal); self.alpha_slider.setRange(10, 100)
        self.alpha_slider.setValue(75)
        self.alpha_label = QLabel("75%")
        self.alpha_slider.valueChanged.connect(
            lambda v: (setattr(self.canvas, "overlay_alpha", v / 100.0),
                       self.alpha_label.setText(f"{v}%"), self.canvas.update()))
        top.addWidget(self.alpha_slider)
        top.addWidget(self.alpha_label)
        top.addStretch(1)
        right.addLayout(top)
        # 2) Вкладки (логотип перед ними убран — заказ 2026-12-29: теснил кнопки)
        tabs = QHBoxLayout()
        self.tab_cracks = QPushButton(t("Отпечаток и трещины"))
        self.tab_cracks.setCheckable(True); self.tab_cracks.setChecked(True)
        self.tab_cracks.toggled.connect(lambda on: self._switch_tab("cracks" if on else "scale"))
        tabs.addWidget(self.tab_cracks)
        self.tab_scale = QPushButton(t("Шкала и цифры"))
        self.tab_scale.setCheckable(True); self.tab_scale.setChecked(False)
        self.tab_scale.toggled.connect(lambda on: self._switch_tab("scale" if on else "cracks"))
        tabs.addWidget(self.tab_scale)
        tabs.addStretch(1)
        right.addLayout(tabs)
        # 3) Ластик, перо, рука, шаг назад, сбросить к сохранённому
        # ВАЖНО: clicked(bool) — лямбда обязана принимать checked ПЕРВЫМ параметром,
        # иначе PySide передаёт флаг нажатия в захваченную переменную и инструмент
        # ломается (canvas.tool становился True вместо строки — все кнопки «не работали»).
        def _mk_tool(tool, btn):
            return lambda checked=False: self._set_tool(tool, btn)
        row3 = QHBoxLayout()
        self.tool_btns = {}
        for text, tool in [(t("🧽 Ластик"), "eraser"), (t("⬠ Перо"), "pen"), (t("🖐 Рука"), "hand")]:
            b = QPushButton(text)
            b.setCheckable(True)
            b.clicked.connect(_mk_tool(tool, b))
            row3.addWidget(b)
            self.tool_btns[tool] = b
        b = QPushButton(t("↩ Шаг назад")); b.clicked.connect(self.canvas.undo); row3.addWidget(b)
        b = QPushButton(t("⟲ Сбросить к сохранённому")); b.clicked.connect(self.reset_to_saved); row3.addWidget(b)
        row3.addStretch(1)
        right.addLayout(row3)
        # 4) Кисть (только текущей вкладки), ширина кисти, удалить цвета
        row4 = QHBoxLayout()
        row4.addWidget(QLabel(t("Кисть:")))
        for text, tool in [(t("🔴 Отпечаток"), "brush_red"), (t("🟢 Трещины"), "brush_green"),
                           (t("🔵 Шкала"), "brush_blue"), (t("🟡 Цифры"), "brush_yellow")]:
            b = QPushButton(text)
            b.setCheckable(True)
            b.clicked.connect(_mk_tool(tool, b))
            row4.addWidget(b)
            self.tool_btns[tool] = b
        row4.addWidget(QLabel(t("ширина кисти:")))
        self.brush_slider = QSlider(Qt.Horizontal); self.brush_slider.setRange(2, 60)
        self.brush_slider.setValue(8)
        self.brush_label = QLabel("8")
        self.brush_slider.valueChanged.connect(
            lambda v: (setattr(self.canvas, "brush", v), self.brush_label.setText(str(v))))
        row4.addWidget(self.brush_slider)
        row4.addWidget(self.brush_label)
        row4.addWidget(QLabel(t("удалить цвет:")))
        self.clear_btns = {}
        def _mk_clear(color):
            return lambda checked=False: self._clear_color(color)
        for color in ("🔴", "🟢", "🔵", "🟡"):
            b = QPushButton(color + "✕"); b.clicked.connect(_mk_clear(color))
            row4.addWidget(b)
            self.clear_btns[color] = b
        right.addLayout(row4)
        # 5) Число под шкалой (значение, определённое ИИ, подставляется при загрузке)
        row5 = QHBoxLayout()
        row5.addWidget(QLabel(t("Число под шкалой (мкм):")))
        self.ocr_edit = QLineEdit(); row5.addWidget(self.ocr_edit)
        b = QPushButton(t("Применить число")); b.clicked.connect(self.apply_ocr); row5.addWidget(b)
        row5.addStretch(1)
        right.addLayout(row5)
        # 6) Лупа: −, вписать, 100%, +, процент
        row6 = QHBoxLayout()
        row6.addWidget(QLabel(t("Лупа:")))
        b = QPushButton("🔍−"); b.clicked.connect(lambda: self._zoom(1 / 1.25)); row6.addWidget(b)
        b = QPushButton(t("⛶ Вписать"))
        b.setToolTip(t("Вписать всё изображение в окно: автоматически подобрать масштаб, "
                       "чтобы фото целиком помещалось в окно"))
        b.clicked.connect(self._fit_view); row6.addWidget(b)
        b = QPushButton("100%"); b.clicked.connect(lambda: self._zoom_to(1.0)); row6.addWidget(b)
        b = QPushButton("🔍+"); b.clicked.connect(lambda: self._zoom(1.25)); row6.addWidget(b)
        self.zoom_label = QLabel("100%"); row6.addWidget(self.zoom_label)
        row6.addStretch(1)
        right.addLayout(row6)
        for text, slot in [(t("Сохранить маску"), self.save_mask),
                           (t("Пересчитать (CV)"), self.recalc),
                           (t("Переанализировать ИИ"), self.reanalyze),
                           (t("📋 Скопировать маску"), self.copy_mask)]:
            b = QPushButton(text); b.clicked.connect(slot); right.addWidget(b)
        self.msg = QLabel(""); right.addWidget(self.msg)
        layout.addLayout(right)
        self._load_list()
        self._switch_tab("cracks")

    def _set_tool(self, tool, btn):
        self.canvas.set_tool(tool)   # цвет кисти запоминается для заливки пера
        for b in self.tool_btns.values():
            b.setChecked(b is btn)

    def _switch_tab(self, kind: str):
        self.canvas.kind = kind
        self.tab_cracks.setChecked(kind == "cracks")
        self.tab_scale.setChecked(kind == "scale")
        # Инструменты и кнопки очистки — только цвета текущей вкладки (как на сайте)
        for tool in ("brush_red", "brush_green"):
            self.tool_btns[tool].setVisible(kind == "cracks")
        for tool in ("brush_blue", "brush_yellow"):
            self.tool_btns[tool].setVisible(kind == "scale")
        for color in ("🔴", "🟢"):
            self.clear_btns[color].setVisible(kind == "cracks")
        for color in ("🔵", "🟡"):
            self.clear_btns[color].setVisible(kind == "scale")
        default_tool = "brush_red" if kind == "cracks" else "brush_blue"
        self.canvas.set_tool(default_tool)
        for b in self.tool_btns.values():
            b.setChecked(b is self.tool_btns[default_tool])
        self._load_current()

    def _load_list(self):
        try:
            rows = self.api.retouch_list()
        except client_mod.ApiError as e:
            self.msg.setText(str(e)); return
        self.rows = rows
        self._build_sessions()
        if self.sid:
            # Открыли дорисовку конкретного образца — показать его сессию и строку
            for r in self.rows:
                if r.get("sample_id") == self.sid:
                    key = "none" if r.get("session_id") is None else r.get("session_id")
                    for i, k in enumerate(self._session_ids):
                        if k == key:
                            self.session_list.setCurrentRow(i)
                            break
                    break
        self._render_list()

    def _build_sessions(self):
        """Список сессий из образцов: «Все образцы» + каждая сессия (по имени)
        + «Без сессии». Выбор сессии фильтрует таблицу образцов снизу."""
        self._session_ids = []
        self.session_list.blockSignals(True)
        self.session_list.clear()
        self.session_list.addItem(t("Все образцы ({n})", n=len(getattr(self, "rows", []))))
        self._session_ids.append(None)
        groups = {}
        for r in getattr(self, "rows", []):
            sid = r.get("session_id")
            if sid is None:
                continue
            g = groups.setdefault(sid, ["", 0])
            g[1] += 1
            name = r.get("session_name") or ""
            if name and not g[0]:
                g[0] = name
        for sid, (name, n) in sorted(groups.items(), key=lambda kv: kv[1][0].lower()):
            self.session_list.addItem(f"{name or sid} ({n})")
            self._session_ids.append(sid)
        n_none = sum(1 for r in getattr(self, "rows", []) if r.get("session_id") is None)
        if n_none:
            self.session_list.addItem(t("Без сессии ({n})", n=n_none))
            self._session_ids.append("none")
        self.session_list.blockSignals(False)
        self.session_list.setCurrentRow(0)   # «Все» -> фильтр -> отрисовка

    def _apply_session_filter(self, row):
        if row < 0 or row >= len(self._session_ids):
            return
        self._sess_filter = self._session_ids[row]
        self._render_list()

    def _render_list(self):
        """Таблица «№ / Название» образцов (выбранной сессии) с сортировкой:
        клик по заголовку сортирует (повторный — меняет порядок), стрелка ▲/▼."""
        filt = getattr(self, "_sess_filter", None)
        rows = [r for r in getattr(self, "rows", [])
                if filt is None or
                (("none" if r.get("session_id") is None else r.get("session_id")) == filt)]
        col = getattr(self, "_list_sort_col", 0)
        asc = getattr(self, "_list_sort_asc", True)
        if col == 1:
            rows.sort(key=lambda r: (r.get("filename") or "").lower())
        else:
            rows.sort(key=lambda r: (r.get("session_seq") is None,
                                     r.get("session_seq") or 0,
                                     r.get("filename") or ""))
        if not asc:
            rows.reverse()
        self._sorted_rows = rows
        labels = ["№", t("Название")]
        labels[col] += " ▲" if asc else " ▼"
        self.list.setHorizontalHeaderLabels(labels)
        self.list.blockSignals(True)
        self.list.setRowCount(len(rows))
        for i, r in enumerate(rows):
            seq = r.get("session_seq")
            self.list.setItem(i, 0, QTableWidgetItem(str(seq) if seq is not None else str(i + 1)))
            it = QTableWidgetItem(r.get("filename") or r.get("sample_id") or "")
            it.setToolTip(f"{r.get('sample_id')} • {t('статус')}: {r.get('status', '')}")
            self.list.setItem(i, 1, it)
        self.list.blockSignals(False)
        if self.sid:
            for i, r in enumerate(rows):
                if r.get("sample_id") == self.sid:
                    # У QTableWidget НЕТ setCurrentRow (это QListWidget) — selectRow
                    self.list.selectRow(i); break

    def _sort_list(self, col):
        if getattr(self, "_list_sort_col", 0) == col:
            self._list_sort_asc = not getattr(self, "_list_sort_asc", True)
        else:
            self._list_sort_col = col
            self._list_sort_asc = True
        self._render_list()

    def _on_select(self, row):
        rows = getattr(self, "_sorted_rows", [])
        if 0 <= row < len(rows):
            self.sid = rows[row].get("sample_id")
            self._load_current()

    # --- горячие клавиши (как на сайте + принятые в редакторах).
    # Физические клавиши по скан-кодам — работают при любой раскладке
    # (аналог e.code на сайте): 18=E, 25=P, 35=H, 33=F, 44=Z, 31=S,
    # 2=1, 3=2, 11=0, 12=-, 13==, 57=Пробел ---
    _SCAN = {18: "e", 25: "p", 35: "h", 33: "f", 44: "z", 31: "s",
             2: "1", 3: "2", 11: "0", 12: "minus", 13: "plus", 57: "space"}

    def _hotkey(self, e) -> bool:
        """Диспетчер горячих клавиш; True — обработана. Вызывается и из диалога,
        и с холста: после рисования фокус на холсте, а клавиши с него могут
        не доходить до самого диалога."""
        ctrl = bool(e.modifiers() & Qt.ControlModifier)
        ph = self._SCAN.get(e.nativeScanCode(), "")
        if ctrl and ph == "z":
            self.canvas.undo(); return True                 # Ctrl+Z — шаг назад
        if ctrl and ph == "s":
            self.save_mask(); return True                  # Ctrl+S — сохранить маску
        if ctrl and ph == "1":
            self.tab_cracks.click(); return True           # Ctrl+1 — вкладка трещин
        if ctrl and ph == "2":
            self.tab_scale.click(); return True           # Ctrl+2 — вкладка шкалы
        focus = QApplication.focusWidget()
        if isinstance(focus, QLineEdit) and not ctrl:
            return False                                   # в полях ввода не вмешиваемся
        if ph == "e":
            self._set_tool("eraser", self.tool_btns["eraser"]); return True
        if ph == "p":
            self._set_tool("pen", self.tool_btns["pen"]); return True
        if ph == "h":
            self._set_tool("hand", self.tool_btns["hand"]); return True
        if ph == "f":
            self._fit_view(); return True                  # F — вписать в окно
        if ph == "0":
            self._zoom_to(1.0); return True                # 0 — 100%
        if ph == "plus":
            self._zoom(1.25); return True                  # + — приближить
        if ph == "minus":
            self._zoom(1 / 1.25); return True              # - — отдалить
        if ph == "space" and not getattr(self, "_space_hand", False):
            self._space_hand = self.canvas.tool            # Пробел — временная рука (как на сайте)
            self.canvas.set_tool("hand")
            self.canvas.update()
            return True
        if e.key() == Qt.Key_Escape and self.canvas._pen_points:
            self.canvas._pen_points = []                   # Esc — отменить контур пера
            self.canvas.update()
            return True
        return False

    def keyPressEvent(self, e):
        if self._hotkey(e):
            e.accept()
            return
        super().keyPressEvent(e)

    def _key_release(self, e) -> bool:
        if e.nativeScanCode() == 57 and getattr(self, "_space_hand", False):
            tool = self._space_hand
            self._space_hand = False
            self.canvas.set_tool(tool)
            self.canvas.update()
            return True
        return False

    def keyReleaseEvent(self, e):
        if self._key_release(e):
            e.accept()
            return
        super().keyReleaseEvent(e)

    def _zoom(self, factor):
        self.canvas.zoom_at(factor)   # к центру кадра
        self.zoom_label.setText(f"{int(self.canvas.zoom * 100)}%")

    def _zoom_to(self, z):
        self.canvas.zoom = max(0.1, min(8.0, z))
        if not self.canvas.photo.isNull():
            # фото по центру кадра
            self.canvas.pan = QPoint(
                int((self.canvas.width() - self.canvas.photo.width() * self.canvas.zoom) / 2),
                int((self.canvas.height() - self.canvas.photo.height() * self.canvas.zoom) / 2))
        self.zoom_label.setText(f"{int(self.canvas.zoom * 100)}%")
        self.canvas.update()

    def _fit_view(self):
        """«Вписать» — автоматически подобрать масштаб, чтобы всё фото целиком
        помещалось в окно; обновляем подпись процента."""
        self.canvas._fit()
        self.zoom_label.setText(f"{int(self.canvas.zoom * 100)}%")
        self.canvas.update()

    def reset_to_saved(self):
        """Сбросить несохранённые правки к сохранённой маске с сервера
        (кэш этого образца очищается — грузим свежее с сервера)."""
        self._photo_cache.pop(self.sid, None)
        for k in [k for k in self._mask_cache if k[0] == self.sid]:
            self._mask_cache.pop(k, None)
        self._load_current()

    def _load_current(self):
        if not self.sid:
            return
        kind = self.canvas.kind
        if self.sid not in self._photo_cache:
            try:
                # original_raw — исходный файл микроскопа (BMP) без JPEG-сжатия:
                # чётче для дорисовок; если сервер не знает тип — откат на original
                try:
                    self._photo_cache[self.sid] = self.api.sample_image(self.sid, "original_raw")
                except Exception:
                    self._photo_cache[self.sid] = self.api.sample_image(self.sid, "original")
            except Exception as e:
                self.msg.setText(t("Не удалось загрузить: {e}", e=e)); return
        mkey = (self.sid, kind)
        if mkey not in self._mask_cache:
            try:
                self._mask_cache[mkey] = self.api.sample_image(self.sid, kind)
            except Exception as e:
                self.msg.setText(t("Не удалось загрузить маску: {e}", e=e)); return
        self.canvas.load(self._photo_cache[self.sid], self._mask_cache[mkey])
        self.zoom_label.setText(f"{int(self.canvas.zoom * 100)}%")
        try:
            m = self.api.metrics(self.sid)
            if m.get("ocr_text") is not None:
                self.ocr_edit.setText(str(m["ocr_text"]))
        except Exception:
            pass
        self.msg.setText(t("Образец {sid}, вкладка: {kind}", sid=self.sid, kind=self.canvas.kind))

    def save_mask(self):
        if not self.sid:
            return
        try:
            png = self.canvas.mask_png()
            self.api.save_mask(self.sid, self.canvas.kind, png)
            self._mask_cache[(self.sid, self.canvas.kind)] = png
            self.msg.setText(t("Маска сохранена."))
        except client_mod.ApiError as e:
            self.msg.setText(str(e))

    def recalc(self):
        if not self.sid:
            return
        try:
            d = self.api.recalc(self.sid)
            self.msg.setText(t("Пересчёт: d1={d1} d2={d2} l1..l4={l1},{l2},{l3},{l4} OCR={ocr}",
                               d1=d.get("d1"), d2=d.get("d2"),
                               l1=d.get("l1"), l2=d.get("l2"), l3=d.get("l3"), l4=d.get("l4"),
                               ocr=d.get("ocr_text")))
        except client_mod.ApiError as e:
            self.msg.setText(str(e))

    def apply_ocr(self):
        if not self.sid:
            return
        try:
            d = self.api.set_ocr(self.sid, float(self.ocr_edit.text().replace(",", ".")))
            self.msg.setText(t("Число шкалы: {v}", v=d.get("ocr_text")))
        except (ValueError, client_mod.ApiError) as e:
            self.msg.setText(str(e))

    def _clear_color(self, emoji: str):
        """Удаление цвета вкладки (как на сайте): пиксели ближайшего цвета -> чёрный."""
        colors = {"🔴": (255, 0, 0), "🟢": (0, 255, 0), "🔵": (0, 0, 255), "🟡": (255, 255, 0)}
        target = colors.get(emoji)
        if not target or self.canvas.mask.isNull():
            return
        self.canvas._push_undo()
        img = self.canvas.mask
        tr, tg, tb = target
        for y in range(img.height()):
            for x in range(img.width()):
                v = img.pixel(x, y)   # QRgb 0xAARRGGBB — быстрее pixelColor() в разы
                r = (v >> 16) & 255; g = (v >> 8) & 255; b = v & 255
                if abs(r - tr) + abs(g - tg) + abs(b - tb) < 150:
                    img.setPixel(x, y, 0)   # прозрачный (маска ARGB)
        self.canvas.update()
        self.msg.setText(t("Цвет {emoji} удалён.", emoji=emoji))

    def copy_mask(self):
        """Копирование сохранённой ручной маски текущего типа на выбранные образцы.
        Структура как на главной панели дорисовки (заказ 2026-12-29): список
        сессий сверху (фильтр), таблица образцов снизу — с чекбоксами получателей
        и сортировкой по клику на заголовки «№»/«Название»."""
        from PySide6.QtWidgets import (QDialog as _QDialog, QTableWidget as _QTW,
                                       QTableWidgetItem as _QTI, QListWidget as _QList,
                                       QVBoxLayout as _QV)
        if not self.sid:
            return
        rows = [r for r in getattr(self, "rows", []) if r.get("sample_id") != self.sid]
        dlg = _QDialog(self)
        dlg.setWindowTitle(t("Скопировать маску"))
        dlg.resize(480, 540)
        layout = _QV(dlg)
        layout.addWidget(QLabel(t("Тип: {kind}. Отметьте получателей галочками:", kind=self.canvas.kind)))
        # --- Сессии (фильтр) ---
        layout.addWidget(QLabel(t("Сессии")))
        sess = _QList(); sess.setMaximumHeight(130)
        layout.addWidget(sess)
        sess_ids = [None]
        sess.addItem(t("Все образцы ({n})", n=len(rows)))
        groups = {}
        for r in rows:
            sid_ = r.get("session_id")
            if sid_ is None:
                continue
            g = groups.setdefault(sid_, ["", 0]); g[1] += 1
            nm = r.get("session_name") or ""
            if nm and not g[0]:
                g[0] = nm
        for sid_, (nm, n) in sorted(groups.items(), key=lambda kv: kv[1][0].lower()):
            sess.addItem(f"{nm or sid_} ({n})"); sess_ids.append(sid_)
        n_none = sum(1 for r in rows if r.get("session_id") is None)
        if n_none:
            sess.addItem(t("Без сессии ({n})", n=n_none)); sess_ids.append("none")
        # --- Образцы (чекбоксы + сортировка) ---
        tbl = _QTW(0, 3)
        tbl.verticalHeader().setVisible(False)
        tbl.horizontalHeader().setSectionsClickable(True)
        tbl.setSelectionBehavior(_QTW.SelectRows)
        layout.addWidget(tbl, stretch=1)
        state = {"filt": None, "col": 0, "asc": True}

        def render():
            filt, col, asc = state["filt"], state["col"], state["asc"]
            rr = [r for r in rows if filt is None or
                  (("none" if r.get("session_id") is None else r.get("session_id")) == filt)]
            if col == 2:
                rr.sort(key=lambda r: (r.get("filename") or "").lower())
            elif col == 1:
                rr.sort(key=lambda r: (r.get("session_seq") is None,
                                       r.get("session_seq") or 0, r.get("filename") or ""))
            if not asc:
                rr.reverse()
            labels = [t("Выбор"), "№", t("Название")]
            labels[col] += " ▲" if asc else " ▼"
            tbl.setHorizontalHeaderLabels(labels)
            tbl.blockSignals(True); tbl.setRowCount(len(rr))
            for i, r in enumerate(rr):
                cb = _QTI("")
                cb.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
                cb.setCheckState(Qt.Unchecked); cb.setData(256, r.get("sample_id"))
                tbl.setItem(i, 0, cb)
                seq = r.get("session_seq")
                tbl.setItem(i, 1, _QTI(str(seq) if seq is not None else ""))
                it = _QTI(r.get("filename") or r.get("sample_id") or "")
                it.setData(256, r.get("sample_id"))
                tbl.setItem(i, 2, it)
            tbl.blockSignals(False)

        def on_header(c):
            if c == 0:
                return
            state["asc"] = (not state["asc"]) if state["col"] == c else True
            state["col"] = c
            render()

        def on_sess(row):
            if 0 <= row < len(sess_ids):
                state["filt"] = sess_ids[row]
                render()

        tbl.horizontalHeader().sectionClicked.connect(on_header)
        sess.currentRowChanged.connect(on_sess)
        sess.setCurrentRow(0)
        b = QPushButton(t("Применить"))
        b.clicked.connect(lambda: self._do_copy(dlg, tbl))
        layout.addWidget(b)
        dlg.exec()

    def _do_copy(self, dlg, tbl):
        """Получатели: отмеченные галочки; если галочек нет — выбранные строки.
        Результат — во всплывающем окне: раньше ошибки («нет сохранённой маски»,
        «нет доступа») прятались в маленькой подписи, и пользователь не замечал,
        что маска не скопировалась."""
        from PySide6.QtWidgets import QMessageBox as _MB
        targets = []
        for i in range(tbl.rowCount()):
            cb = tbl.item(i, 0)
            if cb is not None and cb.checkState() == Qt.Checked:
                v = cb.data(256)
                if v:
                    targets.append(v)
        if not targets:
            for it in tbl.selectedItems():   # выделенные строки без галочек
                v = it.data(256)
                if v and v not in targets:
                    targets.append(v)
        if not targets:
            _MB.information(dlg, t("Ничего не выбрано"),
                            t("Отметьте получателей галочками в колонке «Выбор»\n"
                              "или выделите строки в таблице."))
            return
        try:
            d = self.api.copy_mask(self.sid, self.canvas.kind, targets)
            copied = (d or {}).get("copied") or []
            errs = (d or {}).get("errors") or []
            txt = t("Маска скопирована на {n} образцов.", n=len(copied)) if copied else t("Ничего не скопировано.")
            if errs:
                txt += t("\nОшибки:\n") + "\n".join(str(e) for e in errs[:10])
            self.msg.setText(txt.split("\n")[0])
            _MB.information(dlg, t("Копирование маски"), txt)
        except client_mod.ApiError as e:
            self.msg.setText(str(e))
            _MB.critical(dlg, t("Копирование маски"), str(e))
        dlg.accept()

    def reanalyze(self):
        if not self.sid:
            return
        try:
            d = self.api.reanalyze(self.sid)
            self.msg.setText(t("Переанализ ИИ: d1={d1} d2={d2} OCR={ocr}",
                               d1=d.get("d1"), d2=d.get("d2"), ocr=d.get("ocr_text")))
            # Маски на сервере заменились — сбрасываем кэш и грузим свежие
            self._photo_cache.pop(self.sid, None)
            for k in [k for k in self._mask_cache if k[0] == self.sid]:
                self._mask_cache.pop(k, None)
            self._load_current()
        except client_mod.ApiError as e:
            self.msg.setText(str(e))
