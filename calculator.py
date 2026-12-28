"""Порт core/calculator.py (сервер) — только нужное десктопному клиенту:
HV, K1c по Анстису и Niihara + правило применимости Niihara.
Локальные значения HV/K1c — предварительные: финальный экспорт делает сервер."""
import math

G = 9.80665


def to_kgf(P: float, unit: str) -> float:
    if unit == "gf":
        return P / 1000.0
    if unit == "kgf":
        return P
    if unit == "N":
        return P / G
    raise ValueError(f"Неизвестная единица P: {unit}")


def to_newton(P: float, unit: str) -> float:
    if unit == "gf":
        return P * G / 1000.0
    if unit == "kgf":
        return P * G
    if unit == "N":
        return P
    raise ValueError(f"Неизвестная единица P: {unit}")


def niihara_range_note(d_um: float, l_um: float):
    """Условие применимости Niihara: 0,25 < l/a < 2,5 (a = d/2).
    None — условие выполняется; иначе текст невыполненного условия."""
    if not d_um or not l_um:
        return None
    ratio = l_um / (d_um / 2.0)
    if ratio <= 0.25:
        return "0,25 < l/a"
    if ratio >= 2.5:
        return "l/a < 2,5"
    return None


def calc_hv(P: float, unit_P: str, d_um: float) -> float:
    """HV в кгс/мм². P в unit_P ('gf'|'kgf'|'N'), d_um — средняя диагональ в мкм."""
    if d_um <= 0:
        return 0.0
    d_mm = d_um / 1000.0
    return 1.8544 * to_kgf(P, unit_P) / (d_mm ** 2)


def calc_k1c_anstis(P: float, unit_P: str, E_gpa: float, HV: float,
                    d_um: float, l_um: float) -> float:
    """K1c по Анстису, МПа·м^0.5. HV — в кгс/мм²."""
    if HV <= 0 or d_um <= 0:
        return 0.0
    c_um = d_um / 2.0 + l_um
    if c_um <= 0:
        return 0.0
    return 0.016 * math.sqrt(E_gpa / (HV * 0.00980665)) * to_newton(P, unit_P) / (c_um ** 1.5) * 1000.0


def calc_k1c_niihara(P: float, unit_P: str, E_gpa: float, HV: float,
                      d_um: float, l_um: float) -> float:
    """K1c по Niihara (Palmqvist), МПа·м^0.5. Вне диапазона 0,25 < l/a < 2,5
    возвращает 0.0 — вызывающий код показывает условие вместо числа."""
    if HV <= 0 or d_um <= 0 or l_um <= 0:
        return 0.0
    if niihara_range_note(d_um, l_um) is not None:
        return 0.0
    a_um = d_um / 2.0
    return 0.0089 * (E_gpa / (HV * 0.00980665)) ** 0.4 * to_newton(P, unit_P) / (a_um * math.sqrt(l_um)) * 1000.0


def compute_row(d_avg, l_avg, P, unit_P, E_gpa):
    """Локальный расчёт строки таблицы. При issues scale/imp — HV/K1c = '—'
    (в вызывающем коде по флагу issues, здесь считаем только числа)."""
    if not d_avg or d_avg <= 0:
        return {"hv": "—", "k1c_anstis": "—", "k1c_niihara": "—"}
    hv = calc_hv(P, unit_P, d_avg)
    k_ans = calc_k1c_anstis(P, unit_P, E_gpa, hv, d_avg, l_avg or 0.0)
    note = niihara_range_note(d_avg, l_avg or 0.0)
    k_nii = note if note else calc_k1c_niihara(P, unit_P, E_gpa, hv, d_avg, l_avg or 0.0)
    return {"hv": round(hv, 2), "k1c_anstis": round(k_ans, 3),
            "k1c_niihara": (note if note else round(k_nii, 3))}


# ================== Полный набор формул K1c (порт core/calculator.py сервера) ====
# Табл. 4 PMC6981786: те же формулы, что на сайте и в экспорте — значения
# в приложении совпадают с сервером до третьего знака.

def palmqvist_range_note(d_um: float, l_um: float):
    """Palmqvist-формулы (Casellas/Palmqvist/Shetty): короткие трещины, l/a < 2,5."""
    if not d_um or not l_um:
        return None
    return "l/a < 2,5" if l_um / (d_um / 2.0) >= 2.5 else None


def median_range_note(d_um: float, l_um: float):
    """Median-формулы (Evans–Charles/Tanaka/NMH): длинные трещины, c/a ≥ 2,5 (c = a + l)."""
    if not d_um or not l_um:
        return None
    return "c/a ≥ 2,5" if (d_um / 2.0 + l_um) / (d_um / 2.0) < 2.5 else None


K1C_FORMULAS = ["casellas", "palmqvist", "shetty", "niihara",
                "anstis", "evans_charles", "tanaka", "nmh", "lankford"]
K1C_NAMES = {"casellas": "Casellas", "palmqvist": "Palmqvist", "shetty": "Shetty",
             "niihara": "Niihara", "anstis": "Anstis", "evans_charles": "Evans–Charles",
             "tanaka": "Tanaka", "nmh": "NMH", "lankford": "Lankford"}
DEFAULT_K1C_FORMULAS = ["anstis", "niihara"]


def _si(P, unit_P, E_gpa, HV, d_um, l_um):
    """Перевод в СИ: (P_N, E_Па, H_Па, a_м, l_м)."""
    return to_newton(P, unit_P), E_gpa * 1e9, HV * 0.00980665 * 1e9, (d_um / 2.0) * 1e-6, l_um * 1e-6


