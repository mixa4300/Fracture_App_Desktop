"""Хранение API-ключа и (опционально) логина с паролем.

Windows: Windows Credential Manager через advapi32 (CredWriteW/CredReadW).
Если Credential Manager недоступен/отказывает (корпоративные политики,
нестандартные сборки) — запасной вариант: файлы в каталоге конфига
(key_fallback.txt / login_fallback.json; ключ открытым текстом).
Fallback-файлы также используются на Linux/dev.
Пароль хранится только по явной галочке «Запомнить меня» на входе.
"""
import json
import os

_TARGET = "FractureDesktop.ApiKey"
_LOGIN_TARGET = "FractureDesktop.Login"
_CRED_TYPE_GENERIC = 1
_PERSIST_LOCAL_MACHINE = 2
_PERSIST_SESSION = 1


def _win32cred():
    import ctypes
    from ctypes import wintypes

    class CREDENTIAL(ctypes.Structure):
        _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD),
                    ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
                    ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
                    ("CredentialBlob", wintypes.LPVOID), ("Persist", wintypes.DWORD),
                    ("UserName", wintypes.LPWSTR)]

    # use_last_error — иначе get_last_error() всегда 0 и причину отказа не видно;
    # argtypes/restype — без них на x64 возможны обрезание указателей и неверный BOOL.
    advapi = ctypes.WinDLL("advapi32.dll", use_last_error=True)
    advapi.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIAL), wintypes.DWORD]
    advapi.CredWriteW.restype = wintypes.BOOL
    advapi.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                 ctypes.POINTER(ctypes.POINTER(CREDENTIAL))]
    advapi.CredReadW.restype = wintypes.BOOL
    advapi.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    advapi.CredDeleteW.restype = wintypes.BOOL
    advapi.CredFree.argtypes = [ctypes.c_void_p]
    advapi.CredFree.restype = None
    return advapi, CREDENTIAL, wintypes


def _cred_write(target: str, text: str) -> bool:
    """Записать текст в Credential Manager; True — успех. Две persist-попытки
    (LOCAL_MACHINE, затем SESSION). Буфер держим живым до конца вызова."""
    import ctypes
    advapi, CREDENTIAL, wintypes = _win32cred()
    blob = text.encode("utf-16-le")
    buf = ctypes.create_string_buffer(blob, len(blob))
    cred = CREDENTIAL()
    cred.Type = _CRED_TYPE_GENERIC
    cred.TargetName = target
    cred.CredentialBlobSize = len(blob)
    cred.CredentialBlob = ctypes.cast(buf, wintypes.LPVOID)
    for persist in (_PERSIST_LOCAL_MACHINE, _PERSIST_SESSION):
        cred.Persist = persist
        ctypes.set_last_error(0)
        if advapi.CredWriteW(ctypes.byref(cred), 0):
            return True
    return False


def _cred_read(target: str):
    """Прочитать текст из Credential Manager; None — нет записи/отказ."""
    import ctypes
    advapi, CREDENTIAL, wintypes = _win32cred()
    cred_ptr = ctypes.POINTER(ctypes.POINTER(CREDENTIAL))()
    if not advapi.CredReadW(target, _CRED_TYPE_GENERIC, 0, ctypes.byref(cred_ptr)):
        return None
    try:
        cred = cred_ptr.contents.contents
        raw = ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
        return raw.decode("utf-16-le", errors="ignore").strip() or None
    finally:
        advapi.CredFree(cred_ptr)


def _cred_delete(target: str) -> None:
    try:
        if os.name == "nt":
            advapi, _C, _w = _win32cred()
            advapi.CredDeleteW(target, _CRED_TYPE_GENERIC, 0)
    except Exception:
        pass


def _write_file(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def _read_file(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read().strip() or None
    except OSError:
        return None


def _fallback_path() -> str:
    from config import config_dir  # локальный импорт: config.py не зависит от этого модуля
    return os.path.join(config_dir(), "key_fallback.txt")


def _login_path() -> str:
    from config import config_dir
    return os.path.join(config_dir(), "login_fallback.json")


# --- API-ключ ---

def store_key(key: str) -> None:
    """Сохранить ключ: Credential Manager (LOCAL_MACHINE, затем SESSION),
    при отказе — fallback-файл."""
    if os.name != "nt":
        _write_file(_fallback_path(), key)
        return
    if _cred_write(_TARGET, key):
        return
    # Credential Manager отказал — ключ не теряем, кладём в fallback-файл
    _write_file(_fallback_path(), key)


def load_key():
    if os.name != "nt":
        return _read_file(_fallback_path())
    # Credential Manager может и «отказать», и бросить исключение — не даём
    # этому убить чтение fallback-файла (ключ не должен теряться)
    try:
        text = _cred_read(_TARGET)
    except Exception:
        text = None
    if text:
        return text
    return _read_file(_fallback_path())


def delete_key() -> None:
    _cred_delete(_TARGET)
    try:
        os.remove(_fallback_path())
    except OSError:
        pass


# --- логин + пароль (только по галочке «Запомнить меня») ---

def store_login(username: str, password: str) -> None:
    payload = json.dumps({"username": username, "password": password}, ensure_ascii=False)
    if os.name != "nt":
        _write_file(_login_path(), payload)
        return
    if _cred_write(_LOGIN_TARGET, payload):
        return
    _write_file(_login_path(), payload)


def load_login():
    """{'username': ..., 'password': ...} или None."""
    if os.name != "nt":
        text = _read_file(_login_path())
    else:
        text = _cred_read(_LOGIN_TARGET) or _read_file(_login_path())
    if not text:
        return None
    try:
        d = json.loads(text)
    except ValueError:
        return None
    if d.get("username") and d.get("password"):
        return {"username": str(d["username"]), "password": str(d["password"])}
    return None


def delete_login() -> None:
    _cred_delete(_LOGIN_TARGET)
    try:
        os.remove(_login_path())
    except OSError:
        pass