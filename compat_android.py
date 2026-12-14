"""Réparations de compatibilité pour l'APK (à importer en tout premier).

1) fontTools (requis par fpdf2) embarque des modules compilés pour PC (x86_64) qui font planter
   l'import sur un téléphone arm64 : « bezierTools.so is for EM_X86_64 instead of EM_AARCH64 ».
   On supprime ces fichiers .so au démarrage : fontTools retombe sur ses versions Python pures.
2) Les anciens Pillow n'ont pas Image.Resampling / Image.Transform : voir moteur_korastudio.
"""
import importlib.util
import os
import sys


def reparer_fonttools():
    """Supprime les .so de fontTools d'une autre architecture. Retourne le nombre de fichiers retirés."""
    n = 0
    try:
        if "fontTools" in sys.modules:  # déjà importé : rien à faire
            return 0
        spec = importlib.util.find_spec("fontTools")
        if spec is None or not spec.submodule_search_locations:
            return 0
        for racine in list(spec.submodule_search_locations):
            for dossier, _sous, fichiers in os.walk(racine):
                for f in fichiers:
                    if f.endswith(".so"):
                        try:
                            os.remove(os.path.join(dossier, f))
                            n += 1
                        except Exception:
                            pass
    except Exception:
        pass
    return n


reparer_fonttools()
