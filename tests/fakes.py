"""Réponses simulées au format documenté de chaque plateforme (JAMAIS utilisées en production)."""
from __future__ import annotations

from monitor.net import SourceError


class FakeHttp:
    """Remplace monitor.net.Http : `routes` associe (méthode, url) -> valeur, exception ou fonction(params|body)."""

    def __init__(self, routes: dict):
        self.routes = routes
        self.calls: list[tuple] = []

    def _answer(self, method, url, payload):
        self.calls.append((method, url, payload))
        if (method, url) not in self.routes:
            raise SourceError(f"HTTP 404 (route de test absente : {method} {url})")
        v = self.routes[(method, url)]
        if isinstance(v, Exception):
            raise v
        return v(payload) if callable(v) else v

    def get_json(self, url, params=None, headers=None):
        return self._answer("GET", url, params or {})

    def get_text(self, url, params=None, headers=None):
        return self._answer("GET", url, params or {})

    def post_json(self, url, body, headers=None):
        return self._answer("POST", url, body)


class FakeMailer:
    def __init__(self, fail: bool = False):
        self.fail, self.sent, self.to = fail, [], "moi@example.org"

    def send(self, subject, text, html_body):
        if self.fail:
            raise OSError("SMTP indisponible (test)")
        self.sent.append((subject, text, html_body))


# ------------------------------------------------------------------------------------------------ Greenhouse
GREENHOUSE = {"jobs": [
    {"id": 101, "title": "Stage Firmware Engineer (H/F)", "absolute_url": "https://boards.greenhouse.io/acme/jobs/101",
     "location": {"name": "Grenoble, France"}, "updated_at": "2026-12-10T09:00:00-05:00",
     "departments": [{"name": "Embedded"}], "content": "&lt;p&gt;Stage de fin d&amp;#39;études : firmware C sur microcontr&amp;ocirc;leur STM32, FreeRTOS.&lt;/p&gt;"},
    {"id": 102, "title": "Senior Backend Engineer", "absolute_url": "https://boards.greenhouse.io/acme/jobs/102",
     "location": {"name": "Paris, France"}, "updated_at": "2026-12-01T09:00:00Z", "content": "&lt;p&gt;Python&lt;/p&gt;"},
]}

# ------------------------------------------------------------------------------------------------ Lever
LEVER = [
    {"id": "aaaa-1", "text": "Stage de fin d'études - Ingénieur BMS / électronique de puissance",
     "hostedUrl": "https://jobs.lever.co/verkor/aaaa-1", "createdAt": 1765000000000,
     "categories": {"location": "Grenoble", "commitment": "Stage", "team": "R&D"},
     "descriptionPlain": "Conception de cartes électroniques et firmware pour la gestion de batteries (BMS).", "lists": []},
    {"id": "aaaa-2", "text": "Stage Ingénieur Infrastructure & DevOps H/F", "hostedUrl": "https://jobs.lever.co/verkor/aaaa-2",
     "createdAt": 1765000000000, "categories": {"location": "Grenoble", "commitment": "Stage"},
     "descriptionPlain": "Linux, conteneurisation, observabilité.", "lists": []},
]

# ------------------------------------------------------------------------------------------------ SmartRecruiters
SR_LIST = {"offset": 0, "limit": 100, "totalFound": 3, "content": [
    {"id": "7440001", "name": "Stage PFE - Ingénieur logiciel embarqué (H/F)", "releasedDate": "2026-12-12T08:00:00.000Z",
     "location": {"city": "Toulouse", "region": "Occitanie", "country": "fr"}, "typeOfEmployment": {"label": "Intern"},
     "department": {"label": "R&D"}, "company": {"identifier": "ALTEN", "name": "ALTEN"}},
    {"id": "7440002", "name": "Stage - Embedded Software Engineer", "releasedDate": "2026-12-12T08:00:00.000Z",
     "location": {"city": "Munich", "country": "de"}, "typeOfEmployment": {"label": "Intern"}},
    {"id": "7440003", "name": "Ingénieur Systèmes Embarqués (H/F)", "releasedDate": "2026-12-01T08:00:00.000Z",
     "location": {"city": "Toulouse", "country": "fr"}, "typeOfEmployment": {"label": "Full-time"}},
]}
SR_DETAIL = {"id": "7440001", "postingUrl": "https://jobs.smartrecruiters.com/ALTEN/7440001-stage-pfe-ingenieur-logiciel-embarque-h-f-",
             "location": {"city": "Toulouse", "country": "fr"},
             "jobAd": {"sections": {"jobDescription": {"title": "Description", "text": "<p>Stage de fin d'études de 6 mois : C embarqué, RTOS, drivers sur cible Cortex-M. Début mars 2027.</p>"},
                                    "qualifications": {"title": "Profil", "text": "<ul><li>Élève ingénieur en dernière année</li></ul>"}}}}

# ------------------------------------------------------------------------------------------------ Workday
def workday_page(body):
    rows = [
        {"title": "Stage ingénieur : Firmware NFC (H/F)", "externalPath": "/job/Caen/Stage-firmware-NFC_R-1001",
         "locationsText": "Caen", "postedOn": "Posted 2 Days Ago", "bulletFields": ["R-1001"]},
        {"title": "Stage 2027 - Systèmes Embarqués - Bancs d'essais (H/F)", "externalPath": "/job/Toulouse/Stage-2027-bancs_R-1002",
         "locationsText": "2 Locations", "postedOn": "Posted Today", "bulletFields": ["R-1002"]},
        {"title": "Stage - Comptabilité fournisseurs", "externalPath": "/job/Paris/Stage-compta_R-1003",
         "locationsText": "Paris", "postedOn": "Posted Yesterday", "bulletFields": ["R-1003"]},
    ]
    return {"total": 3, "jobPostings": rows if body["offset"] == 0 else []}


