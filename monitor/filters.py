"""Classification d'une offre : stage ? en France ? embarqué/firmware/hardware ? défense ?

Tout est déterministe (mots-clés + score) : pas d'IA, donc résultat reproductible et explicable.
Chaque offre garde ses `tags` et son `score` pour que tu voies POURQUOI elle a été retenue.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import keywords as K
from .util import norm

_NEG = [re.compile(p) for p in K.NEGATIVE]
_STRONG = [re.compile(p) for p in K.INTERN_STRONG]
_WEAK = [re.compile(p) for p in K.INTERN_WEAK]
_ALT = [re.compile(p) for p in K.ALTERNANCE]
_DOMAINS = {tag: [re.compile(p) for p in pats] for tag, pats in K.DOMAINS.items()}
_DEF = [re.compile(p) for p in K.DEFENSE]
_CITY_RE = re.compile(r"(?<![a-z])(?:" + "|".join(re.escape(c) for c in sorted(set(K.FR_CITIES), key=len, reverse=True)) + r")(?![a-z])")
_NOTFR_RE = re.compile(r"(?<![a-z])(?:" + "|".join(re.escape(c) for c in K.NOT_FRANCE_HINTS) + r")(?![a-z])")
_DEPT_RE = re.compile(r"\((?:0[1-9]|[1-8]\d|9[0-5]|2[ab]|97\d)\)")
_ZIP_RE = re.compile(r"\b(?:0[1-9]|[1-8]\d|9[0-5])\d{3}\b")
_HF_RE = re.compile(r"\((?:h/f|f/h|h/f/x|f/h/x)\)|\b(?:h/f|f/h)\b")


def _any(patterns, text: str) -> list[str]:
    return [p.pattern for p in patterns if p.search(text)]


def strip_negatives(text: str) -> str:
    for p in _NEG:
        text = p.sub(" ", text)
    return text


# ----------------------------------------------------------------------------------------------
def is_internship(title: str, contract: str = "", description: str = "") -> bool:
    """Stage de fin d'études ? Le mot faible « stage » ne compte que dans le titre ou le type de contrat."""
    t, c, d = norm(title), norm(contract), norm(description)
    head = f"{t} | {c}"
    weak = bool(_any(_WEAK, head))
    strong = bool(_any(_STRONG, head)) or bool(_any(_STRONG, d))
    if not (weak or strong):
        return False
    # alternance seule (sans mot stage/PFE dans le titre ni le contrat) -> on écarte
    if _any(_ALT, head) and not (weak or _any(_STRONG, head)):
        return False
    if _any(_ALT, t) and not (weak or _any(_STRONG, t)):
        return False
    return True


def is_france(location: str = "", title: str = "", default_france: bool = False, country_hint: str = "") -> bool:
    """True si l'offre est (probablement) en France.

    - `country_hint` (ex. « France », « FR », « fr ») : pays donné par la source, prioritaire.
    - sinon, le lieu est cherché dans une liste de villes/régions françaises, un code postal ou « (75) ».
    - lieu vide : on se fie à `default_france` (entreprise 100 % française) ou au « (H/F) » du titre.
    """
    ch = norm(country_hint)
    if ch:
        if ch in {"fr", "fra", "france", "france, metropolitan", "france metropolitaine"} or "france" in ch:
            return True
        return False
    loc = norm(location)
    ttl = norm(title)
    if "france" in loc:
        return True
    if loc:
        if _CITY_RE.search(loc) or _DEPT_RE.search(loc) or _ZIP_RE.search(loc):
            return True
        if _NOTFR_RE.search(loc):
            return False
        # lieu inconnu de nos listes : un « (H/F) » dans le titre ou une société 100 % française suffit
        if _NOTFR_RE.search(ttl):
            return False
        return default_france or bool(_HF_RE.search(ttl))
    if _HF_RE.search(ttl):
        return True
    return default_france


def classify_domain(title: str, description: str = "", extra: str = "") -> tuple[list[str], int]:
    """Renvoie (tags, score). Titre : +3 par tag ; description/département : +1 par tag."""
    t = strip_negatives(norm(title))
    d = strip_negatives(norm(f"{description} {extra}"))
    tags: list[str] = []
    score = 0
    for tag, pats in _DOMAINS.items():
        in_title = bool(_any(pats, t))
        in_desc = bool(_any(pats, d))
        if in_title:
            score += 3
            tags.append(tag)
        elif in_desc:
            score += 1
            tags.append(tag)
    return tags, score


def defense_hits(*texts: str) -> list[str]:
    joined = norm(" ".join(t for t in texts if t))
    return _any(_DEF, joined)


def mentions_2027(*texts: str) -> bool:
    return "2027" in " ".join(t for t in texts if t)


@dataclass
class Verdict:
    keep: bool
    reason: str = ""
    tags: list[str] = field(default_factory=list)
    score: int = 0
    defense: str = "no"  # "no" | "yes" | "unknown"
    france: bool = True
    intern: bool = True
    y2027: bool = False


def evaluate(offer: dict, *, company_defense: str = "no", default_france: bool = False,
             min_score: int = 2, require_france: bool = True, require_intern: bool = True,
             detailed: bool = True) -> Verdict:
    """Applique tous les filtres à une offre normalisée (voir sources.make_offer)."""
    title = offer.get("title", "")
    desc = offer.get("description", "")
    contract = offer.get("contract", "")
    loc = offer.get("location", "")

    intern = is_internship(title, contract, desc)
    if require_intern and not intern:
        return Verdict(False, "pas un stage", intern=False)

    france = is_france(loc, title, default_france, offer.get("country", ""))
    if require_france and not france:
        return Verdict(False, "hors France", france=False, intern=intern)

    tags, score = classify_domain(title, desc, offer.get("department", ""))
    if score < min_score:
        return Verdict(False, f"domaine non pertinent (score {score})", tags, score, intern=intern, france=france)

    # défense : drapeau société + mots-clés dans le texte
    hits = defense_hits(title, desc, offer.get("department", ""), offer.get("company", ""))
    if company_defense == "yes" or hits:
        defense = "yes"
    elif company_defense == "mixed":
        defense = "unknown" if not detailed else "no"
    else:
        defense = "no"

    return Verdict(True, "ok", tags, score, defense, france, intern, mentions_2027(title, desc, offer.get("start", "")))
