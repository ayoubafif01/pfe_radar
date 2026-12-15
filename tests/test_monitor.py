from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest

from monitor import discover, filters, sources
from monitor.main import run
from monitor.net import SourceError
from monitor.notify import build_mail
from monitor.util import html_to_text, parse_iso, relative_posted_to_date, utcnow

from . import fakes
from .fakes import FakeHttp, FakeMailer

NOW = parse_iso("2026-12-15T10:00:00Z")


# ============================================================================== filtres
@pytest.mark.parametrize("title,contract,expected", [
    ("Stage de fin d'études - Firmware", "", True),
    ("Stage PFE 2027 - Systèmes embarqués (H/F)", "", True),
    ("Embedded Software Engineer Intern", "", True),
    ("Firmware Engineer", "Internship", True),
    ("Ingénieur firmware (CDI)", "Full time", False),
    ("Alternance - Ingénieur systèmes embarqués", "", False),
    ("Apprenti ingénieur électronique", "Apprentissage", False),
    ("Stage ou alternance - Électronique", "", True),
    ("Internal tools engineer", "", False),  # « internal » ne doit pas matcher « intern »
    ("Multi-stage pipeline engineer", "", True),  # \bstage\b matche : accepté, filtré ensuite par le domaine/contrat
])
def test_is_internship(title, contract, expected):
    assert filters.is_internship(title, contract) is expected


def test_weak_word_in_description_alone_is_not_enough():
    assert not filters.is_internship("Ingénieur firmware", "", "pipeline multi-stage et stage de calibration")
    assert filters.is_internship("Ingénieur firmware", "", "Il s'agit d'un stage de fin d'études de 6 mois")


def test_alternance_with_pfe_only_in_description_is_rejected():
    assert not filters.is_internship("Alternance ingénieur embarqué", "", "après un PFE chez nous")


@pytest.mark.parametrize("loc,title,default,hint,expected", [
    ("Grenoble, France", "", False, "", True),
    ("Vaulx-en-Velin", "", False, "", True),
    ("Toulouse (31)", "", False, "", True),
    ("Eindhoven, Netherlands", "", True, "", False),
    ("Rabat, Maroc", "Stage PFE (H/F)", True, "", False),
    ("", "Stage ingénieur (H/F)", False, "", True),
    ("", "Stage engineer", False, "", False),
    ("", "Stage engineer", True, "", True),
    ("Munich", "", False, "de", False),
    ("Quelquepart", "", False, "fr", True),
    ("Petite-ville-inconnue", "Stage (F/H)", False, "", True),
])
def test_is_france(loc, title, default, hint, expected):
    assert filters.is_france(loc, title, default, hint) is expected


def test_domain_scoring_and_false_friends():
    tags, score = filters.classify_domain("Stage Firmware Zephyr", "C sur Cortex-M")
    assert "firmware" in tags and score >= 3
    # « finance embarquée » ne doit pas compter comme de l'embarqué
    tags, score = filters.classify_domain("Software Engineer Fullstack - Stage", "solutions de finance embarquée en TypeScript")
    assert score == 0
    # une seule mention faible en description reste sous le seuil par défaut (2)
    assert filters.classify_domain("Stage développeur web", "nous utilisons parfois des capteurs")[1] == 1


def test_defense_detection():
    assert filters.defense_hits("Stage sonar - Naval Group")
    assert filters.defense_hits("Airbus Defence and Space PSS")
    assert filters.defense_hits("Safran Electronics & Defense")
    assert not filters.defense_hits("Stage firmware pour thermostats connectés")


def test_evaluate_keeps_good_and_explains_rejects():
    good = {"title": "Stage firmware STM32", "description": "stage de fin d'études", "contract": "", "location": "Lyon", "company": "X"}
    assert filters.evaluate(good).keep
    off_topic = {**good, "title": "Stage comptabilité", "description": "stage de fin d'études en finance"}
    assert filters.evaluate(off_topic).reason.startswith("domaine")
    abroad = {**good, "location": "Munich, Germany"}
    assert filters.evaluate(abroad).reason == "hors France"
    mixed_unknown = filters.evaluate(good, company_defense="mixed", detailed=False)
    assert mixed_unknown.defense == "unknown"
    assert filters.evaluate(good, company_defense="mixed", detailed=True).defense == "no"
    assert filters.evaluate(good, company_defense="yes").defense == "yes"
    assert filters.evaluate({**good, "description": "stage de fin d'études sur missiles"}).defense == "yes"


