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


def _types_des_methodes(nom_classe):
    """Noms des classes de l'application (Google/ML Kit) utilisées dans les méthodes de nom_classe.

    pyjnius vérifie le type de chaque argument avec FindClass ; dans un thread Python, cette recherche
    échoue pour les classes qui ne sont pas encore en mémoire (« Unable to found the class for ... »).
    On les charge donc toutes depuis le thread principal en lisant les signatures par réflexion.
    """
    from jnius import autoclass  # type: ignore
    activite = autoclass("org.kivy.android.PythonActivity").mActivity
    cls = activite.getClassLoader().loadClass(nom_classe)
    trouves = set()
    for m in list(cls.getMethods()) + list(cls.getDeclaredMethods()):
        types = [m.getReturnType()] + list(m.getParameterTypes())
        for t in types:
            while t is not None and t.isArray():
                t = t.getComponentType()
            if t is None or t.isPrimitive():
                continue
            n = str(t.getName())
            if n.startswith(("com.google.mlkit.", "com.google.android.gms.")):
                trouves.add(n)
    return trouves


_PRECHARGE = {}


def precharger_classes_java():
    """À appeler UNE fois depuis le thread principal. Retourne (chargées, manquantes)."""
    import threading
    principal = threading.current_thread() is threading.main_thread()
    if "resultat" in _PRECHARGE:  # déjà fait depuis le thread principal : inutile de recommencer
        return _PRECHARGE["resultat"]
    if not principal:  # dans un thread, le chargement ne servirait à rien (voir plus haut)
        return 0, []
    try:
        from jnius import autoclass  # type: ignore
    except Exception:
        return 0, []
    ok, manque, vus = 0, [], set()

    def charger(nom):
        nonlocal ok
        if nom in vus:
            return False
        vus.add(nom)
        try:
            autoclass(nom)
            ok += 1
            return True
        except Exception:
            manque.append(nom)
            return False

    for nom in CLASSES_JAVA:
        charger(nom)
    # 2e passe : types des paramètres et retours des classes ML Kit / Google Tasks (2 niveaux, plafonné)
    niveau = [n for n in CLASSES_JAVA if n.startswith(("com.google.mlkit.", "com.google.android.gms."))]
    for _ in range(2):
        suivant = []
        for nom in niveau:
            try:
                nouveaux = _types_des_methodes(nom)
            except Exception:
                continue
            for n in sorted(nouveaux):
                if len(vus) < 150 and charger(n):
                    suivant.append(n)
        niveau = suivant
    _PRECHARGE["resultat"] = (ok, manque)
    return ok, manque
