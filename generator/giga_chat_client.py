#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Клиент GigaChat API (Sber) для генерации текстов (названия, описания).
Ключ авторизации берётся только из GIGACHAT_AUTH_KEY (или GIGACHAT_API_KEY)
в окружении либо в .env в корне проекта; в код и README ключ не записывается.

Используется в generator/generate_gigachat.py: тексты новых записей идут
через API батчами; ответы кэшируются в data/gigachat_cache.json, поэтому
повторный запуск с тем же seed запросы не тратит. Без GigaChat генерация
не выполняется.
"""
import os
import pathlib

try:
    import requests
except ImportError:
    requests = None


def _load_dotenv():
    p = pathlib.Path(__file__).resolve().parents[1] / ".env"
    out = {}
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
# С ноября 2026 целевой адрес — api.giga.chat; старый работает до 24.12.2026.
CHAT_URLS = ["https://api.giga.chat/v1/chat/completions",
             "https://gigachat.devices.sberbank.ru/api/v1/chat/completions"]


class GigaChatError(RuntimeError):
    pass


class GigaChatClient:
    def __init__(self, auth_key=None, scope="GIGACHAT_API_PERS", verify=False):
        env = _load_dotenv()
        self.auth_key = (auth_key or os.environ.get("GIGACHAT_AUTH_KEY")
                         or os.environ.get("GIGACHAT_API_KEY")
                         or env.get("GIGACHAT_AUTH_KEY") or env.get("GIGACHAT_API_KEY"))
        if not self.auth_key:
            raise GigaChatError("Не задан GIGACHAT_AUTH_KEY / GIGACHAT_API_KEY")
        if requests is None:
            raise GigaChatError("Нужен пакет requests: pip install requests")
        self.scope = scope
        self.verify = verify
        self._token = None
        self._chat_url = None

    def _get_token(self):
        import uuid
        headers = {
            "Authorization": f"Basic {self.auth_key}",
            "RqUID": str(uuid.uuid4()),
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        }
        r = requests.post(OAUTH_URL, headers=headers,
                          data={"scope": self.scope}, verify=self.verify, timeout=30)
        if r.status_code != 200:
            raise GigaChatError(f"OAuth {r.status_code}: {r.text[:300]}")
        self._token = r.json()["access_token"]
        return self._token

    def complete(self, prompt, max_tokens=200, temperature=0.7):
        if not self._token:
            self._get_token()
        urls = [self._chat_url] if self._chat_url else CHAT_URLS
        last = None
        for url in urls:
            r = requests.post(
                url,
                headers={"Authorization": f"Bearer {self._token}",
                         "Content-Type": "application/json"},
                json={"model": "GigaChat", "messages": [{"role": "user", "content": prompt}],
                      "max_tokens": max_tokens, "temperature": temperature},
                verify=self.verify, timeout=60)
            if r.status_code == 401:
                self._token = None
                return self.complete(prompt, max_tokens, temperature)
            if r.status_code == 200:
                self._chat_url = url
                return r.json()["choices"][0]["message"]["content"].strip()
            last = r
        raise GigaChatError(f"Chat {last.status_code}: {last.text[:300]}")

    def describe(self, record_type, category, place):
        prompt = (f"Придумай одно короткое описание (до 20 слов) для записи фэнтези-каталога: "
                  f"тип «{record_type}», категория «{category}», локация «{place}». "
                  f"Только текст описания, без кавычек.")
        return self.complete(prompt)

    def name(self, record_type):
        prompt = (f"Придумай одно короткое фэнтезийное название (2–3 слова) для записи типа "
                  f"«{record_type}» из вселенной «Ведьмак». Только название, без пояснений.")
        return self.complete(prompt)