# ============================================================================== utilitaires
def test_html_and_dates():
    assert html_to_text("&lt;p&gt;Stage d&amp;#39;été&lt;/p&gt;") == "Stage d'été"
    assert relative_posted_to_date("Posted 3 Days Ago", NOW) == NOW - timedelta(days=3)
    assert relative_posted_to_date("Posted Today", NOW) == NOW
    assert relative_posted_to_date("Posted 30+ Days Ago", NOW) == NOW - timedelta(days=30)
    assert parse_iso("Mon, 14 Dec 2026 09:00:00 +0000").day == 14


# ============================================================================== connecteurs
def test_greenhouse():
    http = FakeHttp({("GET", "https://boards-api.greenhouse.io/v1/boards/acme/jobs"): fakes.GREENHOUSE})
    out = sources.fetch_greenhouse({"id": "acme", "type": "greenhouse", "token": "acme", "name": "Acme"}, http, {})
    assert [o["id"] for o in out] == ["acme:101", "acme:102"]
    assert "STM32" in out[0]["description"] and "d'études" in out[0]["description"]
    assert out[0]["location"] == "Grenoble, France" and out[0]["department"] == "Embedded"


def test_lever():
    http = FakeHttp({("GET", "https://api.lever.co/v0/postings/verkor"): fakes.LEVER})
    out = sources.fetch_lever({"id": "verkor", "type": "lever", "site": "verkor", "name": "Verkor"}, http, {})
    assert len(out) == 2 and out[0]["contract"] == "Stage" and out[0]["published"].year == 2025


def test_smartrecruiters_list_and_enrich():
    src = {"id": "alten", "type": "smartrecruiters", "company": "ALTEN", "name": "ALTEN", "queries": ["stage"]}
    http = FakeHttp({
        ("GET", "https://api.smartrecruiters.com/v1/companies/ALTEN/postings"): fakes.SR_LIST,
        ("GET", "https://api.smartrecruiters.com/v1/companies/ALTEN/postings/7440001"): fakes.SR_DETAIL,
    })
    out = sources.fetch_smartrecruiters(src, http, {})
    assert len(out) == 3 and out[0]["country"] == "fr"
    assert http.calls[0][2]["country"] == "fr" and http.calls[0][2]["q"] == "stage"
    sources.enrich_smartrecruiters(out[0], src, http)
    assert "Cortex-M" in out[0]["description"] and out[0]["url"].endswith("h-f-")


def test_workday_pagination_and_enrich():
    src = {"id": "airbus", "type": "workday", "tenant": "ag", "wd": "wd3", "site": "Airbus", "name": "Airbus", "queries": ["stage"]}
    base = "https://ag.wd3.myworkdayjobs.com/wday/cxs/ag/Airbus"
    http = FakeHttp({("POST", f"{base}/jobs"): fakes.workday_page,
                     **{("GET", base + p): d for p, d in fakes.WD_DETAIL.items()}})
    out = sources.fetch_workday(src, http, {"now": NOW})
    assert len(out) == 3 and out[1]["location"] == "2 Locations"
    assert out[0]["url"] == "https://ag.wd3.myworkdayjobs.com/fr-FR/Airbus/job/Caen/Stage-firmware-NFC_R-1001"
    assert out[0]["published"] == NOW - timedelta(days=2)
    sources.enrich_workday(out[1], src, http)
    assert out[1]["country"] == "France" and "Blagnac" in out[1]["location"] and "Defence" in out[1]["description"]


