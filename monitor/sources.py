"""Connecteurs : un par plateforme de recrutement (ATS). Chacun lit l'API/le flux PUBLIC de la plateforme,
exactement celui qu'utilise la page carrières de l'entreprise. Aucune connexion, aucun compte.

Un connecteur `fetch_xxx(src, http, ctx)` renvoie une liste d'offres normalisées (voir make_offer).
Un connecteur `enrich_xxx(offer, src, http)` (facultatif) complète UNE offre (description, pays...) ;
il n'est appelé que pour les offres nouvelles qui ressemblent déjà à un stage.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urljoin

from .net import Http, SourceError, SourceSkipped
from .util import (from_epoch_ms, html_to_text, norm, parse_iso, relative_posted_to_date, slugify)


def make_offer(src: dict, ext_id: str, title: str, url: str, *, location: str = "", published: datetime | None = None,
               contract: str = "", description: str = "", department: str = "", country: str = "", start: str = "",
               company: str | None = None, detail: dict | None = None) -> dict:
    return {
        "id": f"{src['id']}:{ext_id}",
        "source": src["id"],
        "source_type": src["type"],
        "company": company or src.get("name") or src["id"],
        "title": re.sub(r"\s+", " ", (title or "").strip()),
        "url": url,
        "location": (location or "").strip(),
        "country": country or "",
        "published": published,
        "contract": contract or "",
        "department": department or "",
        "description": description or "",
        "start": start or "",
        "detail": detail or {},  # infos privées au connecteur pour enrich()
    }


# ----------------------------------------------------------------------------------------------- Greenhouse
def fetch_greenhouse(src, http: Http, ctx):
    host = src.get("api_host", "https://boards-api.greenhouse.io")
    data = http.get_json(f"{host}/v1/boards/{src['token']}/jobs", params={"content": "true"})
    if not isinstance(data, dict) or "jobs" not in data:
        raise SourceError("réponse Greenhouse inattendue (clé « jobs » absente)")
    out = []
    for j in data["jobs"]:
        deps = ", ".join(d.get("name", "") for d in (j.get("departments") or []) if isinstance(d, dict))
        out.append(make_offer(
            src, str(j["id"]), j.get("title", ""), j.get("absolute_url", ""),
            location=(j.get("location") or {}).get("name", ""),
            published=parse_iso(j.get("first_published") or j.get("updated_at")),
            description=html_to_text(j.get("content", "")), department=deps))
    return out


# ----------------------------------------------------------------------------------------------- Lever
def fetch_lever(src, http: Http, ctx):
    host = src.get("api_host", "https://api.lever.co")
    out, skip = [], 0
    while skip < 1000:
        data = http.get_json(f"{host}/v0/postings/{src['site']}", params={"mode": "json", "limit": 100, "skip": skip})
        if not isinstance(data, list):
            raise SourceError("réponse Lever inattendue (liste attendue)")
        for j in data:
            cat = j.get("categories") or {}
            loc = cat.get("location") or ", ".join(cat.get("allLocations") or [])
            lists = " ".join(f"{x.get('text', '')} {html_to_text(x.get('content', ''))}" for x in (j.get("lists") or []))
            desc = f"{j.get('descriptionPlain') or html_to_text(j.get('description', ''))} {lists}".strip()
            out.append(make_offer(
                src, str(j["id"]), j.get("text", ""), j.get("hostedUrl", ""), location=loc,
                published=from_epoch_ms(j.get("createdAt")), contract=cat.get("commitment", ""),
                description=desc, department=cat.get("team") or cat.get("department") or "",
                country=j.get("country") or ""))
        if len(data) < 100:
            break
        skip += 100
    return out


# ----------------------------------------------------------------------------------------------- SmartRecruiters
def fetch_smartrecruiters(src, http: Http, ctx):
    ident = src["company"]
    seen, out = set(), []
    for q in src.get("queries", ["stage", "intern"]):
        offset = 0
        while offset < 500:
            params = {"q": q, "limit": 100, "offset": offset}
            if src.get("country", "fr"):
                params["country"] = src.get("country", "fr")
            data = http.get_json(f"https://api.smartrecruiters.com/v1/companies/{ident}/postings", params=params)
            if not isinstance(data, dict) or "content" not in data:
                raise SourceError("réponse SmartRecruiters inattendue (clé « content » absente)")
            for j in data["content"]:
                pid = str(j["id"])
                if pid in seen:
                    continue
                seen.add(pid)
                loc = j.get("location") or {}
                place = ", ".join(x for x in (loc.get("city"), loc.get("region")) if x)
                out.append(make_offer(
                    src, pid, j.get("name", ""), f"https://jobs.smartrecruiters.com/{ident}/{pid}-{slugify(j.get('name', ''))}",
                    location=place, country=loc.get("country", ""), published=parse_iso(j.get("releasedDate")),
                    contract=(j.get("typeOfEmployment") or {}).get("label", ""),
                    department=(j.get("department") or {}).get("label", "") or (j.get("function") or {}).get("label", ""),
                    detail={"id": pid}))
            offset += 100
            if offset >= int(data.get("totalFound", 0) or 0):
                break
    return out


def enrich_smartrecruiters(offer, src, http: Http):
    pid = offer["detail"]["id"]
    d = http.get_json(f"https://api.smartrecruiters.com/v1/companies/{src['company']}/postings/{pid}")
    sections = ((d.get("jobAd") or {}).get("sections") or {})
    parts = [html_to_text((sections.get(k) or {}).get("text", "")) for k in
             ("companyDescription", "jobDescription", "qualifications", "additionalInformation")]
    offer["description"] = "\n".join(p for p in parts if p)
    if d.get("postingUrl"):
        offer["url"] = d["postingUrl"]
    loc = d.get("location") or {}
    if loc.get("country"):
        offer["country"] = loc["country"]
    if not offer["contract"]:
        offer["contract"] = (d.get("typeOfEmployment") or {}).get("label", "")


# ----------------------------------------------------------------------------------------------- Workday
def _wd_base(src):
    return f"https://{src['tenant']}.{src['wd']}.myworkdayjobs.com"


def fetch_workday(src, http: Http, ctx):
    base = _wd_base(src)
    api = f"{base}/wday/cxs/{src['tenant']}/{src['site']}/jobs"
    seen, out = set(), []
    now = ctx["now"]
    for q in src.get("queries", ["stage"]):
        for page in range(int(src.get("max_pages", 10))):
            data = http.post_json(api, {"appliedFacets": {}, "limit": 20, "offset": page * 20, "searchText": q})
            if not isinstance(data, dict) or "jobPostings" not in data:
                raise SourceError("réponse Workday inattendue (clé « jobPostings » absente)")
            rows = data["jobPostings"] or []
            for j in rows:
                path = j.get("externalPath") or ""
                if not path or path in seen:
                    continue
                seen.add(path)
                bullets = j.get("bulletFields") or []
                req = bullets[0] if bullets else path.rsplit("_", 1)[-1]
                out.append(make_offer(
                    src, path.rsplit("/", 1)[-1] or req, j.get("title", ""), f"{base}/fr-FR/{src['site']}{path}",
                    location=j.get("locationsText", ""), published=relative_posted_to_date(j.get("postedOn"), now),
                    detail={"path": path, "req": req}))
            if len(rows) < 20:
                break
    return out


def enrich_workday(offer, src, http: Http):
    path = offer["detail"]["path"]
    d = http.get_json(f"{_wd_base(src)}/wday/cxs/{src['tenant']}/{src['site']}{path}")
    info = d.get("jobPostingInfo") or {}
    offer["description"] = html_to_text(info.get("jobDescription", ""))
    if info.get("location"):
        extra = ", ".join(info.get("additionalLocations") or [])
        offer["location"] = ", ".join(x for x in (info["location"], extra) if x)
    country = (info.get("country") or {}).get("descriptor", "")
    if country:
        offer["country"] = country
    offer["contract"] = info.get("timeType", "") or offer["contract"]
    offer["start"] = info.get("startDate", "") or ""


# ----------------------------------------------------------------------------------------------- Ashby
def fetch_ashby(src, http: Http, ctx):
    data = http.get_json(f"https://api.ashbyhq.com/posting-api/job-board/{src['board']}",
                         params={"includeCompensation": "false"})
    if not isinstance(data, dict) or "jobs" not in data:
        raise SourceError("réponse Ashby inattendue (clé « jobs » absente)")
    out = []
    for j in data["jobs"]:
        if j.get("isListed") is False:
            continue
        addr = ((j.get("address") or {}).get("postalAddress") or {})
        out.append(make_offer(
            src, str(j["id"]), j.get("title", ""), j.get("jobUrl", ""),
            location=j.get("location", ""), country=addr.get("addressCountry", "") or "",
            published=parse_iso(j.get("publishedAt")), contract=j.get("employmentType", "") or "",
            description=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml", "")),
            department=j.get("department") or j.get("team") or ""))
    return out


# ----------------------------------------------------------------------------------------------- Teamtailor (RSS)
def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def fetch_teamtailor(src, http: Http, ctx):
    url = src.get("feed_url") or f"https://{src['sub']}.teamtailor.com/jobs.rss"
    text = http.get_text(url)
    try:
        root = ET.fromstring(text.encode("utf-8"))
    except ET.ParseError as e:
        raise SourceError(f"flux RSS illisible ({str(e)[:80]})") from e
    out = []
    for item in root.iter("item"):
        f = {}
        places: list[str] = []
        dept = ""
        for ch in item:
            name = _local(ch.tag)
            if name == "locations":
                for el in ch.iter():
                    if _local(el.tag) in {"city", "country", "name"} and (el.text or "").strip():
                        places.append(el.text.strip())
            elif name == "department":
                dept = "".join(ch.itertext()).strip()
            else:
                f.setdefault(name, "".join(ch.itertext()).strip())
        link = f.get("link", "")
        ext = f.get("guid") or link
        if not ext:
            continue
        out.append(make_offer(
            src, re.sub(r"\W+", "_", ext)[-60:], f.get("title", ""), link,
            location=", ".join(dict.fromkeys(places)), published=parse_iso(f.get("pubDate")),
            description=html_to_text(f.get("description", "")), department=dept))
    return out


# ----------------------------------------------------------------------------------------------- Recruitee
def fetch_recruitee(src, http: Http, ctx):
    data = http.get_json(f"https://{src['sub']}.recruitee.com/api/offers/")
    if not isinstance(data, dict) or "offers" not in data:
        raise SourceError("réponse Recruitee inattendue (clé « offers » absente)")
    out = []
    for j in data["offers"]:
        city = j.get("city") or ""
        loc = j.get("location") or ", ".join(x for x in (city, j.get("country") or "") if x)
        desc = f"{html_to_text(j.get('description', ''))}\n{html_to_text(j.get('requirements', ''))}".strip()
        tags = " ".join(j.get("tags") or []) if isinstance(j.get("tags"), list) else ""
        out.append(make_offer(
            src, str(j["id"]), j.get("title", ""), j.get("careers_url") or j.get("url", ""),
            location=loc, country=j.get("country_code") or j.get("country") or "",
            published=parse_iso(j.get("published_at") or j.get("created_at")),
            contract=f"{j.get('employment_type_code') or ''} {tags}".strip(),
            description=desc, department=j.get("department") or ""))
    return out


# ----------------------------------------------------------------------------------------------- Workable (widget public)
def fetch_workable(src, http: Http, ctx):
    """API « widget » publique de Workable : celle qu'utilise la page apply.workable.com/<compte> de l'entreprise."""
    data = http.get_json(f"https://apply.workable.com/api/v1/widget/accounts/{src['account']}", params={"details": "true"})
    if not isinstance(data, dict) or "jobs" not in data:
        raise SourceError("réponse Workable inattendue (clé « jobs » absente)")
    out = []
    for j in data["jobs"] or []:
        code = str(j.get("shortcode") or j.get("code") or "")
        url = j.get("url") or j.get("shortlink") or j.get("application_url") or \
            (f"https://apply.workable.com/{src['account']}/j/{code}/" if code else "")
        ext = code or re.sub(r"\W+", "_", url)[-60:]
        if not ext or not url:
            continue
        locs = [x for x in (j.get("locations") or []) if isinstance(x, dict)]
        place = ", ".join(dict.fromkeys(x for x in (j.get("city"), j.get("state") or j.get("region")) if x))
        if not place and locs:
            place = ", ".join(dict.fromkeys(x.get("city") or "" for x in locs if x.get("city")))
        dept = j.get("department")
        dept = ", ".join(dept) if isinstance(dept, list) else (dept or "")
        out.append(make_offer(
            src, ext, j.get("title", ""), url, location=place,
            country=j.get("country") or (locs[0].get("country") if locs else "") or "",
            published=parse_iso(j.get("published_on") or j.get("created_at")),
            contract=j.get("employment_type") or "", description=html_to_text(j.get("description", "")),
            department=dept))
    return out


# ----------------------------------------------------------------------------------------------- Adzuna (agrégateur, clé gratuite)
def fetch_adzuna(src, http: Http, ctx):
    env = ctx.get("env", {})
    app_id, app_key = env.get("ADZUNA_APP_ID"), env.get("ADZUNA_APP_KEY")
    if not app_id or not app_key:
        raise SourceSkipped("clés ADZUNA_APP_ID / ADZUNA_APP_KEY absentes (source facultative)")
    out, seen = [], set()
    for q in src.get("queries", ["stage pfe embarqué"]):
        data = http.get_json("https://api.adzuna.com/v1/api/jobs/fr/search/1", params={
            "app_id": app_id, "app_key": app_key, "what": q, "results_per_page": 50, "sort_by": "date",
            "max_days_old": int(src.get("max_days_old", 30)), "content-type": "application/json"})
        if not isinstance(data, dict) or "results" not in data:
            raise SourceError("réponse Adzuna inattendue (clé « results » absente)")
        for j in data["results"]:
            jid = str(j.get("id"))
            if jid in seen:
                continue
            seen.add(jid)
            out.append(make_offer(
                src, jid, j.get("title", ""), j.get("redirect_url", ""),
                location=(j.get("location") or {}).get("display_name", ""), published=parse_iso(j.get("created")),
                description=html_to_text(j.get("description", "")), country="France",
                company=(j.get("company") or {}).get("display_name") or "(employeur non indiqué)"))
    return out


# ----------------------------------------------------------------------------------------------- Page HTML simple (au mieux)
class _Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href = None
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append((self._href, re.sub(r"\s+", " ", "".join(self._text)).strip()))
            self._href = None


def fetch_html(src, http: Http, ctx):
    """Page carrières « classique » (HTML rendu côté serveur). Retient les liens dont le texte ou l'URL
    correspond à `link_regex`. Si la page est construite en JavaScript, 0 résultat : voir la santé de la source."""
    page = http.get_text(src["url"])
    parser = _Anchors()
    parser.feed(page)
    rx = re.compile(src.get("link_regex", r"stage|intern|pfe"), re.I)
    out, seen = [], set()
    for href, text in parser.links:
        if not href or not text or len(text) < 6:
            continue
        absolute = urljoin(src["url"], href)
        if absolute in seen or not (rx.search(text) or rx.search(href)):
            continue
        seen.add(absolute)
        out.append(make_offer(src, re.sub(r"\W+", "_", absolute)[-80:], text, absolute, location=src.get("location", "")))
    return out


CONNECTORS = {
    "greenhouse": (fetch_greenhouse, None),
    "lever": (fetch_lever, None),
    "smartrecruiters": (fetch_smartrecruiters, enrich_smartrecruiters),
    "workday": (fetch_workday, enrich_workday),
    "ashby": (fetch_ashby, None),
    "teamtailor": (fetch_teamtailor, None),
    "recruitee": (fetch_recruitee, None),
    "workable": (fetch_workable, None),
    "adzuna": (fetch_adzuna, None),
    "html": (fetch_html, None),
}
