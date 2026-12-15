"""Garde-fou : le dépôt est PUBLIC, il ne doit contenir aucune donnée personnelle.

La banque de candidature (téléphone, e-mail, texte des CV) reste dans le navigateur de l'utilisateur ;
ce test échoue si un numéro de téléphone, une adresse e-mail ou un fichier de banque réelle se retrouve
dans le code du dashboard, dans la documentation ou dans les fichiers de test.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PHONE = re.compile(r"(?<![\w.])(?:\+33|0033|0)\s?[1-9](?:[\s.\-]?\d{2}){4}(?!\d)")
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
ALLOWED_EMAIL_DOMAINS = {"example.org", "example.com", "gmail.com"}  # gmail.com : seulement dans les exemples de config
SCANNED = [*ROOT.joinpath("site").glob("*.js"), *ROOT.joinpath("site").glob("*.html"), *ROOT.joinpath("site").glob("*.css"),
           *ROOT.joinpath("tests", "fixtures").glob("*"), ROOT / "README.md"]


def test_no_phone_numbers_in_public_files():
    bad = [(f.name, m.group()) for f in SCANNED if f.is_file() for m in PHONE.finditer(f.read_text(encoding="utf-8"))
           if m.group().replace(" ", "") not in {"+33600000000"}]
    assert not bad, f"numéro de téléphone dans un fichier public : {bad}"


def test_no_real_emails_in_site_code():
    site = [f for f in SCANNED if f.parent.name == "site"]
    bad = [(f.name, m.group()) for f in site for m in EMAIL.finditer(f.read_text(encoding="utf-8"))]
    assert not bad, f"adresse e-mail dans le code du dashboard : {bad}"
    fixtures = [(f.name, m.group()) for f in ROOT.joinpath("tests", "fixtures").glob("*") for m in EMAIL.finditer(f.read_text(encoding="utf-8"))
                if m.group().split("@")[1] not in ALLOWED_EMAIL_DOMAINS - {"gmail.com"}]
    assert not fixtures, f"adresse non fictive dans les fixtures : {fixtures}"


def test_no_private_bank_files_committed():
    found = [p.name for pat in ("banque_perso*.json", "signature*.png", "CV_*.tex", "Lettre_*.tex") for p in ROOT.rglob(pat)
             if ".git" not in p.parts]
    assert not found, f"fichier privé dans le dépôt : {found}"
