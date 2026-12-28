"""Конфигурация и идентичность устройства десктопного клиента.

- config.json: %APPDATA%/FractureDesktop/ (Linux: ~/.config/FractureDesktop/).
  Хранит только device_id и base_url — API-ключ туда НЕ пишется (см. credentials.py).
- fingerprint_hash: sha256(MachineGuid + серийник диска) на Windows, только хеш.
  На остальных платформах — fallback от platform.node() + MAC-адреса (uuid.getnode()).
"""
import hashlib
import json
import os
import platform
import subprocess
import uuid


def config_dir() -> str:
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        d = os.path.join(base, "FractureDesktop")
    else:
        d = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                         "FractureDesktop")
    os.makedirs(d, exist_ok=True)
    return d


def config_path() -> str:
    return os.path.join(config_dir(), "config.json")


def load_config() -> dict:
    try:
        with open(config_path(), encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def save_config(cfg: dict) -> None:
    with open(config_path(), "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=2)


def get_device_id() -> str:
    cfg = load_config()
    if cfg.get("device_id"):
        return cfg["device_id"]
    device_id = str(uuid.uuid4())
    cfg["device_id"] = device_id
    cfg.setdefault("base_url", "https://hv-k1c.art")
    save_config(cfg)
    return device_id


def _windows_machine_guid() -> str:
    try:
        import winreg  # noqa: PLC0415 — Windows-only
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SOFTWARE\Microsoft\Cryptography") as k:
            return str(winreg.QueryValueEx(k, "MachineGuid")[0])
    except Exception:
        return ""


def _windows_disk_serial() -> str:
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_DiskDrive | Select-Object -First 1 -ExpandProperty SerialNumber)"],
            capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
        return out
    except Exception:
        return ""


def fingerprint_hash() -> str:
    """Отпечаток устройства. ВЫЧИСЛЯЕТСЯ ОДИН РАЗ и кэшируется в config.json.

    PowerShell-серийник диска может давать разные результаты от запуска к
    запуску (порядок перечисления дисков, USB-накопители, отказ/таймаут
    PowerShell), а сервер сверяет X-Device-Fingerprint с привязанным при
    КАЖДОМ запросе — плавающий отпечаток = 401 «чужое устройство» и постоянные
    вылёты на страницу входа (в аудите сервера: device/fingerprint mismatch).
    Кэш делает отпечаток стабильным навсегда."""
    cfg = load_config()
    cached = str(cfg.get("fingerprint_hash") or "").strip()
    if cached:
        return cached
    computed = _compute_fingerprint()
    cfg["fingerprint_hash"] = computed
    save_config(cfg)
    return computed


def _compute_fingerprint() -> str:
    if os.name == "nt":
        raw = _windows_machine_guid() + "|" + _windows_disk_serial()
        if raw.strip("|"):
            return hashlib.sha256(raw.encode()).hexdigest()
    return hashlib.sha256((platform.node() + "|" + str(uuid.getnode())).encode()).hexdigest()
