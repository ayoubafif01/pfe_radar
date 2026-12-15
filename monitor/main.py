"""Point d'entrée : `python -m monitor.main`.

Un passage = interroger chaque source due -> filtrer -> dédoublonner -> écrire les fichiers -> envoyer UN mail
pour les offres nouvelles. Une source en panne n'arrête jamais les autres et n'efface jamais d'offres.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys
import time
from pathlib import Path

import yaml

from . import filters
from .net import Http, SourceError, SourceSkipped
from .notify import Mailer, build_mail
from .sources import CONNECTORS
from .store import load_json, save_json
from .util import fingerprint, iso, parse_iso, utcnow

ROOT = Path(__file__).resolve().parent.parent


def load_env_file(path: Path) -> dict:
    """Lit un fichier .env simple (CLE=valeur) pour l'usage local ; les vraies variables d'environnement priment."""
    env: dict = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    env.update({k: v for k, v in os.environ.items() if v})
    return env


def _hash(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()[:10]


def _snippet(o: dict) -> str:
    text = " ".join((o.get("description") or "").split())
    return text[:320] + ("…" if len(text) > 320 else "")


def _is_due(meta: dict, interval_min: float, now) -> bool:
    last = parse_iso(meta.get("last_attempt"))
    return not last or (now - last).total_seconds() >= interval_min * 60 - 30


def run(cfg: dict, companies: dict, *, data_dir: Path, site_dir: Path, http: Http, env: dict, now=None,
        mailer: "Mailer | None" = None, only: set[str] | None = None, dry: bool = False, log=print) -> dict:
    now = now or utcnow()
    poll = cfg.get("polling", {})
    search = cfg.get("search", {})
    notify_cfg = cfg.get("notify", {})
    offers_path, health_path = site_dir / "data" / "offers.json", site_dir / "data" / "health.json"
    state_path = data_dir / "state.json"

    prev = load_json(offers_path, {"offers": [], "generated_at": None})
    db: dict[str, dict] = {o["id"]: o for o in prev.get("offers", [])}
    first_run = prev.get("generated_at") is None
    state = load_json(state_path, {"rejected": {}, "pending": {}, "meta": {}})
    rejected, pending, meta = state.setdefault("rejected", {}), state.setdefault("pending", {}), state.setdefault("meta", {})
    prev_health = {s["id"]: s for s in load_json(health_path, {}).get("sources", [])}
    fps = {o.get("fp"): o["id"] for o in db.values() if o.get("fp")}

    ctx = {"now": now, "env": env}
    budget = int(poll.get("enrich_budget_per_run", 40))
    health_sources, new_ids, errors = [], [], 0

    for src in companies.get("sources", []):
        sid = src["id"]
        if only and sid not in only:
            if sid in prev_health:
                health_sources.append(prev_health[sid])
            continue
        interval = float(src.get("min_interval_minutes", poll.get("default_min_interval_minutes", 10)))
        if not _is_due(meta.get(sid, {}), interval, now) and not only:
            if sid in prev_health:
                health_sources.append(prev_health[sid])
            continue
        entry = {"id": sid, "name": src.get("name", sid), "type": src["type"], "defense": src.get("defense", "no"),
                 "last_attempt": iso(now), "last_ok": prev_health.get(sid, {}).get("last_ok")}
        t0 = time.monotonic()
        meta.setdefault(sid, {})["last_attempt"] = iso(now)
        fetch, enrich = CONNECTORS[src["type"]]
        # seuil de pertinence : global (config.yaml), resserrable par source (`min_score` dans companies.yaml)
        src_min = int(src.get("min_score", search.get("min_score", 2)))
        try:
            raw = fetch(src, http, ctx)
        except SourceSkipped as e:
            entry.update(status="skipped", error=str(e), raw=0, kept=0, new=0)
        except SourceError as e:
            errors += 1
            entry.update(status="error", error=str(e), raw=0, kept=0, new=0)
        except Exception as e:  # bug de parsing : on le montre au lieu de planter les autres sources
            errors += 1
            entry.update(status="error", error=f"{type(e).__name__}: {str(e)[:200]}", raw=0, kept=0, new=0)
        else:
            kept_ids, seen_raw, n_new = set(), set(), 0
            for o in raw:
                oid = o["id"]
                seen_raw.add(oid)
                if oid in db:
                    if db[oid].get("score", src_min) < src_min:
                        # le seuil de cette source a été resserré depuis : on retire l'offre devenue hors-sujet
                        fps.pop(db[oid].get("fp"), None)
                        del db[oid]
                        rejected[oid] = {"h": _hash(o["title"]), "ts": iso(now)}
                        continue
                    kept_ids.add(oid)
                    db[oid]["closed_at"] = None
                    continue
                th = _hash(o["title"])
                if rejected.get(oid, {}).get("h") == th:
                    continue
                # 1) tri rapide sur le titre/contrat/description déjà connus
                if search.get("require_intern", True) and not filters.is_internship(o["title"], o["contract"], o["description"]):
                    rejected[oid] = {"h": th, "ts": iso(now)}
                    continue
                # 2) détails (description, pays) : seulement pour un stage probable et nouveau
                if enrich and not o["description"]:
                    if budget <= 0:
                        continue  # on réessaiera au prochain passage
                    budget -= 1
                    try:
                        enrich(o, src, http)
                        pending.pop(oid, None)
                    except SourceError as e:
                        tries = pending.get(oid, 0) + 1
                        pending[oid] = tries
                        if tries < 3:
                            log(f"  ! détail indisponible pour {oid} ({e}), nouvel essai au prochain passage")
                            continue
                v = filters.evaluate(
                    o, company_defense=src.get("defense", "no"), default_france=bool(src.get("france", False)),
                    min_score=src_min, require_france=bool(search.get("require_france", True)),
                    require_intern=bool(search.get("require_intern", True)), detailed=bool(o["description"]))
                if not v.keep:
                    rejected[oid] = {"h": th, "ts": iso(now)}
                    continue
                fp = fingerprint(o["company"], o["title"], o["location"])
                if fp in fps and fps[fp] != oid:
                    rejected[oid] = {"h": th, "ts": iso(now)}  # même offre vue via une autre plateforme
                    continue
                fps[fp] = oid
                db[oid] = {
                    "id": oid, "source": sid, "company": o["company"], "title": o["title"], "url": o["url"],
                    "location": o["location"], "published": iso(o["published"]), "contract": o["contract"],
                    "tags": v.tags, "score": v.score, "defense": v.defense, "y2027": v.y2027, "snippet": _snippet(o),
                    "fp": fp, "first_seen": iso(now), "closed_at": None, "notified_at": None,
                }
                kept_ids.add(oid)
                new_ids.append(oid)
                n_new += 1
            # offres de CETTE source qui ont disparu de la liste -> fermées (seulement car la lecture a réussi)
            for oid, cur in db.items():
                if cur["source"] == sid and oid not in seen_raw and not cur.get("closed_at"):
                    cur["closed_at"] = iso(now)
            for oid in [k for k in rejected if k.startswith(f"{sid}:") and k not in seen_raw]:
                del rejected[oid]
            status, note = "ok", ""
            if not raw:
                note = "0 offre renvoyée : la liste est vide ou la page est construite en JavaScript"
            entry.update(status=status, error=None, note=note, raw=len(raw), kept=len(kept_ids), new=n_new, last_ok=iso(now))
        entry["ms"] = int((time.monotonic() - t0) * 1000)
        health_sources.append(entry)
        log(f"[{entry['status']:7}] {entry['name']:<28} brut={entry.get('raw', 0):<4} gardées={entry.get('kept', 0):<3} "
            f"nouvelles={entry.get('new', 0):<2} {entry.get('error') or ''}")

    # purge des offres fermées depuis longtemps
    keep_days = int(cfg.get("retention_days_closed", 21))
    for oid in [k for k, o in db.items() if o.get("closed_at") and (now - parse_iso(o["closed_at"])).days >= keep_days]:
        del db[oid]

    # ---------- mail
    to_notify = [db[i] for i in new_ids if i in db]
    if not notify_cfg.get("include_defense", False):
        to_notify = [o for o in to_notify if o["defense"] != "yes"]
    if first_run:  # premier passage : un seul récapitulatif des offres ouvertes, pas un mail par offre
        to_notify = [o for o in db.values() if not o.get("closed_at") and (notify_cfg.get("include_defense") or o["defense"] != "yes")]
    to_notify.sort(key=lambda o: (o.get("published") or o["first_seen"]), reverse=True)
    mail_state = {"configured": mailer is not None, "last_sent": load_json(health_path, {}).get("mail", {}).get("last_sent"),
                  "last_error": None}
    sent_ids: list[str] = []
    if notify_cfg.get("enabled", True) and to_notify:
        cap = int(notify_cfg.get("max_per_mail", 30))
        batch = to_notify[:cap]
        if mailer is None:
            log(f"mail : non configuré ({len(to_notify)} offre(s) à signaler, rien d'envoyé)")
        elif dry:
            log(f"mail (simulation) : {len(batch)} offre(s) -> {mailer.to}")
        else:
            subject, text, body = build_mail(batch, prefix=notify_cfg.get("subject_prefix", "[PFE Radar]"),
                                             dashboard_url=env.get("DASHBOARD_URL", ""), initial=first_run,
                                             total_open=sum(1 for o in db.values() if not o.get("closed_at")))
            try:
                mailer.send(subject, text, body)
                sent_ids = [o["id"] for o in batch]
                mail_state["last_sent"] = iso(now)
                log(f"mail : envoyé ({len(batch)} offre(s))")
            except Exception as e:
                mail_state["last_error"] = f"{type(e).__name__}: {str(e)[:160]}"
                errors += 1
                log(f"mail : ÉCHEC {mail_state['last_error']} (nouvel essai au prochain passage)")
    if mailer is None:
        mail_state["last_error"] = None
    for oid in sent_ids:
        db[oid]["notified_at"] = iso(now)
    if first_run and mailer is None:
        pass  # sans mail configuré on ne bloque pas : les offres restent visibles dans le dashboard
    # offres déjà vues mais jamais notifiées (mail en échec) : renvoi au passage suivant
    # (to_notify contient seulement new_ids ; on ajoute les anciennes non notifiées)
    if mailer is not None and not first_run and not dry and not sent_ids and mail_state["last_error"] is None:
        late = [o for o in db.values() if not o.get("notified_at") and not o.get("closed_at") and o["id"] not in new_ids
                and (notify_cfg.get("include_defense") or o["defense"] != "yes")]
        if late:
            batch = sorted(late, key=lambda o: o["first_seen"], reverse=True)[: int(notify_cfg.get("max_per_mail", 30))]
            subject, text, body = build_mail(batch, prefix=notify_cfg.get("subject_prefix", "[PFE Radar]"),
                                             dashboard_url=env.get("DASHBOARD_URL", ""))
            try:
                mailer.send(subject, text, body)
                for o in batch:
                    db[o["id"]]["notified_at"] = iso(now)
                mail_state["last_sent"] = iso(now)
                log(f"mail : rattrapage envoyé ({len(batch)} offre(s) non notifiées)")
            except Exception as e:
                mail_state["last_error"] = f"{type(e).__name__}: {str(e)[:160]}"
                errors += 1

    # ---------- écriture
    def order(o):
        return o.get("published") or o["first_seen"]

    offers_sorted = sorted(db.values(), key=order, reverse=True)
    changed = offers_sorted != prev.get("offers", [])
    # « generated_at » = dernière modification de la LISTE (pas de commit inutile) ; la fraîcheur est dans health.json
    out_offers = {"generated_at": iso(now) if changed else prev.get("generated_at"), "offers": offers_sorted}
    # Les offres sans mail configuré sont considérées « vues » : pas de rattrapage infini si on n'a pas de SMTP
    health = {"last_run": iso(now), "sources": sorted(health_sources, key=lambda s: s["name"].lower()), "mail": mail_state,
              "totals": {"open": sum(1 for o in offers_sorted if not o.get("closed_at")),
                         "new_this_run": len(new_ids), "errors": errors}}
    wrote = False
    if not dry:
        wrote = save_json(offers_path, out_offers)
        # health : on n'écrit que s'il y a du nouveau ou au bout de `heartbeat_minutes` (évite 96 commits par jour)
        old_health = load_json(health_path, {})
        hb = float(cfg.get("heartbeat_minutes", 60))
        last_written = parse_iso(old_health.get("last_run"))
        comparable = lambda h: {k: v for k, v in h.items() if k != "last_run"}  # noqa: E731
        strip = lambda h: {**comparable(h), "sources": [  # noqa: E731
            {k: v for k, v in s.items() if k not in ("ms", "last_attempt", "last_ok")} for s in h.get("sources", [])]}
        if wrote or strip(old_health) != strip(health) or not last_written or (now - last_written).total_seconds() >= hb * 60:
            save_json(health_path, health)
        old_state = load_json(state_path, {})
        saved_at = parse_iso(old_state.get("saved_at"))
        core = lambda st: {k: v for k, v in st.items() if k not in ("meta", "saved_at")}  # noqa: E731
        if core(old_state) != core(state) or not saved_at or (now - saved_at).total_seconds() >= hb * 60:
            state["saved_at"] = iso(now)
            save_json(state_path, state)
    return {"new": [db[i] for i in new_ids if i in db], "errors": errors, "health": health, "first_run": first_run,
            "wrote": wrote, "open": health["totals"]["open"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="PFE Radar : surveillance des offres de stage embarqué/firmware/hardware")
    ap.add_argument("--config", default=str(ROOT / "config.yaml"))
    ap.add_argument("--companies", default=str(ROOT / "companies.yaml"))
    ap.add_argument("--only", help="ids de sources séparés par des virgules (ignore l'intervalle minimal)")
    ap.add_argument("--dry-run", action="store_true", help="ne rien écrire ni envoyer ; affiche ce qui serait trouvé")
    ap.add_argument("--test-mail", action="store_true", help="envoie un mail de test pour vérifier la configuration SMTP")
    a = ap.parse_args(argv)

    env = load_env_file(ROOT / ".env")
    mailer = Mailer.from_env(env)
    if a.test_mail:
        if not mailer:
            print("SMTP_USER / SMTP_PASSWORD absents : voir le README (étape « mail »).")
            return 2
        mailer.send("[PFE Radar] Mail de test", "Si tu lis ceci, les alertes mail fonctionnent.",
                    "<p>Si tu lis ceci, les alertes mail fonctionnent.</p>")
        print(f"Mail de test envoyé à {mailer.to}")
        return 0

    cfg = yaml.safe_load(Path(a.config).read_text(encoding="utf-8")) or {}
    companies = yaml.safe_load(Path(a.companies).read_text(encoding="utf-8")) or {}
    http = Http(user_agent=cfg.get("user_agent", "pfe-radar/1.0 (alerte personnelle de stage)"))
    res = run(cfg, companies, data_dir=ROOT / "data", site_dir=ROOT / "site", http=http, env=env, mailer=mailer,
              only=set(a.only.split(",")) if a.only else None, dry=a.dry_run)
    print(f"\n{len(res['new'])} nouvelle(s) offre(s) ; {res['open']} ouvertes au total ; {res['errors']} erreur(s) de source")
    if a.dry_run:
        for o in res["new"]:
            print(f" - [{o['company']}] {o['title']} ({o['location']}) tags={o['tags']} défense={o['defense']}\n   {o['url']}")
    # code 0 même si une source est en panne : l'état est visible dans le dashboard, le workflow ne doit pas échouer
    return 0


if __name__ == "__main__":
    sys.exit(main())