def test_ashby_teamtailor_recruitee_adzuna():
    a = sources.fetch_ashby({"id": "ledger", "type": "ashby", "board": "ledger", "name": "Ledger"},
                            FakeHttp({("GET", "https://api.ashbyhq.com/posting-api/job-board/ledger"): fakes.ASHBY}), {})
    assert a[0]["contract"] == "Intern" and a[0]["country"] == "France"

    t = sources.fetch_teamtailor({"id": "rtone", "type": "teamtailor", "sub": "rtone", "name": "Rtone"},
                                 FakeHttp({("GET", "https://rtone.teamtailor.com/jobs.rss"): fakes.TEAMTAILOR}), {})
    assert len(t) == 2 and t[0]["department"] == "Firmware" and "Vaulx-en-Velin" in t[0]["location"]
    assert t[0]["published"].day == 14

    r = sources.fetch_recruitee({"id": "apside", "type": "recruitee", "sub": "apside", "name": "Apside"},
                                FakeHttp({("GET", "https://apside.recruitee.com/api/offers/"): fakes.RECRUITEE}), {})
    assert r[0]["contract"] == "internship" and r[0]["country"] == "FR"

    ad = {"id": "adzuna", "type": "adzuna", "name": "Adzuna", "queries": ["q"]}
    with pytest.raises(Exception) as e:
        sources.fetch_adzuna(ad, FakeHttp({}), {"env": {}})
    assert "ADZUNA" in str(e.value)
    out = sources.fetch_adzuna(ad, FakeHttp({("GET", "https://api.adzuna.com/v1/api/jobs/fr/search/1"): fakes.ADZUNA}),
                               {"env": {"ADZUNA_APP_ID": "x", "ADZUNA_APP_KEY": "y"}})
    assert out[0]["company"] == "Safran Electronics & Defense"


def test_workable():
    src = {"id": "exotec", "type": "workable", "account": "exotec", "name": "Exotec"}
    url = "https://apply.workable.com/api/v1/widget/accounts/exotec"
    out = sources.fetch_workable(src, FakeHttp({("GET", url): fakes.WORKABLE}), {})
    assert [o["id"] for o in out] == ["exotec:AB12CD34", "exotec:EF56GH78"]
    first, second = out
    assert first["location"] == "Lille, Hauts-de-France" and first["country"] == "France" and first["department"] == "R&D"
    assert first["published"].day == 11 and "microcontrôleur" in first["description"] and first["url"].endswith("AB12CD34")
    assert second["country"] == "Japan" and second["location"] == "Tokyo"      # lieu repris de `locations` quand `city` est absent
    bare = {"jobs": [{"title": "Stage firmware", "shortcode": "ZZ99", "city": "Lille"}]}      # sans champ `url` : lien reconstruit
    assert sources.fetch_workable(src, FakeHttp({("GET", url): bare}), {})[0]["url"] == "https://apply.workable.com/exotec/j/ZZ99/"
    with pytest.raises(Exception) as e:
        sources.fetch_workable(src, FakeHttp({("GET", url): {"unexpected": 1}}), {})
    assert "Workable" in str(e.value)


def test_html_source():
    page = '<a href="/jobs/1">Stage PFE firmware embarqué</a><a href="/about">À propos de nous</a><a href="/jobs/2">CDI Comptable</a>'
    out = sources.fetch_html({"id": "x", "type": "html", "name": "X", "url": "https://x.fr/carrieres"},
                             FakeHttp({("GET", "https://x.fr/carrieres"): page}), {})
    assert [o["url"] for o in out] == ["https://x.fr/jobs/1"]


def test_discover_detects_platforms():
    page = '<iframe src="https://jobs.lever.co/verkor"></iframe> <a href="https://nxp.wd3.myworkdayjobs.com/en-US/careers">x</a>'
    names = {n for n, _ in discover.detect(page)}
    assert names == {"lever", "workday"}
    blocks = dict(discover.detect(page))
    assert "tenant: nxp, wd: wd3, site: careers" in blocks["workday"]
    wk = dict(discover.detect('<a href="https://apply.workable.com/exotec/">Carrières</a> <a href="https://apply.workable.com/j/AB12CD34">x</a>'))
    assert "type: workable, account: exotec" in wk["workable"]
    assert not discover.detect('<a href="https://apply.workable.com/j/AB12CD34">une seule offre</a>')


# ============================================================================== passage complet
CFG = {"search": {"min_score": 2, "require_france": True, "require_intern": True},
       "polling": {"default_min_interval_minutes": 10, "enrich_budget_per_run": 40},
       "notify": {"enabled": True, "include_defense": False, "max_per_mail": 30},
       "retention_days_closed": 21, "heartbeat_minutes": 60}

