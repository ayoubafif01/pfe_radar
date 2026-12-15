"""Lecture/écriture des fichiers de données (JSON stable pour des commits propres)."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


def load_json(path: Path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except json.JSONDecodeError:
        # fichier corrompu : on repart de zéro plutôt que de planter la surveillance
        return default


def save_json(path: Path, obj) -> bool:
    """Écrit seulement si le contenu change ; renvoie True si le fichier a été modifié."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)
    return True
