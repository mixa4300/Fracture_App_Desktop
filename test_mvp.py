"""Тесты MVP без сети: калькулятор + UI (offscreen) + клиент (мок).

Запуск:
  LD_LIBRARY_PATH=/m2/RFA/gsasii/venv/lib \
  QT_QPA_PLATFORM=offscreen PYTHONPATH=<PySide6 site-packages> python3 test_mvp.py
На Windows: python test_mvp.py

Раскладка колонок (как на сайте): 0=✓ 1=№ 2=Файл 3=P 4=E 5=d1 6=d2 7=d_ср
8..11=l1..l4 12=l_ср 13=Шкала 14=HV 15=K1c Анстис 16=K1c Niihara.
"""
import base64, os, sys
import calculator

fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" | " + str(extra)[:140] if extra else ""), flush=True)
    if not cond: fails.append(name)

# --- калькулятор: эталон из скилла fracture-app (демо-значения главной) ---
# d_avg=(31.0+31.3)/2=31.15, l_avg=13.325, P=1 kgf, E=200 -> HV=1910.64, Ans=3.335, Nii=3.988
d_avg, l_avg = (31.0 + 31.3) / 2, (15.9 + 10.7 + 9.5 + 16.4) / 4
hv = calculator.calc_hv(1, "kgf", d_avg)
check("HV по серверной формуле (1.8544/(d/1000)^2)", abs(hv - 1911.12) < 0.1, hv)
check("Anstis эталон 3.335", abs(calculator.calc_k1c_anstis(1, "kgf", 200, hv, d_avg, l_avg) - 3.335) < 0.01)
check("Niihara эталон 3.988", abs(calculator.calc_k1c_niihara(1, "kgf", 200, hv, d_avg, l_avg) - 3.988) < 0.01)
check("Niihara вне диапазона -> 0 + условие", calculator.calc_k1c_niihara(1, "kgf", 200, hv, 10, 30) == 0.0
      and calculator.niihara_range_note(10, 30) == "l/a < 2,5")
check("compute_row: короткая трещина -> условие", calculator.compute_row(30, 3, 1, "kgf", 200)["k1c_niihara"] == "0,25 < l/a")
check("compute_row: нет d -> прочерки", calculator.compute_row(None, 5, 1, "kgf", 200) == {"hv": "—", "k1c_anstis": "—", "k1c_niihara": "—"})

# --- UI offscreen: _on_done заполняет таблицу и считает HV/K1c ---
from PySide6.QtCore import Qt, QBuffer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QTableWidgetItem
import client as client_mod
import app as app_mod

app = QApplication([])
api = client_mod.ApiClient("http://127.0.0.1:8000", "dev-test", "fp-test")
win = app_mod.MainWindow(api)
# 2x2 белый JPEG, сгенерирован Qt (QImage -> QBuffer)
_img = QImage(2, 2, QImage.Format_RGB888); _img.fill(0xFFFFFF)
_buf = QBuffer(); _buf.open(QBuffer.WriteOnly); _img.save(_buf, "JPG")
tiny = base64.b64encode(_buf.data()).decode(); _buf.close()
res = {"filename": "22_001.bmp", "sample_id": "aaaaaaaaaa", "d1": 28.02, "d2": 29.33,
       "d_avg": 28.68, "l1": 42.91, "l2": 31.16, "l3": 38.57, "l4": 31.46, "l_avg": 36.03,
       "ocr_text": "15", "issues": "", "annotated_images": {"overlay": tiny}}
win._on_done([res], [])
check("строка в таблице", win.table.rowCount() == 1, win.table.rowCount())
check("HV посчитан локально (кол. 14, P=1, d=28.68)", win.table.item(0, 14).text() != "—", win.table.item(0, 14).text())
check("Шкала = ocr_text как есть (кол. 13)", win.table.item(0, 13).text() == "15", win.table.item(0, 13).text())
check("d1 — 3 знака (кол. 5)", win.table.item(0, 5).text() == "28.020", win.table.item(0, 5).text())
check("P/E — как введены (кол. 3, 4)", win.table.item(0, 3).text() == "1.0" and win.table.item(0, 4).text() == "200.0",
      (win.table.item(0, 3).text(), win.table.item(0, 4).text()))
check("размерности в заголовках", "мкм" in win.table.horizontalHeaderItem(5).text()
      and "кгс/мм²" in win.table.horizontalHeaderItem(14).text(),
      win.table.horizontalHeaderItem(5).text())
# ячейки кроме ✓/P/E — нередактируемые
ro = not (win.table.item(0, 5).flags() & Qt.ItemIsEditable) and not (win.table.item(0, 14).flags() & Qt.ItemIsEditable)
ed = bool(win.table.item(0, 3).flags() & Qt.ItemIsEditable) and bool(win.table.item(0, 4).flags() & Qt.ItemIsEditable)
check("read-only кроме P/E", ro and ed)
win._on_row_selected(0)
check("превью не упало при выборе строки", True)
# issues -> «—» в HV/K1c
res2 = dict(res); res2["sample_id"] = "bbbbbbbbbb"; res2["issues"] = "scale"; res2["filename"] = "22_002.bmp"
win._on_done([res2], [])
check("issues=scale -> '—' в HV (кол. 14)", win.table.item(1, 14).text() == "—", win.table.item(1, 14).text())
# правка P (кол. 3) пересчитывает HV
win.table.setCurrentCell(0, 3)
win.table.item(0, 3).setText("2")
win._on_item_changed(win.table.item(0, 3))
check("правка P пересчитывает HV", win.table.item(0, 14).text() not in ("—", ""), win.table.item(0, 14).text())
# галочка переживает перерисовку; сортировка по № не ломает таблицу
win.table.item(0, 0).setCheckState(Qt.Checked)
win._sort_by_col(1)
check("сортировка по № работает", win.table.rowCount() == 2, win.table.rowCount())
win._render()
check("галочка сохранена после _render", win.table.item(0, 0).checkState() == Qt.Checked
      or win.table.item(1, 0).checkState() == Qt.Checked)
# смена единиц обновляет заголовок P
win._on_p_unit_changed("N")
check("заголовок P следует за единицами", win.table.horizontalHeaderItem(3).text() == "P (Н)",
      win.table.horizontalHeaderItem(3).text())
win._on_p_unit_changed("kgf")

print(f"ИТОГ: {len(fails)} FAIL" if fails else "ВСЕ ТЕСТЫ ПРОШЛИ")
sys.exit(1 if fails else 0)