COMPANIES = {"sources": [
    {"id": "verkor", "name": "Verkor", "type": "lever", "site": "verkor", "france": True, "defense": "no"},
    {"id": "alten", "name": "ALTEN", "type": "smartrecruiters", "company": "ALTEN", "queries": ["stage"], "defense": "mixed"},
    {"id": "airbus", "name": "Airbus", "type": "workday", "tenant": "ag", "wd": "wd3", "site": "Airbus", "queries": ["stage"], "defense": "mixed"},
    {"id": "adz", "name": "Adzuna", "type": "adzuna", "queries": ["q"], "defense": "mixed"},
]}

WD_BASE = "https://ag.wd3.myworkdayjobs.com/wday/cxs/ag/Airbus"


def routes(over=None):
    r = {
        ("GET", "https://api.lever.co/v0/postings/verkor"): fakes.LEVER,
        ("GET", "https://api.smartrecruiters.com/v1/companies/ALTEN/postings"): fakes.SR_LIST,
        ("GET", "https://api.smartrecruiters.com/v1/companies/ALTEN/postings/7440001"): fakes.SR_DETAIL,
        ("GET", "https://api.smartrecruiters.com/v1/companies/ALTEN/postings/7440002"): {
            "location": {"city": "Munich", "country": "de"}, "jobAd": {"sections": {"jobDescription": {"text": "<p>Internship in embedded software.</p>"}}}},
        ("GET", WD_BASE + "/job/Paris/Stage-compta_R-1003"): {"jobPostingInfo": {"jobDescription": "<p>Stage compta</p>", "location": "Paris", "country": {"descriptor": "France"}}},
        ("POST", f"{WD_BASE}/jobs"): fakes.workday_page,
        **{("GET", WD_BASE + p): d for p, d in fakes.WD_DETAIL.items()},
    }
    r.update(over or {})
    return r


def do_run(tmp_path, http, mailer, now, companies=COMPANIES, **kw):
    return run(CFG, companies, data_dir=tmp_path / "data", site_dir=tmp_path / "site", http=http, env={}, now=now,
               mailer=mailer, log=lambda *_: None, **kw)


def offers_file(tmp_path):
    return json.loads((tmp_path / "site" / "data" / "offers.json").read_text(encoding="utf-8"))["offers"]


def test_first_run_sends_one_digest_and_keeps_only_relevant(tmp_path):
    mail = FakeMailer()
    res = do_run(tmp_path, FakeHttp(routes()), mail, NOW)
    titles = {o["title"] for o in offers_file(tmp_path)}
    # gardées : BMS (Lever), PFE logiciel embarqué (SR), 2 offres Workday (NFC Caen, Airbus bancs d'essais)
    assert any("BMS" in t for t in titles)
    assert any("logiciel embarqué" in t for t in titles)
    assert any("Firmware NFC" in t for t in titles)
    # écartées : DevOps (hors domaine), Munich (hors France), CDI (pas un stage), compta (hors domaine)
    assert not any("DevOps" in t or "Comptabilité" in t or "Embedded Software Engineer" in t for t in titles)
    assert res["first_run"] is True
    assert len(mail.sent) == 1 and "Premier balayage" in mail.sent[0][0]
    # l'offre Airbus mentionne « Defence and Space » -> étiquetée défense et absente du mail
    airbus = [o for o in offers_file(tmp_path) if o["source"] == "airbus" and "Bancs" in o["title"]][0]
    assert airbus["defense"] == "yes" and airbus["y2027"] is True
    assert "bancs d'essais" not in mail.sent[0][1]
    assert all(o["notified_at"] for o in offers_file(tmp_path) if o["defense"] != "yes")


def test_second_run_mails_only_new_offers(tmp_path):
    mail = FakeMailer()
    do_run(tmp_path, FakeHttp(routes()), mail, NOW)
    mail.sent.clear()
    # même état : rien de nouveau, aucun mail
    do_run(tmp_path, FakeHttp(routes()), mail, NOW + timedelta(minutes=15))
    assert mail.sent == []
    # une nouvelle offre apparaît chez Verkor
    new = dict(fakes.LEVER[0], id="aaaa-3", text="Stage PFE - Firmware BMS STM32", hostedUrl="https://jobs.lever.co/verkor/aaaa-3")
    http = FakeHttp(routes({("GET", "https://api.lever.co/v0/postings/verkor"): fakes.LEVER + [new]}))
    res = do_run(tmp_path, http, mail, NOW + timedelta(minutes=30))
    assert [o["title"] for o in res["new"]] == ["Stage PFE - Firmware BMS STM32"]
    assert len(mail.sent) == 1 and "Nouvelle offre" in mail.sent[0][0] and "aaaa-3" in mail.sent[0][1]


