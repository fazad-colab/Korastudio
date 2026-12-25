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


# --------------------------------------------------------------------------- classes Java et threads
# Sur Android, les threads créés par Python (threading.Thread) ne voient PAS les classes de
# l'application (ML Kit, Google Tasks...) : « ClassNotFoundException: ...InputImage ». pyjnius garde
# en mémoire les classes déjà chargées : il suffit donc de les charger une fois depuis le thread
# principal, au démarrage. C'est ce que fait precharger_classes_java().
CLASSES_JAVA = (
    "org.kivy.android.PythonActivity",
    "com.google.android.gms.tasks.Task",
    "com.google.android.gms.tasks.Tasks",
    "com.google.mlkit.vision.common.InputImage",
    "com.google.mlkit.vision.text.TextRecognition",
    "com.google.mlkit.vision.text.TextRecognizer",
    "com.google.mlkit.vision.text.TextRecognizerOptionsInterface",  # paramètre de TextRecognition.getClient()
    "com.google.mlkit.vision.interfaces.Detector",
    "com.google.mlkit.vision.text.latin.TextRecognizerOptions",
    "com.google.mlkit.vision.text.Text",
    "com.google.mlkit.vision.text.Text$TextBlock",
    "com.google.mlkit.vision.text.Text$Line",
    "com.google.mlkit.vision.text.Text$Element",
    "android.graphics.BitmapFactory",
    "android.graphics.Rect",
    "android.speech.tts.TextToSpeech",
    "android.os.Build$VERSION",
)


_PRECHARGE = {}


def precharger_classes_java():
    """À appeler UNE fois depuis le thread principal. Retourne (chargées, manquantes)."""
    import threading
    if "resultat" in _PRECHARGE:
        return _PRECHARGE["resultat"]
    if threading.current_thread() is not threading.main_thread():
        return 0, []
    try:
        from jnius import autoclass  # type: ignore
    except Exception:
        return 0, []
    ok, manque = 0, []
    for nom in CLASSES_JAVA:
        try:
            autoclass(nom)
            ok += 1
        except Exception:
            manque.append(nom)
    _PRECHARGE["resultat"] = (ok, manque)
    return ok, manque
