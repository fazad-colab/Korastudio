"""« Mes documents » : classeur hors ligne des documents scannés, avec recherche dans le texte.

Chaque scan réussi est enregistré (titre, date, fichier, texte lu). La recherche ignore les accents
et les majuscules et exige que tous les mots tapés soient présents (« limites suite » trouve un TD
qui parle de limites de suites). Aucun serveur : tout reste dans le dossier de données de l'app.
"""
import json
import os
import re
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path

from parametres_omnimath import dossier_donnees


def _dossier():
    d = dossier_donnees() / "classeur"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _index():
    return _dossier() / "index.json"


def normaliser(texte):
    """Minuscules sans accents ni ponctuation : pour comparer « Équation » et « equation »."""
    t = unicodedata.normalize("NFD", str(texte or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9α-ωπ√∑∫²³=+\-*/<>≤≥ ]+", " ", t)


def _lire():
    try:
        data = json.loads(_index().read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _ecrire(docs):
    try:
        _index().write_text(json.dumps(docs, ensure_ascii=False, indent=1), encoding="utf-8")
        return True
    except Exception:
        return False


def _chemin_texte(doc_id):
    return _dossier() / f"{doc_id}.txt"


def enregistrer(fichier, titre=None, texte="", pages=1, mode="", signature=""):
    """Ajoute un document au classeur. Retourne son identifiant."""
    doc_id = uuid.uuid4().hex[:10]
    texte = str(texte or "")
    try:
        _chemin_texte(doc_id).write_text(texte, encoding="utf-8")
    except Exception:
        pass
    docs = _lire()
    docs.insert(0, {
        "id": doc_id,
        "titre": (titre or Path(str(fichier)).stem).strip() or "Document",
        "fichier": str(fichier),
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "pages": int(pages or 1),
        "mode": mode,
        "avec_texte": bool(texte.strip()),
        "signature": str(signature).split("|")[5] if str(signature).count("|") > 5 else "",
    })
    _ecrire(docs)
    return doc_id


def lister():
    """Documents du plus récent au plus ancien. Marque ceux dont le fichier a disparu."""
    docs = _lire()
    for d in docs:
        d["existe"] = os.path.isfile(d.get("fichier", ""))
    return docs


def trouver(doc_id):
    for d in lister():
        if d["id"] == doc_id:
            return d
    return None


def texte_de(doc_id):
    try:
        return _chemin_texte(doc_id).read_text(encoding="utf-8")
    except Exception:
        return ""


def _extrait(texte, mots, largeur=70):
    """Court passage autour du premier mot trouvé."""
    plat = re.sub(r"\s+", " ", texte)
    norm = normaliser(plat)
    for m in mots:
        i = norm.find(m)
        if i >= 0 and len(norm) == len(plat):  # même longueur : les indices correspondent
            a, b = max(0, i - largeur // 2), min(len(plat), i + largeur)
            return ("…" if a else "") + plat[a:b].strip() + ("…" if b < len(plat) else "")
    return plat[:largeur * 2].strip()


def rechercher(requete):
    """Documents contenant tous les mots de la requête. Retourne [(document, extrait, score)]."""
    mots = [m for m in normaliser(requete).split() if m]
    docs = lister()
    if not mots:
        return [(d, "", 0) for d in docs]
    res = []
    for d in docs:
        texte = texte_de(d["id"])
        corps = normaliser(d["titre"] + " " + texte)
        if all(m in corps for m in mots):
            score = sum(corps.count(m) for m in mots) + (5 * sum(m in normaliser(d["titre"]) for m in mots))
            res.append((d, _extrait(texte, mots) if texte else "(pas de texte lu : titre seulement)", score))
    res.sort(key=lambda t: t[0]["date"], reverse=True)   # récents d'abord...
    res.sort(key=lambda t: t[2], reverse=True)           # ...puis les plus pertinents (tri stable)
    return res


def renommer(doc_id, titre):
    docs = _lire()
    for d in docs:
        if d["id"] == doc_id:
            d["titre"] = titre.strip() or d["titre"]
    return _ecrire(docs)


def supprimer(doc_id, supprimer_fichier=False):
    docs = _lire()
    cible = next((d for d in docs if d["id"] == doc_id), None)
    if cible is None:
        return False
    if supprimer_fichier:
        try:
            os.remove(cible.get("fichier", ""))
        except Exception:
            pass
    try:
        _chemin_texte(doc_id).unlink()
    except Exception:
        pass
    return _ecrire([d for d in docs if d["id"] != doc_id])
