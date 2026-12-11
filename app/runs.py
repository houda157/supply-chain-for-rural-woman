"""Runs de l'interface : lister, lancer (scripts de scenarios/), décrire, exporter.

Un run est un sous-dossier de `runs/` qui contient au moins le fichier des hubs de M1.
"""
from __future__ import annotations

import ast
import io
import json
import os
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import pandas as pd

import fichiers as F


def lister_runs() -> list[Path]:
    if not F.DOSSIER_RUNS.exists():
        return []
    return sorted(p for p in F.DOSSIER_RUNS.iterdir() if p.is_dir() and (p / F.HUBS).exists())


def scripts_scenarios() -> list[dict]:
    """Scripts `scenarios/NN_*.py` avec la première ligne de leur docstring."""
    out = []
    for p in sorted(F.DOSSIER_SCENARIOS.glob("[0-9][0-9]_*.py")):
        try:
            doc = ast.get_docstring(ast.parse(p.read_text(encoding="utf-8"))) or ""
        except SyntaxError:
            doc = ""
        out.append({"nom": p.stem, "chemin": p, "doc": doc.strip().splitlines()[0] if doc.strip() else ""})
    return out


def decrire(run: Path) -> dict:
    """Contenu de scenario.json s'il existe, sinon le nom du dossier."""
    p = Path(run) / F.SCENARIO_JSON
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {"nom": Path(run).name}


def lancer(script: dict, timeout: int = 900) -> tuple[int, str, Path]:
    """Exécute un script de scénario avec PROJETRO_RUN_DIR=runs/<nom>, puis écrit scenario.json."""
    dossier = F.DOSSIER_RUNS / script["nom"]
    env = dict(os.environ, PROJETRO_RUN_DIR=str(dossier), PYTHONIOENCODING="utf-8",
               COLUMNS="110", NO_COLOR="1")
    try:
        r = subprocess.run([sys.executable, str(script["chemin"])], cwd=str(F.RACINE), env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout)
        code, sortie = r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired as e:
        code, sortie = -1, f"Délai dépassé ({timeout} s)\n{e.stdout or ''}"
    if dossier.exists():
        (dossier / F.SCENARIO_JSON).write_text(json.dumps(
            {"nom": script["nom"], "date": datetime.now().isoformat(timespec="seconds"),
             "docstring": script["doc"], "code_retour": code}, ensure_ascii=False, indent=2),
            encoding="utf-8")
    return code, sortie, dossier


# --------------------------------------------------------------------------- import / export
def verifier_import(nom: str, df: pd.DataFrame) -> str | None:
    """Message d'erreur, ou None si le fichier peut remplacer celui du run."""
    if nom not in F.FIXES:
        return f"« {nom} » n'est pas un fichier de données fixes du catalogue."
    attendu = F.colonnes_catalogue().get(nom)
    if not attendu:
        return f"Colonnes de « {nom} » introuvables dans le catalogue."
    if list(df.columns) != attendu:
        return (f"Colonnes refusées.\n\nAttendu : {', '.join(attendu)}\n\n"
                f"Reçu : {', '.join(map(str, df.columns))}")
    return None


def export_excel(run: Path) -> bytes:
    """Tout le run, une feuille par fichier CSV (openpyxl)."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for nom in F.fichiers_csv(run):
            df = F.lire(run, nom)
            df.to_excel(xw, sheet_name=nom.removesuffix(".csv")[:31], index=False)
    return buf.getvalue()


def export_zip(run: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(Path(run).iterdir()):
            if p.is_file():
                z.write(p, arcname=p.name)
    return buf.getvalue()
