"""Corbeille générale de KoraStudio : rien n'est effacé tout de suite, tout peut être restauré.

Les fichiers sont déplacés dans <données>/corbeille/ avec un index JSON (chemin d'origine, date, taille).
Purge automatique après DUREE_JOURS jours.
"""
import json
import os
import shutil
import time
import uuid
from pathlib import Path

from parametres_omnimath import dossier_donnees

DUREE_JOURS = 30


def _dossier():
    d = Path(dossier_donnees()) / "corbeille"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _index_path():
    return _dossier() / "index.json"


def _lire():
    try:
        data = json.loads(_index_path().read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _ecrire(liste):
    tmp = _index_path().with_suffix(".tmp")
    tmp.write_text(json.dumps(liste, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, _index_path())  # écriture atomique : l'index n'est jamais à moitié écrit


def mettre(chemin):
    """Déplace un fichier dans la corbeille. Retourne (ok, message)."""
    src = Path(chemin)
    if not src.is_file():
        return False, "Fichier introuvable."
    ident = uuid.uuid4().hex[:12]
    dest = _dossier() / f"{ident}__{src.name}"
    try:
        taille = src.stat().st_size
        shutil.move(str(src), str(dest))
    except Exception as e:
        return False, f"Impossible de mettre à la corbeille : {e}"
    liste = _lire()
    liste.append({"id": ident, "nom": src.name, "origine": str(src), "date": time.time(), "taille": taille,
                  "fichier": dest.name})
    _ecrire(liste)
    return True, f"{src.name} mis à la corbeille."


def lister():
    """Éléments présents (plus récents d'abord). Les entrées dont le fichier a disparu sont retirées."""
    liste, gardes = _lire(), []
    for e in liste:
        if (_dossier() / e.get("fichier", "")).is_file():
            gardes.append(e)
    if len(gardes) != len(liste):
        _ecrire(gardes)
    return sorted(gardes, key=lambda e: e["date"], reverse=True)


def chemin_dans_corbeille(entree):
    return str(_dossier() / entree["fichier"])


def restaurer(ident):
    """Remet le fichier à sa place d'origine (ou dans Téléchargements/KoraStudio si elle est inaccessible)."""
    liste = _lire()
    e = next((x for x in liste if x["id"] == ident), None)
    if not e:
        return False, "Élément introuvable."
    src = _dossier() / e["fichier"]
    if not src.is_file():
        return False, "Le fichier n'existe plus."
    dest = Path(e["origine"])
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            dest = dest.with_name(f"{dest.stem}_restaure{dest.suffix}")
        shutil.move(str(src), str(dest))
    except Exception:
        try:
            alt = Path(dossier_donnees()) / "restaures"
            alt.mkdir(parents=True, exist_ok=True)
            dest = alt / e["nom"]
            shutil.move(str(src), str(dest))
        except Exception as e2:
            return False, f"Restauration impossible : {e2}"
    _ecrire([x for x in liste if x["id"] != ident])
    return True, f"Restauré : {dest}"


def supprimer_definitivement(ident):
    liste = _lire()
    e = next((x for x in liste if x["id"] == ident), None)
    if not e:
        return False
    try:
        (_dossier() / e["fichier"]).unlink()
    except FileNotFoundError:
        pass
    except Exception:
        return False
    _ecrire([x for x in liste if x["id"] != ident])
    return True


def vider():
    """Supprime tout pour de bon. Retourne le nombre d'éléments effacés."""
    n = 0
    for e in _lire():
        if supprimer_definitivement(e["id"]):
            n += 1
    return n


def purger_anciens(jours=DUREE_JOURS):
    limite = time.time() - jours * 86400
    n = 0
    for e in _lire():
        if e.get("date", time.time()) < limite and supprimer_definitivement(e["id"]):
            n += 1
    return n


def taille_totale():
    return sum(e.get("taille", 0) for e in lister())
