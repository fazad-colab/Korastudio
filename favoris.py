"""Favoris, morceaux lus récemment et listes de lecture de KoraStudio (fichier JSON dans les données de l'application)."""
import json
import os
import time
from pathlib import Path

from parametres_omnimath import dossier_donnees

_MAX_RECENTS = 100


def _chemin():
    return Path(dossier_donnees()) / "favoris_korastudio.json"


def _lire():
    try:
        d = json.loads(_chemin().read_text(encoding="utf-8"))
        if isinstance(d, dict):
            return {"favoris": list(d.get("favoris", [])), "recents": list(d.get("recents", [])),
                    "listes": dict(d.get("listes", {}))}
    except Exception:
        pass
    return {"favoris": [], "recents": [], "listes": {}}


def _ecrire(d):
    p = _chemin()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def est_favori(chemin):
    return str(chemin) in _lire()["favoris"]


def basculer_favori(chemin):
    """Retourne True si le morceau est maintenant un favori."""
    d, chemin = _lire(), str(chemin)
    if chemin in d["favoris"]:
        d["favoris"].remove(chemin)
        oui = False
    else:
        d["favoris"].append(chemin)
        oui = True
    _ecrire(d)
    return oui


def favoris():
    """Favoris dont le fichier existe encore."""
    return [c for c in _lire()["favoris"] if os.path.isfile(c)]


def noter_lu(chemin):
    d, chemin = _lire(), str(chemin)
    if chemin in d["recents"]:
        d["recents"].remove(chemin)
    d["recents"].insert(0, chemin)
    d["recents"] = d["recents"][:_MAX_RECENTS]
    _ecrire(d)


def recents():
    return [c for c in _lire()["recents"] if os.path.isfile(c)]


def enregistrer_liste(nom, chemins):
    d = _lire()
    nom = (nom or "").strip() or f"Liste {len(d['listes']) + 1}"
    d["listes"][nom] = {"chemins": [str(c) for c in chemins], "date": time.time()}
    _ecrire(d)
    return nom


def listes():
    """{nom: [chemins existants]}"""
    return {n: [c for c in v.get("chemins", []) if os.path.isfile(c)] for n, v in _lire()["listes"].items()}


def supprimer_liste(nom):
    d = _lire()
    d["listes"].pop(nom, None)
    _ecrire(d)


def ajouter_a_liste(nom, chemins):
    actuels = listes().get(nom, [])
    enregistrer_liste(nom, actuels + [str(c) for c in chemins if str(c) not in actuels])


def renommer_liste(ancien, nouveau):
    d = _lire()
    nouveau = (nouveau or "").strip()
    if not nouveau or nouveau in d["listes"] or ancien not in d["listes"]:
        return False
    d["listes"][nouveau] = d["listes"].pop(ancien)
    _ecrire(d)
    return True
