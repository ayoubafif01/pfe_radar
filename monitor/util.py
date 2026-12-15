"""Petits utilitaires partagés (texte, dates, hachage)."""
from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from datetime import datetime, timedelta, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt: datetime | None) -> str | None:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


def parse_iso(value: str | None) -> datetime | None:
    """Lit une date ISO 8601 (avec Z ou décalage) ; renvoie None si illisible."""
    if not value:
        return None
    v = str(value).strip()
    try:
        if v.endswith("Z"):
            v = v[:-1] + "+00:00"
        dt = datetime.fromisoformat(v)
    except ValueError:
        # formats RSS (RFC 822) : "Mon, 14 Dec 2026 10:00:00 +0000"
        try:
            from email.utils import parsedate_to_datetime

            dt = parsedate_to_datetime(v)
        except (TypeError, ValueError):
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def from_epoch_ms(ms) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc)
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def norm(text: str | None) -> str:
    """Minuscules, sans accents, apostrophes droites, espaces compactés."""
    s = unicodedata.normalize("NFKD", text or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = s.replace("’", "'").replace("‘", "'").replace(" ", " ")
    return re.sub(r"\s+", " ", s).strip()


_TAG_RE = re.compile(r"<[^>]+>")
_BR_RE = re.compile(r"<\s*(?:br|/p|/li|/div|/h\d)\s*/?>", re.I)


def html_to_text(raw: str | None) -> str:
    """HTML (éventuellement échappé deux fois, comme chez Greenhouse) -> texte brut."""
    if not raw:
        return ""
    s = raw
    if "&lt;" in s and "<" not in s:
        s = html.unescape(s)
    s = _BR_RE.sub("\n", s)
    s = _TAG_RE.sub(" ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()


def slugify(text: str) -> str:
    s = norm(text)
    s = re.sub(r"[^a-z0-9]+", "-", s)
    # SmartRecruiters garde le tiret final dans ses URLs (« ...-h-f- »), on ne le retire donc pas.
    return s.lstrip("-")


def fingerprint(company: str, title: str, location: str) -> str:
    """Empreinte pour repérer la même offre publiée sur deux plateformes."""
    key = "|".join([norm(company), re.sub(r"[^a-z0-9]+", " ", norm(title)).strip(), norm(location).split(",")[0].strip()])
    return hashlib.sha1(key.encode()).hexdigest()[:16]


def relative_posted_to_date(text: str | None, now: datetime | None = None) -> datetime | None:
    """Convertit « Posted 3 Days Ago » / « Posted Today » (Workday) en date approximative."""
    if not text:
        return None
    now = now or utcnow()
    t = norm(text)
    if "today" in t or "aujourd" in t:
        return now
    if "yesterday" in t or "hier" in t:
        return now - timedelta(days=1)
    m = re.search(r"(\d+)\+?\s*(?:days?|jours?)", t)
    if m:
        return now - timedelta(days=int(m.group(1)))
    return None
