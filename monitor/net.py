"""Client HTTP poli : User-Agent explicite, délais entre requêtes, réessais, erreurs lisibles."""
from __future__ import annotations

import time
from urllib.parse import urlparse

import requests


class SourceError(Exception):
    """La source est injoignable ou a répondu autre chose que prévu (sera affichée dans le dashboard)."""


class SourceSkipped(Exception):
    """La source est désactivée volontairement (ex. clé API absente)."""


class Http:
    def __init__(self, user_agent: str = "pfe-radar/1.0 (alerte personnelle de stage)", timeout: float = 25,
                 retries: int = 2, delay: float = 0.4, session: requests.Session | None = None):
        self.s = session or requests.Session()
        self.s.headers.update({"User-Agent": user_agent, "Accept": "application/json, text/xml;q=0.9, */*;q=0.5"})
        self.timeout = timeout
        self.retries = retries
        self.delay = delay
        self._last: dict[str, float] = {}
        self.calls = 0

    def _wait(self, url: str) -> None:
        host = urlparse(url).netloc
        gap = time.monotonic() - self._last.get(host, 0)
        if gap < self.delay:
            time.sleep(self.delay - gap)
        self._last[host] = time.monotonic()

    def request(self, method: str, url: str, **kw) -> requests.Response:
        last_err = ""
        for attempt in range(self.retries + 1):
            self._wait(url)
            self.calls += 1
            try:
                r = self.s.request(method, url, timeout=self.timeout, **kw)
            except requests.RequestException as e:  # réseau, TLS, timeout
                last_err = f"{type(e).__name__}: {str(e)[:160]}"
            else:
                if r.status_code in (429, 500, 502, 503, 504) and attempt < self.retries:
                    wait = min(float(r.headers.get("Retry-After", 2) or 2), 20)
                    time.sleep(wait)
                    last_err = f"HTTP {r.status_code}"
                    continue
                if r.status_code == 404:
                    raise SourceError("HTTP 404 : identifiant de société introuvable ou page déplacée")
                if r.status_code in (401, 403):
                    raise SourceError(f"HTTP {r.status_code} : accès refusé")
                if r.status_code >= 400:
                    raise SourceError(f"HTTP {r.status_code}")
                return r
            time.sleep(1.5 * (attempt + 1))
        raise SourceError(last_err or "échec réseau")

    def get_json(self, url: str, params: dict | None = None, headers: dict | None = None):
        r = self.request("GET", url, params=params, headers=headers)
        try:
            return r.json()
        except ValueError as e:
            raise SourceError(f"réponse non JSON ({str(e)[:80]})") from e

    def post_json(self, url: str, body: dict, headers: dict | None = None):
        r = self.request("POST", url, json=body, headers={"Content-Type": "application/json", **(headers or {})})
        try:
            return r.json()
        except ValueError as e:
            raise SourceError(f"réponse non JSON ({str(e)[:80]})") from e

    def get_text(self, url: str, params: dict | None = None, headers: dict | None = None) -> str:
        return self.request("GET", url, params=params, headers=headers).text
