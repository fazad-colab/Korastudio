"""Vérification de mise à jour SANS serveur : l'app lit un petit fichier version.json sur GitHub Pages.

Les anciennes versions n'en savent rien : elles ne lisent pas ce fichier, donc rien ne les perturbe.
Le fichier peut évoluer sans danger : les clés inconnues sont ignorées, les anciennes clés restent.

Exemple de version.json (à publier dans Omnimath.dev/korastudio/version.json) :
{
  "schema": 1,
  "version": "1.14.0",
  "version_min": "1.0.0",
  "obligatoire": false,
  "url": "https://fazad-colab.github.io/Omnimath.dev/",
  "notes": ["Mes documents : recherche dans vos scans", "Corrections d'affichage"]
}
"""
import json
import re
import ssl
import time
import urllib.request

URL_VERSION = "https://fazad-colab.github.io/Omnimath.dev/korastudio/version.json"
URL_VERSION_SERVEUR = "https://korastudio.pythonanywhere.com/api/version"
INTERVALLE_S = 12 * 3600  # pas plus d'une vérification toutes les 12 heures


def _tuple(v):
    nombres = [int(x) for x in re.findall(r"\d+", str(v))[:4]]
    return tuple(nombres + [0] * (4 - len(nombres)))


def plus_recente(distante, locale):
    return _tuple(distante) > _tuple(locale)


def _contexte_ssl():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def lire_distant(url=URL_VERSION, delai=8):
    """Contenu de version.json (dict) ou None (hors ligne, fichier absent, JSON invalide...)."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "KoraStudio-OmniMath"})
        with urllib.request.urlopen(req, timeout=delai, context=_contexte_ssl()) as r:
            data = json.loads(r.read(65536).decode("utf-8"))
        return data if isinstance(data, dict) and data.get("version") else None
    except Exception:
        return None


def verifier(version_locale, derniere_verif=0.0, forcer=False, url=URL_VERSION):
    """Retourne (info_ou_None, horodatage). info = {version, notes, url, obligatoire} si plus récent."""
    maintenant = time.time()
    if not forcer and maintenant - float(derniere_verif or 0) < INTERVALLE_S:
        return None, derniere_verif
    data = lire_distant(url)
    if data is None and url == URL_VERSION:
        data = lire_distant(URL_VERSION_SERVEUR)   # secours : serveur KoraStudio
    if data is None:
        return None, derniere_verif  # échec silencieux : on réessaiera plus tard
    info = None
    if plus_recente(data.get("version"), version_locale):
        notes = data.get("notes") or []
        info = {
            "version": str(data["version"]),
            "notes": [str(n) for n in notes][:6] if isinstance(notes, list) else [str(notes)],
            "url": str(data.get("url") or "https://fazad-colab.github.io/Omnimath.dev/"),
            # obligatoire seulement si le fichier l'exige ET que cette version est sous version_min
            "obligatoire": bool(data.get("obligatoire")) and plus_recente(data.get("version_min", "0"), version_locale),
        }
    return info, maintenant