def test_failing_source_does_not_close_offers_or_block_others(tmp_path):
    mail = FakeMailer()
    do_run(tmp_path, FakeHttp(routes()), mail, NOW)
    before = [o for o in offers_file(tmp_path) if o["source"] == "verkor"]
    assert before and not before[0]["closed_at"]
    down = routes({("GET", "https://api.lever.co/v0/postings/verkor"): SourceError("HTTP 503")})
    res = do_run(tmp_path, FakeHttp(down), mail, NOW + timedelta(minutes=15))
    health = {s["id"]: s for s in res["health"]["sources"]}
    assert health["verkor"]["status"] == "error" and "503" in health["verkor"]["error"]
    assert health["alten"]["status"] == "ok"
    assert all(not o["closed_at"] for o in offers_file(tmp_path) if o["source"] == "verkor")


def test_offer_disappearing_is_closed_then_purged(tmp_path):
    mail = FakeMailer()
    do_run(tmp_path, FakeHttp(routes()), mail, NOW)
    gone = routes({("GET", "https://api.lever.co/v0/postings/verkor"): []})
    do_run(tmp_path, FakeHttp(gone), mail, NOW + timedelta(minutes=15))
    assert all(o["closed_at"] for o in offers_file(tmp_path) if o["source"] == "verkor")
    do_run(tmp_path, FakeHttp(gone), mail, NOW + timedelta(days=22))
    assert not [o for o in offers_file(tmp_path) if o["source"] == "verkor"]


def test_source_min_score_override_drops_known_weak_offers(tmp_path):
    mail = FakeMailer()
    do_run(tmp_path, FakeHttp(routes()), mail, NOW)
    assert [o for o in offers_file(tmp_path) if o["source"] == "verkor"]
    # seuil resserré pour cette source : ses offres déjà connues, devenues trop faibles, disparaissent
    strict = {"sources": [dict(COMPANIES["sources"][0], min_score=99)]}
    do_run(tmp_path, FakeHttp(routes()), mail, NOW + timedelta(minutes=15), companies=strict)
    assert not [o for o in offers_file(tmp_path) if o["source"] == "verkor"]
    assert [o for o in offers_file(tmp_path) if o["source"] == "alten"]  # les autres sources ne bougent pas


def test_mail_failure_is_retried_next_run(tmp_path):
    bad, good = FakeMailer(fail=True), FakeMailer()
    res = do_run(tmp_path, FakeHttp(routes()), bad, NOW)
    assert res["health"]["mail"]["last_error"] and not any(o["notified_at"] for o in offers_file(tmp_path))
    do_run(tmp_path, FakeHttp(routes()), good, NOW + timedelta(minutes=15))
    assert len(good.sent) == 1  # rattrapage des offres jamais notifiées
    assert all(o["notified_at"] for o in offers_file(tmp_path) if o["defense"] != "yes")


def test_no_mailer_still_fills_dashboard(tmp_path):
    res = do_run(tmp_path, FakeHttp(routes()), None, NOW)
    assert res["open"] >= 3 and res["health"]["mail"]["configured"] is False


def test_adzuna_skipped_without_keys_and_defense_company_flagged(tmp_path):
    res = do_run(tmp_path, FakeHttp(routes()), FakeMailer(), NOW)
    assert {s["id"]: s for s in res["health"]["sources"]}["adz"]["status"] == "skipped"
    http = FakeHttp(routes({("GET", "https://api.adzuna.com/v1/api/jobs/fr/search/1"): fakes.ADZUNA}))
    res = run(CFG, COMPANIES, data_dir=tmp_path / "d2", site_dir=tmp_path / "s2", http=http,
              env={"ADZUNA_APP_ID": "a", "ADZUNA_APP_KEY": "b"}, now=NOW, mailer=None, log=lambda *_: None)
    by_company = {o["company"]: o for o in json.loads((tmp_path / "s2/data/offers.json").read_text())["offers"] if o["source"] == "adz"}
    assert by_company["Safran Electronics & Defense"]["defense"] == "yes"
    assert by_company["Exemple Semi"]["defense"] == "no"


