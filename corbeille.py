"""Corbeille générale de KoraStudio : rien n'est effacé tout de suite, tout peut être restauré.

Les fichiers sont déplacés (renommés, donc instantané même pour une vidéo de 200 Mo) dans un dossier caché
« .KoraStudio/corbeille » placé sur le MÊME volume que le fichier (mémoire interne ou carte SD) ; le fichier d'origine
disparaît réellement, puis le système (galerie, lecteur de musique...) est prévenu. Si Android refuse la suppression
de l'original, la copie est annulée et le fichier reste intact (message explicite).
Purge automatique après DUREE_JOURS jours.
"""
import errno
import json
import os
import shutil
import time
import uuid
from pathlib import Path

from parametres_omnimath import dossier_donnees

DUREE_JOURS = 30
PARTAGE = "/storage/emulated/0"            # mémoire interne partagée d'Android
NOM_DOSSIER = ".KoraStudio/corbeille"


# ------------------------------------------------------------------ emplacements
def _dossier_app():
    d = Path(dossier_donnees()) / "corbeille"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _dossier_pour(chemin):
    """Corbeille du volume qui contient ce fichier (créée si besoin) ; à défaut, celle de l'application."""
    chemin = str(chemin)
    racine = None
    if chemin.startswith(PARTAGE + "/"):
        racine = PARTAGE
    elif chemin.startswith("/storage/"):
        parts = chemin.split("/")
        if len(parts) > 4 and parts[2] not in ("emulated", "self"):
            racine = "/".join(parts[:3])          # carte SD : /storage/XXXX-XXXX
    if racine:
        d = Path(racine) / NOM_DOSSIER
        try:
            d.mkdir(parents=True, exist_ok=True)
            (d / ".nomedia").touch()               # la galerie ignore ce dossier
            (d.parent / ".nomedia").touch()
            return d
        except OSError:
            pass
    return _dossier_app()


def _toutes_les_corbeilles():
    dossiers = [_dossier_app()]
    candidats = [Path(PARTAGE) / NOM_DOSSIER]
    try:
        for v in Path("/storage").iterdir():
            if v.name not in ("emulated", "self"):
                candidats.append(v / NOM_DOSSIER)
    except OSError:
        pass
    for c in candidats:
        if c.is_dir():
            dossiers.append(c)
    return dossiers


def _index(d):
    return Path(d) / "index.json"


def _lire(d):
    try:
        data = json.loads(_index(d).read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _ecrire(d, liste):
    tmp = _index(d).with_suffix(".tmp")
    tmp.write_text(json.dumps(liste, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, _index(d))                      # écriture atomique


# ------------------------------------------------------------------ prévenir le système
def rafraichir_media(chemins):
    """Prévient la galerie / le lecteur de musique qu'un fichier a disparu ou est revenu (sinon il reste affiché)."""
    try:
        from jnius import autoclass  # type: ignore
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        autoclass("android.media.MediaScannerConnection").scanFile(act, [str(c) for c in chemins], None, None)
    except Exception:
        pass


# ------------------------------------------------------------------ mise à la corbeille
def _deplacer(src, dest):
    """Renomme ; sinon copie puis supprime l'original (et annule tout si l'original ne peut pas être supprimé)."""
    try:
        os.rename(src, dest)
        return
    except OSError as e:
        if e.errno not in (errno.EXDEV, errno.EPERM, errno.EACCES, errno.ENOENT) and not isinstance(e, PermissionError):
            raise
    shutil.copy2(src, dest)
    if os.path.getsize(dest) != os.path.getsize(src):
        os.remove(dest)
        raise OSError("copie incomplète")
    try:
        os.remove(src)
    except OSError:
        try:
            os.remove(dest)                          # on annule : le fichier d'origine reste intact
        except OSError:
            pass
        raise PermissionError("Android refuse de supprimer ce fichier : autorisez l'accès à tous les fichiers "
                              "(Fichiers > bandeau d'autorisation).")


def mettre(chemin):
    """Retourne (ok, message). ok=True seulement si le fichier d'origine a réellement disparu."""
    src = Path(chemin)
    if not src.is_file():
        return False, "Fichier introuvable."
    d = _dossier_pour(src)
    ident = uuid.uuid4().hex[:12]
    dest = d / f"{ident}__{src.name}"
    try:
        taille = src.stat().st_size
        _deplacer(str(src), str(dest))
    except Exception as e:
        return False, str(e) if isinstance(e, PermissionError) else f"Impossible de supprimer : {e}"
    if src.exists():                                 # contrôle final : l'original doit avoir disparu
        try:
            dest.unlink()
        except OSError:
            pass
        return False, "Le fichier est toujours là : Android a refusé la suppression."
    liste = _lire(d)
    liste.append({"id": ident, "nom": src.name, "origine": str(src), "date": time.time(), "taille": taille,
                  "fichier": dest.name, "dossier": str(d)})
    try:
        _ecrire(d, liste)
    except OSError:
        pass
    rafraichir_media([str(src)])
    return True, f"{src.name} déplacé dans la corbeille."


# ------------------------------------------------------------------ consultation
def lister():
    """Tous les éléments présents (plus récents d'abord). Les entrées dont le fichier a disparu sont retirées."""
    out = []
    for d in _toutes_les_corbeilles():
        liste, gardes = _lire(d), []
        for e in liste:
            e.setdefault("dossier", str(d))
            if (Path(e["dossier"]) / e.get("fichier", "")).is_file():
                gardes.append(e)
        if len(gardes) != len(liste):
            try:
                _ecrire(d, gardes)
            except OSError:
                pass
        out.extend(gardes)
    return sorted(out, key=lambda e: e["date"], reverse=True)


def chemin_dans_corbeille(entree):
    return str(Path(entree["dossier"]) / entree["fichier"])


def _trouver(ident):
    for d in _toutes_les_corbeilles():
        liste = _lire(d)
        e = next((x for x in liste if x["id"] == ident), None)
        if e:
            e.setdefault("dossier", str(d))
            return d, liste, e
    return None, None, None


def restaurer(ident):
    d, liste, e = _trouver(ident)
    if not e:
        return False, "Élément introuvable."
    src = Path(chemin_dans_corbeille(e))
    if not src.is_file():
        return False, "Le fichier n'existe plus."
    dest = Path(e["origine"])
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            dest = dest.with_name(f"{dest.stem}_restaure{dest.suffix}")
        _deplacer(str(src), str(dest))
    except Exception:
        try:
            alt = Path(dossier_donnees()) / "restaures"
            alt.mkdir(parents=True, exist_ok=True)
            dest = alt / e["nom"]
            _deplacer(str(src), str(dest))
        except Exception as e2:
            return False, f"Restauration impossible : {e2}"
    _ecrire(d, [x for x in liste if x["id"] != ident])
    rafraichir_media([str(dest)])
    return True, f"Restauré : {dest}"


def supprimer_definitivement(ident):
    d, liste, e = _trouver(ident)
    if not e:
        return False
    try:
        Path(chemin_dans_corbeille(e)).unlink()
    except FileNotFoundError:
        pass
    except Exception:
        return False
    _ecrire(d, [x for x in liste if x["id"] != ident])
    return True


def vider():
    n = 0
    for e in lister():
        if supprimer_definitivement(e["id"]):
            n += 1
    return n


def purger_anciens(jours=DUREE_JOURS):
    limite = time.time() - jours * 86400
    n = 0
    for e in lister():
        if e.get("date", time.time()) < limite and supprimer_definitivement(e["id"]):
            n += 1
    return n


def taille_totale():
    return sum(e.get("taille", 0) for e in lister())