def calc_k1c_casellas(P, unit_P, E_gpa, HV, d_um, l_um):
    """Casellas (Palmqvist): 0.024 * (P/c^1.5) * (E/H)^0.5, c = a + l."""
    if HV <= 0 or d_um <= 0 or l_um <= 0:
        return 0.0
    P_N, E_Pa, H_Pa, a_m, l_m = _si(P, unit_P, E_gpa, HV, d_um, l_um)
    return 0.024 * (E_Pa / H_Pa) ** 0.5 * P_N / ((a_m + l_m) ** 1.5) / 1e6


def calc_k1c_palmqvist(P, unit_P, E_gpa, HV, d_um, l_um, l_sum_um=None):
    """Palmqvist: 0.0028 * sqrt(HV * P / T), HV в N/mm², T = l1+l2+l3+l4 в мм."""
    if HV <= 0 or not l_sum_um or l_sum_um <= 0:
        return 0.0
    HV_mm2 = HV * 9.80665  # кгс/мм² → N/мм²
    return 0.0028 * math.sqrt(HV_mm2 * to_newton(P, unit_P) / (l_sum_um / 1000.0))


def calc_k1c_shetty(P, unit_P, E_gpa, HV, d_um, l_um):
    """Shetty et al. (Palmqvist): 0.0319 * P / (a * sqrt(l))."""
    if HV <= 0 or d_um <= 0 or l_um <= 0:
        return 0.0
    P_N, _E, _H, a_m, l_m = _si(P, unit_P, E_gpa, HV, d_um, l_um)
    return 0.0319 * P_N / (a_m * math.sqrt(l_m)) / 1e6


def calc_k1c_evans_charles(P, unit_P, E_gpa, HV, d_um, l_um):
    """Evans & Charles (median): 0.0752 * P / c^1.5, c = a + l."""
    if HV <= 0 or d_um <= 0 or l_um <= 0:
        return 0.0
    P_N, _E, _H, a_m, l_m = _si(P, unit_P, E_gpa, HV, d_um, l_um)
    return 0.0752 * P_N / ((a_m + l_m) ** 1.5) / 1e6


def calc_k1c_tanaka(P, unit_P, E_gpa, HV, d_um, l_um):
    """Tanaka (median): 0.0725 * P / c^1.5, c = a + l."""
    if HV <= 0 or d_um <= 0 or l_um <= 0:
        return 0.0
    P_N, _E, _H, a_m, l_m = _si(P, unit_P, E_gpa, HV, d_um, l_um)
    return 0.0725 * P_N / ((a_m + l_m) ** 1.5) / 1e6


def calc_k1c_nmh(P, unit_P, E_gpa, HV, d_um, l_um):
    """Niihara–Morena–Hasselman (median): 0.0309 * (E/H)^0.4 * P / c^1.5."""
    if HV <= 0 or d_um <= 0 or l_um <= 0:
        return 0.0
    P_N, E_Pa, H_Pa, a_m, l_m = _si(P, unit_P, E_gpa, HV, d_um, l_um)
    return 0.0309 * (E_Pa / H_Pa) ** 0.4 * P_N / ((a_m + l_m) ** 1.5) / 1e6


def calc_k1c_lankford(P, unit_P, E_gpa, HV, d_um, l_um):
    """Lankford (любой тип): 0.0782 * H * sqrt(a) * (E/H)^0.4 * (c/a)^-1.56. Без P."""
    if HV <= 0 or d_um <= 0 or l_um <= 0:
        return 0.0
    _P, E_Pa, H_Pa, a_m, l_m = _si(P, unit_P, E_gpa, HV, d_um, l_um)
    return 0.0782 * H_Pa * math.sqrt(a_m) * (E_Pa / H_Pa) ** 0.4 * ((a_m + l_m) / a_m) ** -1.56 / 1e6


def calc_k1c(key, P, unit_P, E_gpa, HV, d_um, l_um, l_sum_um=None):
    """Диспетчер по ключу формулы (K1C_FORMULAS). Неизвестный ключ → 0.0."""
    m = globals().get("calc_k1c_" + str(key))
    if not callable(m):
        return 0.0
    if key == "palmqvist":
        return m(P, unit_P, E_gpa, HV, d_um, l_um, l_sum_um)
    return m(P, unit_P, E_gpa, HV, d_um, l_um)


def _k1c_range_note(key, d_um, l_avg):
    """Условие применимости формулы (как в экспорте сервера): None — применима."""
    if key == "niihara":
        return niihara_range_note(d_um, l_avg)
    if key in ("casellas", "shetty", "palmqvist"):
        return palmqvist_range_note(d_um, l_avg)
    if key in ("evans_charles", "tanaka", "nmh"):
        return median_range_note(d_um, l_avg)
    return None


def compute_all(d_avg, l_avg, l_sum, P, unit_P, E_gpa, formulas):
    """HV + K1c по ВСЕМ выбранным формулам (зеркало расчёта экспорта сервера).
    Возврат: {"hv": число|'—', "k1c_<ключ>": число|текст условия|'—'}."""
    out = {"hv": "—"}
    for k in formulas:
        out["k1c_" + k] = "—"
    if not d_avg or d_avg <= 0 or l_avg is None:
        return out
    hv = calc_hv(P, unit_P, d_avg)
    out["hv"] = round(hv, 2)
    for key in formulas:
        note = _k1c_range_note(key, d_avg, l_avg)
        if note:
            out["k1c_" + key] = note
        else:
            out["k1c_" + key] = round(
                calc_k1c(key, P, unit_P, E_gpa, hv, d_avg, l_avg, l_sum), 3)
    return out
