"""Paramètres persistants de KoraStudio (écosystème OmniMath).

Le fichier JSON est stocké dans un dossier toujours inscriptible
(user_data_dir sur Android) : un chemin relatif échoue sur téléphone.
"""
import json
import os
from pathlib import Path

OMNIMATH_META = {
    "app_name": "KoraStudio",
    "version": "1.13.45",
    "suite_name": "OmniMath",
    "developer_account": "fazad-colab",
    "developer_name": "Fazad Nassur",
    "domain": "Omnimath.dev",
    "sibling_app": "Math Quiz Comores — Arène des Maths",
    "offline_mode": True,
}

PARAMETRES_DEFAUT = {
    # Identité
    "developpeur": "Fazad Nassur",
    "compte_dev": "fazad-colab",
    "editeur": "OmniMath",
    "domaine": "Omnimath.dev",
    "application_liee": "Math Quiz Comores — Arène des Maths",

    # Stockage
    "mode_hors_connexion": True,
    "dossier_export": "/storage/emulated/0/Download",
    "architecture_cible": "arm64-v8a",
    "nettoyage_fichiers_temp": True,

    # Interface
    "theme_sombre": True,
    "afficher_art_fond": True,
    "afficher_logo": True,
    "opacite_art_fond": 1.0,
    "afficher_astuces": True,
    "fond_app_mode": "image",          # "image" ou "couleur"
    "fond_app_couleur": "#2A1450",

    # Comportement
    "reparation_auto_images": True,
    "ecraser_original_par_defaut": False,
    "format_image_defaut": "PNG",
    "format_audio_defaut": "WAV",
    "format_video_defaut": "MP4",
    "qualite_defaut": 90,
    "fond_visible_v2": True,
    "mise_a_jour_auto": True,
    "derniere_verif_maj": 0.0,
}

FORMATS_IMAGE_VALIDES = ("PNG", "JPG", "JPEG", "WEBP", "BMP", "TIFF", "GIF", "ICO")


def dossier_donnees():
    """Dossier inscriptible : user_data_dir (Android) sinon dossier courant."""
    try:
        from kivy.app import App
        app = App.get_running_app()
        if app is not None and app.user_data_dir:
            d = Path(app.user_data_dir)
            d.mkdir(parents=True, exist_ok=True)
            return d
    except Exception:
        pass
    d = Path(os.environ.get("OMNIMATH_DATA", ".")).resolve()
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    return d


def chemin_parametres():
    return dossier_donnees() / "omnimath_settings.json"


def _nettoyer(data):
    """Valide les types : un JSON modifié à la main ne doit jamais faire planter l'app."""
    propre = PARAMETRES_DEFAUT.copy()
    for cle, defaut in PARAMETRES_DEFAUT.items():
        if cle not in data:
            continue
        val = data[cle]
        if isinstance(defaut, bool):
            propre[cle] = bool(val)
        elif isinstance(defaut, float):
            try:
                propre[cle] = float(val)
            except (TypeError, ValueError):
                pass
        elif isinstance(defaut, int):
            try:
                propre[cle] = int(val)
            except (TypeError, ValueError):
                pass
        elif isinstance(defaut, str) and isinstance(val, str):
            propre[cle] = val
    propre["opacite_art_fond"] = max(0.0, min(1.0, propre["opacite_art_fond"]))
    propre["qualite_defaut"] = max(10, min(100, propre["qualite_defaut"]))
    return propre


def charger_parametres_app():
    data = {}
    p = chemin_parametres()
    if p.exists():
        try:
            loaded = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            pass
    # Migration douce : les anciennes versions gardent tous leurs réglages,
    # seul le fond devient plus visible une fois.
    if data and not data.get("fond_visible_v2"):
        data["opacite_art_fond"] = 1.0
        data["fond_visible_v2"] = True
    return _nettoyer(data)


def sauvegarder_parametres_app(params):
    try:
        chemin_parametres().write_text(
            json.dumps(_nettoyer(params), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return True
    except Exception:
        return False
