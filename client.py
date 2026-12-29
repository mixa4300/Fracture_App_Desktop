"""HTTP-клиент сервера Fracture App (hv-k1c.art).

Два канала авторизации:
- cookie-сессия (один раз, для выдачи ключа): login() -> issue_key();
- Bearer-ключ + X-Device-Id + X-Device-Fingerprint — всё остальное.
"""
import os

import requests

from i18n import t


class ApiError(Exception):
    pass


class ApiClient:
    def __init__(self, base_url: str, device_id: str = "", fingerprint: str = ""):
        self.base_url = base_url.rstrip("/")
        self.device_id = device_id
        self.fingerprint = fingerprint
        self._session = requests.Session()  # cookie-сессия для логина/выдачи ключа
        self._key = None

    # --- авторизация ---
    def _store_session_cookie(self, resp) -> None:
        """Сервер ставит Secure-cookie; по plain HTTP (локальная проверка)
        requests его не хранит — снимаем secure-флаг вручную."""
        from requests.cookies import create_cookie
        try:
            raws = resp.raw.headers.getlist("Set-Cookie")
        except Exception:
            raws = [v for k, v in resp.headers.items() if k.lower() == "set-cookie"]
        for raw in raws:
            first = raw.split(";", 1)[0]
            if "=" not in first:
                continue
            name, value = first.split("=", 1)
            self._session.cookies.set_cookie(
                create_cookie(name, value, domain="", path="/", secure=False))

    def _net(self, fn, *a, **kw):
        """Единая точка сетевых вызовов: обрывы соединения (VPN вкл/выкл, сервер
        лёг, таймаут) и HTTP-ошибки превращаем в ПОНЯТНУЮ ApiError — в диалогах
        не должно быть traceback'ов и технических текстов (заказ юзера
        2026-12-29). Полный текст технический — только в логи."""
        try:
            return fn(*a, **kw)
        except requests.exceptions.RequestException as e:
            resp = getattr(e, "response", None)
            code = getattr(resp, "status_code", None)
            if code:
                raise ApiError(t("Сервер ответил ошибкой (HTTP {code}). Повторите запрос; "
                                 "если ошибка повторяется — напишите в поддержку: hv_k1c@bk.ru",
                                 code=code)) from e
            raise ApiError(t("Ошибка сети — сервер не ответил (соединение прервано). "
                             "Повторите запрос: возможно, связь пропала случайно. "
                             "Если ошибка повторяется, попробуйте сменить сеть или "
                             "переподключиться. Если это не поможет — напишите нам "
                             "через сайт или в поддержку: hv_k1c@bk.ru")) from e

    def login(self, username: str, password: str) -> dict:
        r = self._net(self._session.post, f"{self.base_url}/api/login",
                               json={"username": username, "password": password}, timeout=10)
        self._store_session_cookie(r)
        d = r.json()
        # two_factor_required: вызывающий код попросит код и вызовет login_2fa.
        if not d.get("ok") and not d.get("two_factor_required"):
            raise ApiError(d.get("error") or t("Неверное имя или пароль"))
        return d

    def login_2fa(self, username: str, code: str) -> dict:
        """Второй шаг входа админа: код из Telegram (сессия — та же cookie)."""
        r = self._net(self._session.post, f"{self.base_url}/api/login/2fa",
                               json={"username": username, "code": code}, timeout=10)
        self._store_session_cookie(r)
        d = r.json()
        if not d.get("ok"):
            raise ApiError(d.get("error") or t("Код неверен"))
        return d

    def change_password(self, old_password: str, new_password: str) -> dict:
        r = self._net(requests.post, f"{self.base_url}/api/me/password", json={
            "old_password": old_password, "new_password": new_password},
            headers=self._headers(), timeout=10)
        d = r.json()
        if r.status_code != 200 or d.get("error"):
            raise ApiError(d.get("error") or t("Смена пароля не удалась (HTTP {code})", code=r.status_code))
        return d

    def update_session(self, session_id: int, name: str, material: str = "",
                       p_value=None, p_unit: str = "kgf", notes: str = "") -> dict:
        r = self._net(requests.post, f"{self.base_url}/api/sessions/{session_id}", json={
            "name": name, "material": material, "p_value": p_value,
            "p_unit": p_unit, "notes": notes}, headers=self._headers(), timeout=10)
        d = r.json()
        if r.status_code != 200 or d.get("error"):
            raise ApiError(d.get("error") or t("Сохранение сессии не удалось (HTTP {code})", code=r.status_code))
        return d

    def preview(self, sample_id: str) -> dict:
        """Превью образца с сервера: {original, cracks, scale, overlay,
        annotated_images: {cracks, scale, scale_crop, overlay}, ocr_text} — base64."""
        r = self._net(requests.get, f"{self.base_url}/api/samples/{sample_id}/preview",
                         headers=self._headers(), timeout=10)
        d = r.json()
        if r.status_code != 200 or d.get("error"):
            raise ApiError(d.get("error") or t("Превью недоступно (HTTP {code})", code=r.status_code))
        return d

    def delete_session(self, session_id: int) -> dict:
        r = self._net(requests.delete, f"{self.base_url}/api/sessions/{session_id}",
                            headers=self._headers(), timeout=10)
        d = r.json()
        if r.status_code != 200 or d.get("error"):
            raise ApiError(d.get("error") or t("Удаление сессии не удалось (HTTP {code})", code=r.status_code))
        return d

    def metrics(self, sample_id: str) -> dict:
        r = self._net(requests.get, f"{self.base_url}/api/samples/{sample_id}/metrics",
                         headers=self._headers(), timeout=10)
        self._net(r.raise_for_status)
        return r.json()

    def trash_sample(self, sample_id: str) -> dict:
        r = self._net(requests.post, f"{self.base_url}/api/samples/{sample_id}/trash",
                          headers=self._headers(), timeout=10)
        d = r.json()
        if r.status_code != 200 or d.get("error"):
            raise ApiError(d.get("error") or t("Удаление не удалось (HTTP {code})", code=r.status_code))
        return d

    def move_sample(self, sample_id: str, session_id: int) -> dict:
        r = self._net(requests.post, f"{self.base_url}/api/samples/{sample_id}/session",
                          json={"session_id": session_id}, headers=self._headers(), timeout=10)
        d = r.json()
        if r.status_code != 200 or d.get("error"):
            raise ApiError(d.get("error") or t("Перемещение не удалось (HTTP {code})", code=r.status_code))
        return d

    def save_batch_values(self, items: list) -> dict:
        """Автосохранение P/E строк таблицы (samples.p / samples.e на сервере)."""
        r = self._net(requests.post, f"{self.base_url}/api/samples/batch-values",
                          json={"items": items}, headers=self._headers(), timeout=10)
        d = r.json()
        if r.status_code != 200 or d.get("error"):
            raise ApiError(d.get("error") or t("Сохранение P/E не удалось (HTTP {code})", code=r.status_code))
        return d

    def analyze_masks(self, paths, session_id=None):
        """Продвинутый режим: готовые маски (_impression_cracks + _scale_numbers).
        Возвращает (results, errors) как /analyze/ai."""
        import os
        files = [("files", (os.path.basename(p), open(p, "rb"))) for p in paths]
        data = {"session_id": str(session_id)} if session_id else None
        try:
            r = self._net(requests.post, f"{self.base_url}/analyze/masks", files=files, data=data,
                             headers=self._headers(), timeout=300)
            d = r.json()
            if d.get("error"):
                raise ApiError(d["error"])
            return d.get("results", []), d.get("errors", [])
        finally:
            for _, fh in files:
                fh[1].close()

    def copy_mask(self, sample_id: str, kind: str, targets: list) -> dict:
        r = self._net(requests.post, f"{self.base_url}/api/samples/{sample_id}/copy-mask",
                         json={"kind": kind, "targets": targets},
                         headers=self._headers(), timeout=120)
        d = r.json()
        if r.status_code != 200 or d.get("error"):
            raise ApiError(d.get("error") or t("Копирование маски не удалось (HTTP {code})", code=r.status_code))
        return d

    def me(self) -> dict:
        r = self._net(requests.get, f"{self.base_url}/api/me", headers=self._headers(), timeout=10)
        d = r.json()
        if r.status_code != 200 or not d:
            raise ApiError(d.get("error") if isinstance(d, dict) else t("Профиль недоступен"))
        return d

    def update_profile(self, full_name: str, email: str, organization: str, position: str) -> dict:
        r = self._net(requests.post, f"{self.base_url}/api/me/profile", json={
            "full_name": full_name, "email": email,
            "organization": organization, "position": position},
            headers=self._headers(), timeout=10)
        d = r.json()
        if r.status_code != 200 or d.get("error"):
            raise ApiError(d.get("error") or t("Сохранение не удалось (HTTP {code})", code=r.status_code))
        return d

    def set_settings(self, advanced_user: bool, k1c_formulas=None) -> dict:
        r = self._net(requests.post, f"{self.base_url}/api/me/settings", json={
            "advanced_user": advanced_user, "k1c_formulas": k1c_formulas},
            headers=self._headers(), timeout=10)
        d = r.json()
        if r.status_code != 200 or d.get("error"):
            raise ApiError(d.get("error") or t("Сохранение не удалось (HTTP {code})", code=r.status_code))
        return d

    def set_language(self, language: str) -> dict:
        r = self._net(requests.post, f"{self.base_url}/api/me/language",
                          json={"language": language}, headers=self._headers(), timeout=10)
        d = r.json()
        if r.status_code != 200 or not d.get("ok"):
            raise ApiError(d.get("error") or t("Смена языка не удалась (HTTP {code})", code=r.status_code))
        return d

    def activate_key(self) -> dict:
        """Привязка ключа к этому устройству (первый «Применить» в настройках):
        сервер ставит device_id + fingerprint_hash и статус «активирован».
        Повторное применение с того же устройства — идемпотентно."""
        if not self._key:
            raise ApiError(t("Нет API-ключа."))
        r = self._net(requests.post, f"{self.base_url}/api/keys/activate",
                         headers=self._headers(), timeout=10)
        d = r.json()
        if r.status_code != 200 or not d.get("ok"):
            raise ApiError(d.get("error") or t("Активация не удалась (HTTP {code})", code=r.status_code))
        return d

    def register_device(self, device_name: str = "Fracture Desktop") -> dict:
        """Саморегистрация устройства при активации (cookie-сессия): сервер
        запоминает device_id + fingerprint_hash, сайт потом выдаёт ключи по
        списку устройств — без ручного ввода."""
        r = self._net(self._session.post, f"{self.base_url}/api/devices", json={
            "device_id": self.device_id, "device_name": device_name,
            "fingerprint_hash": self.fingerprint}, timeout=10)
        d = r.json()
        if r.status_code != 200 or not d.get("ok"):
            raise ApiError(d.get("error") or t("Регистрация устройства не удалась (HTTP {code})", code=r.status_code))
        return d

    def issue_key(self, device_name: str = "Fracture Desktop") -> str:
        r = self._net(self._session.post, f"{self.base_url}/api/keys", json={
            "device_id": self.device_id, "device_name": device_name,
            "fingerprint_hash": self.fingerprint}, timeout=10)
        d = r.json()
        if r.status_code != 201 or not d.get("api_key"):
            raise ApiError(d.get("error") or t("Выдача ключа не удалась (HTTP {code})", code=r.status_code))
        self._key = d["api_key"]
        return self._key

    def set_key(self, key: str) -> None:
        self._key = key

    def _headers(self) -> dict:
        if not self._key:
            raise ApiError(t("Нет API-ключа: войдите один раз на сайте и создайте ключ."))
        return {"Authorization": "Bearer " + self._key,
                "X-Device-Id": self.device_id,
                "X-Device-Fingerprint": self.fingerprint}

    # --- работа по ключу ---
    def me_limits(self) -> dict:
        r = self._net(requests.get, f"{self.base_url}/api/me/limits",
                         headers=self._headers(), timeout=10)
        if r.status_code == 401:
            raise ApiError(t("Ключ отклонён сервером (отозван или чужое устройство). "
                             "Войдите по паролю и получите новый ключ."))
        self._net(r.raise_for_status)
        return r.json()

    def list_samples(self, session_id=None, limit: int = 500) -> list:
        params = {"limit": limit}
        if session_id:
            params["session_id"] = session_id
        r = self._net(requests.get, f"{self.base_url}/api/samples",
                         params=params, headers=self._headers(), timeout=60)
        self._net(r.raise_for_status)
        return r.json()

    def list_sessions(self) -> list:
        r = self._net(requests.get, f"{self.base_url}/api/sessions", headers=self._headers(), timeout=10)
        self._net(r.raise_for_status)
        return r.json()

    def create_session(self, name: str, material: str = "", p_value=None, p_unit: str = "kgf",
                       notes: str = "") -> dict:
        r = self._net(requests.post, f"{self.base_url}/api/sessions", json={
            "name": name, "material": material, "p_value": p_value,
            "p_unit": p_unit, "notes": notes}, headers=self._headers(), timeout=10)
        d = r.json()
        if r.status_code != 200 or d.get("error"):
            raise ApiError(d.get("error") or t("Создание сессии не удалось (HTTP {code})", code=r.status_code))
        return d

    def analyze(self, paths, batch_max: int = 10, session_id=None):
        """Загрузка пачки; возвращает (results, errors). Частичный успех сервера
        сохраняется: плохие файлы — в errors, хорошие — в results."""
        results, errors = [], []
        for i in range(0, len(paths), max(1, batch_max)):
            chunk = paths[i:i + batch_max]
            with open(chunk[0], "rb") as _probe:
                pass  # быстрый фейл на отсутствии файла — до сетевого запроса
            files = [("files", (os.path.basename(p), open(p, "rb"))) for p in chunk]
            data = {"session_id": str(session_id)} if session_id else None
            try:
                r = self._net(requests.post, f"{self.base_url}/analyze/ai", files=files, data=data,
                                 headers=self._headers(), timeout=300)
                d = r.json()
                if d.get("error"):
                    raise ApiError(d["error"])
                results.extend(d.get("results", []))
                errors.extend(d.get("errors", []))
            finally:
                for _, fh in files:
                    fh[1].close()
        return results, errors

    def retouch_list(self, limit: int = 300) -> list:
        r = self._net(requests.get, f"{self.base_url}/api/retouch/list",
                         params={"limit": limit}, headers=self._headers(), timeout=60)
        self._net(r.raise_for_status)
        return r.json()

    def save_mask(self, sample_id: str, kind: str, png_bytes: bytes) -> dict:
        r = self._net(requests.post, f"{self.base_url}/api/samples/{sample_id}/mask",
                           params={"kind": kind},
                           files={"file": ("mask.png", png_bytes, "image/png")},
                           headers=self._headers(), timeout=60)
        d = r.json()
        if r.status_code != 200 or d.get("error"):
            raise ApiError(d.get("error") or t("Сохранение маски не удалось (HTTP {code})", code=r.status_code))
        return d

    def recalc(self, sample_id: str) -> dict:
        r = self._net(requests.post, f"{self.base_url}/api/samples/{sample_id}/recalc",
                          headers=self._headers(), timeout=60)
        d = r.json()
        if r.status_code != 200 or d.get("error"):
            raise ApiError(d.get("error") or t("Пересчёт не удался (HTTP {code})", code=r.status_code))
        return d

    def reanalyze(self, sample_id: str) -> dict:
        r = self._net(requests.post, f"{self.base_url}/api/samples/{sample_id}/reanalyze",
                          headers=self._headers(), timeout=300)
        d = r.json()
        if r.status_code != 200 or d.get("error"):
            raise ApiError(d.get("error") or t("Переанализ ИИ не удался (HTTP {code})", code=r.status_code))
        return d

    def set_ocr(self, sample_id: str, value: float) -> dict:
        r = self._net(requests.post, f"{self.base_url}/api/samples/{sample_id}/ocr",
                         json={"value": value}, headers=self._headers(), timeout=60)
        d = r.json()
        if r.status_code != 200 or d.get("error"):
            raise ApiError(d.get("error") or t("Сохранение числа шкалы не удалось (HTTP {code})", code=r.status_code))
        return d

    def send_help(self, text: str) -> dict:
        r = self._net(requests.post, f"{self.base_url}/api/help",
                          json={"text": text}, headers=self._headers(), timeout=10)
        d = r.json()
        if r.status_code != 200 or d.get("error"):
            raise ApiError(d.get("error") or t("Отправка не удалась (HTTP {code})", code=r.status_code))
        return d

    def sample_image(self, sample_id: str, kind: str) -> bytes:
        """Полноразмерная картинка образца: original | cracks | scale | overlay_ai
        (эндпоинт /api/samples/{sid}/image, Bearer)."""
        r = self._net(requests.get, f"{self.base_url}/api/samples/{sample_id}/image",
                         params={"type": kind}, headers=self._headers(), timeout=60)
        self._net(r.raise_for_status)
        return r.content

    def export(self, sample_ids, fmt: str = "xlsx_values", unit: str = "kgf",
               rows=None, session_id=None) -> bytes:
        """Серверный экспорт: пересчёт из БД. rows — полные словари строк
        {sample_id, filename, p, e} (P/E берутся из клиента, d/l/HV/K1c сервер
        пересчитывает из БД); без rows колонки «Файл»/P/E в файле пустые.
        session_id — для информативного имени файла ({сессия}_{дата}_{N}строк)."""
        if rows is None:
            rows = [{"sample_id": sid} for sid in sample_ids]
        payload = {"rows": rows, "format": fmt, "unit": unit}
        if session_id is not None:
            payload["session_id"] = session_id
        r = self._net(requests.post, f"{self.base_url}/api/samples/export",
                          json=payload, headers=self._headers(), timeout=120)
        try:
            d = r.json()
            if isinstance(d, dict) and d.get("error"):
                raise ApiError(d["error"])
        except ValueError:
            pass  # бинарный ответ (xlsx/csv/txt) — не JSON
        self._net(r.raise_for_status)
        return r.content
