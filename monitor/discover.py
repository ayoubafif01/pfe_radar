"""Outil pour ajouter une entreprise : `python -m monitor.discover https://careers.exemple.com`.

Il ouvre la page carrières, repère la plateforme de recrutement utilisée (Workday, SmartRecruiters, Lever,
Greenhouse, Ashby, Teamtailor, Recruitee, Workable) et affiche le bloc à coller dans companies.yaml.
"""
from __future__ import annotations

import re
import sys

from .net import Http, SourceError

PATTERNS = [
    ("workday", re.compile(r"https?://([\w-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([\w.-]+)"),
     lambda m: f"{{id: {m[1]}, name: \"{m[1]}\", type: workday, tenant: {m[1]}, wd: {m[2]}, site: {m[3]}, queries: [stage]}}"),
    ("smartrecruiters", re.compile(r"(?:jobs|careers)\.smartrecruiters\.com/([\w-]+)"),
     lambda m: f"{{id: {m[1].lower()}, name: \"{m[1]}\", type: smartrecruiters, company: {m[1]}, queries: [stage]}}"),
    ("lever", re.compile(r"jobs\.(?:eu\.)?lever\.co/([\w-]+)"),
     lambda m: f"{{id: {m[1].lower()}, name: \"{m[1]}\", type: lever, site: {m[1]}}}"),
    ("greenhouse", re.compile(r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board\?for=)?([\w-]+)"),
     lambda m: f"{{id: {m[1].lower()}, name: \"{m[1]}\", type: greenhouse, token: {m[1]}}}"),
    ("ashby", re.compile(r"jobs\.ashbyhq\.com/([\w.-]+)"),
     lambda m: f"{{id: {m[1].lower()}, name: \"{m[1]}\", type: ashby, board: {m[1]}}}"),
    ("teamtailor", re.compile(r"https?://([\w-]+)\.teamtailor\.com"),
     lambda m: f"{{id: {m[1].lower()}, name: \"{m[1]}\", type: teamtailor, sub: {m[1]}}}"),
    ("recruitee", re.compile(r"https?://([\w-]+)\.recruitee\.com"),
     lambda m: f"{{id: {m[1].lower()}, name: \"{m[1]}\", type: recruitee, sub: {m[1]}}}"),
    ("workable", re.compile(r"apply\.workable\.com/(?!j/|api/)([\w-]+)"),
     lambda m: f"{{id: {m[1].lower()}, name: \"{m[1]}\", type: workable, account: {m[1]}}}"),
]
UNSUPPORTED = {"personio": r"([\w-]+)\.jobs\.personio\.(?:de|com)",
               "successfactors": r"successfactors\.(?:com|eu)", "taleo": r"taleo\.net", "welcome to the jungle": r"welcometothejungle\.com"}


def detect(page: str) -> list[tuple[str, str]]:
    found = []
    for name, rx, fmt in PATTERNS:
        m = rx.search(page)
        if m:
            found.append((name, fmt(m)))
    return found


def main(argv=None) -> int:
    urls = (argv if argv is not None else sys.argv[1:])
    if not urls:
        print(__doc__)
        return 2
    http = Http()
    for url in urls:
        print(f"\n# {url}")
        try:
            page = http.get_text(url)
        except SourceError as e:
            print(f"# impossible de lire la page : {e}")
            continue
        found = detect(page)
        if found:
            for name, block in found:
                print(f"# plateforme détectée : {name}\n  - {block}")
        else:
            others = [n for n, rx in UNSUPPORTED.items() if re.search(rx, page, re.I)]
            if others:
                print(f"# plateforme détectée mais pas encore gérée : {', '.join(others)}")
            print("# aucune plateforme gérée repérée dans le HTML (page construite en JavaScript ?).")
            print("# Option : source de type html (liens simples), à tester :")
            print(f"  - {{id: ma_societe, name: \"Ma société\", type: html, url: \"{url}\", link_regex: \"stage|intern|pfe\", france: true}}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