def test_cross_platform_duplicate_is_kept_once(tmp_path):
    companies = {"sources": [
        {"id": "kick_sr", "name": "Kickmaker", "type": "smartrecruiters", "company": "Kick", "france": True, "queries": ["stage"]},
        {"id": "kick_lv", "name": "Kickmaker", "type": "lever", "site": "kick", "france": True},
    ]}
    sr = {"totalFound": 1, "content": [{"id": "1", "name": "Stage PFE firmware embarqué", "location": {"city": "Paris", "country": "fr"},
                                        "typeOfEmployment": {"label": "Intern"}}]}
    lv = [{"id": "z", "text": "Stage PFE firmware embarqué", "hostedUrl": "https://jobs.lever.co/kick/z",
           "categories": {"location": "Paris", "commitment": "Stage"}, "descriptionPlain": "firmware"}]
    http = FakeHttp({("GET", "https://api.smartrecruiters.com/v1/companies/Kick/postings"): sr,
                     ("GET", "https://api.smartrecruiters.com/v1/companies/Kick/postings/1"): {"jobAd": {"sections": {"jobDescription": {"text": "firmware embarqué stage"}}}},
                     ("GET", "https://api.lever.co/v0/postings/kick"): lv})
    do_run(tmp_path, http, None, NOW, companies=companies)
    assert len(offers_file(tmp_path)) == 1


def test_enrich_budget_defers_instead_of_dropping(tmp_path):
    cfg = {**CFG, "polling": {**CFG["polling"], "enrich_budget_per_run": 1}}
    kw = dict(data_dir=tmp_path / "data", site_dir=tmp_path / "site", http=FakeHttp(routes()), env={}, mailer=None, log=lambda *_: None)
    only_wd = {"sources": [COMPANIES["sources"][2]]}
    run(cfg, only_wd, now=NOW, **kw)
    assert len(offers_file(tmp_path)) == 1  # budget = 1 -> une seule offre examinée
    run(cfg, only_wd, now=NOW + timedelta(minutes=15), **kw)
    assert len(offers_file(tmp_path)) == 2  # la suivante est traitée au passage suivant, pas perdue


def test_dry_run_writes_nothing(tmp_path):
    do_run(tmp_path, FakeHttp(routes()), FakeMailer(), NOW, dry=True)
    assert not (tmp_path / "site").exists() and not (tmp_path / "data").exists()


def test_build_mail_formats():
    o = {"title": "Stage firmware", "company": "ACME", "location": "Lyon", "url": "https://x/1", "tags": ["firmware"],
         "defense": "unknown", "published": "2026-12-14T10:00:00Z"}
    subject, text, body = build_mail([o], prefix="[T]")
    assert subject.startswith("[T] Nouvelle offre") and "défense ?" in text and "https://x/1" in body
    subject, *_ = build_mail([o, {**o, "company": "BETA"}], prefix="[T]")
    assert "2 nouvelles offres" in subject


def test_idle_runs_do_not_touch_files(tmp_path):
    """Sans nouveauté, aucun fichier ne change (donc aucun commit / redéploiement inutile)."""
    mail = FakeMailer()
    do_run(tmp_path, FakeHttp(routes()), mail, NOW)
    do_run(tmp_path, FakeHttp(routes()), mail, NOW + timedelta(minutes=15))  # absorbe new_this_run: N -> 0

    def snapshot():
        return {p.name: p.read_text(encoding="utf-8") for p in sorted((tmp_path).rglob("*.json"))}

    before = snapshot()
    do_run(tmp_path, FakeHttp(routes()), mail, NOW + timedelta(minutes=30))
    assert snapshot() == before
    # au-delà du battement de coeur (60 min), health.json prouve que la surveillance tourne encore
    do_run(tmp_path, FakeHttp(routes()), mail, NOW + timedelta(minutes=90))
    health = json.loads((tmp_path / "site/data/health.json").read_text())
    assert health["last_run"] == "2026-12-15T11:30:00Z"