WD_DETAIL = {
    "/job/Caen/Stage-firmware-NFC_R-1001": {"jobPostingInfo": {"jobDescription": "<p>Stage de 6 mois. Firmware et middleware NFC en C, tests, RTOS.</p>",
                                                               "location": "Caen", "country": {"descriptor": "France"}, "timeType": "Full time"}},
    "/job/Toulouse/Stage-2027-bancs_R-1002": {"jobPostingInfo": {"jobDescription": "<p>Stage 2027 chez Airbus Defence and Space : automatisation de bancs d'essais, systèmes embarqués.</p>",
                                                                 "location": "Toulouse", "additionalLocations": ["Blagnac"], "country": {"descriptor": "France"}}},
}

# ------------------------------------------------------------------------------------------------ Ashby
ASHBY = {"jobs": [
    {"id": "ash-1", "title": "Embedded Security Intern (Stage de fin d'études)", "location": "Paris, France", "department": "Hardware",
     "employmentType": "Intern", "publishedAt": "2026-12-09T10:00:00.000+00:00", "jobUrl": "https://jobs.ashbyhq.com/ledger/ash-1",
     "isListed": True, "descriptionPlain": "Secure element, firmware, side-channel analysis.", "address": {"postalAddress": {"addressCountry": "France"}}},
    {"id": "ash-2", "title": "Payroll Specialist", "location": "Paris, France", "employmentType": "FullTime", "isListed": True,
     "jobUrl": "https://jobs.ashbyhq.com/ledger/ash-2", "publishedAt": "2026-12-01T10:00:00Z", "descriptionPlain": "Paie."},
]}

# ------------------------------------------------------------------------------------------------ Teamtailor (RSS)
TEAMTAILOR = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:tt="https://teamtailor.com/locations"><channel><title>Rtone</title>
<item><guid>https://rtone.teamtailor.com/jobs/900-stage-firmware</guid><pubDate>Mon, 14 Dec 2026 09:00:00 +0000</pubDate>
<title>Stage de fin d'études - Firmware Zephyr / IoT</title><link>https://rtone.teamtailor.com/jobs/900-stage-firmware</link>
<description>&lt;p&gt;Stage de 6 mois : firmware embarqué en C sur ARM, Zephyr, BLE.&lt;/p&gt;</description>
<tt:department>Firmware</tt:department>
<tt:locations><tt:location><tt:name>Rtone Vaulx-en-Velin</tt:name><tt:city>Vaulx-en-Velin</tt:city><tt:country>France</tt:country></tt:location></tt:locations></item>
<item><guid>https://rtone.teamtailor.com/jobs/901-pmo</guid><pubDate>Mon, 14 Dec 2026 09:00:00 +0000</pubDate>
<title>PMO</title><link>https://rtone.teamtailor.com/jobs/901-pmo</link><description>Gestion de projet</description></item>
</channel></rss>"""

# ------------------------------------------------------------------------------------------------ Recruitee
RECRUITEE = {"offers": [
    {"id": 55, "title": "Stage - Ingénieur Systèmes Embarqués (H/F)", "careers_url": "https://apside.recruitee.com/o/stage-ingenieur-systemes-embarques-hf",
     "city": "Evry", "country_code": "FR", "created_at": "2026-12-05 10:00:00 UTC", "published_at": "2026-12-05T10:00:00.000Z",
     "description": "<p>Logiciel embarqué (C) et électronique, test de produits.</p>", "requirements": "<p>Connaissances en C</p>",
     "employment_type_code": "internship", "department": "Industrie"},
]}

# ------------------------------------------------------------------------------------------------ Workable
WORKABLE = {"name": "Exemple Robotics", "jobs": [
    {"title": "Stage PFE - Ingénieur firmware robot (H/F)", "shortcode": "AB12CD34", "employment_type": "Full-time",
     "url": "https://apply.workable.com/j/AB12CD34", "published_on": "2026-12-11", "created_at": "2026-12-11",
     "country": "France", "city": "Lille", "state": "Hauts-de-France", "department": ["R&D"],
     "description": "<p>Stage de fin d&#39;études : firmware C++ temps réel sur microcontrôleur, bus CAN.</p>",
     "locations": [{"country": "France", "countryCode": "FR", "city": "Lille", "region": "Hauts-de-France", "hidden": False}]},
    {"title": "Account Manager", "shortcode": "EF56GH78", "url": "https://apply.workable.com/j/EF56GH78",
     "published_on": "2026-12-01", "locations": [{"country": "Japan", "city": "Tokyo"}], "department": "Sales"},
]}

# ------------------------------------------------------------------------------------------------ Adzuna
ADZUNA = {"results": [
    {"id": "9001", "title": "Stage PFE Développement FPGA F/H", "redirect_url": "https://www.adzuna.fr/land/ad/9001", "created": "2026-12-14T07:00:00Z",
     "location": {"display_name": "Valence, Drôme"}, "company": {"display_name": "Safran Electronics & Defense"},
     "description": "Stage de fin d'études en conception FPGA VHDL pour systèmes de navigation..."},
    {"id": "9002", "title": "Stage PFE FPGA / SoC", "redirect_url": "https://www.adzuna.fr/land/ad/9002", "created": "2026-12-14T07:00:00Z",
     "location": {"display_name": "Grenoble, Isère"}, "company": {"display_name": "Exemple Semi"},
     "description": "Stage de fin d'études : conception numérique RTL, FPGA, VHDL."},
]}
