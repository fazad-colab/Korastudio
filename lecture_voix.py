"""Lecture à voix haute d'un document scanné avec la voix d'Android (hors ligne si la voix est installée).

Les symboles mathématiques sont dits en toutes lettres : « x² ≤ π » devient « x au carré inférieur ou
égal à pi ». Utile pour réviser en écoutant et pour l'accessibilité.
"""
import re
import uuid

_LECTEUR = {"tts": None, "pret": False, "ecoute": None, "langue": None}

_MOTS = (
    ("√", " racine de "), ("∑", " somme de "), ("∫", " intégrale de "), ("∞", " l'infini "),
    ("≤", " inférieur ou égal à "), ("≥", " supérieur ou égal à "), ("≠", " différent de "),
    ("≈", " environ égal à "), ("±", " plus ou moins "), ("×", " fois "), ("÷", " divisé par "),
    ("→", " tend vers "), ("⇒", " implique "), ("⇔", " équivaut à "), ("∈", " appartient à "),
    ("∪", " union "), ("∩", " inter "), ("π", " pi "), ("α", " alpha "), ("β", " bêta "),
    ("θ", " thêta "), ("Δ", " delta "), ("λ", " lambda "), ("μ", " mu "), ("σ", " sigma "),
    ("ω", " oméga "), ("½", " un demi "), ("°", " degrés "), ("²", " au carré "), ("³", " au cube "),
    ("=", " égale "), ("+", " plus "), ("<", " inférieur à "), (">", " supérieur à "),
)


def texte_pour_voix(texte):
    """Texte prononçable : symboles en mots, tirets de mise en page et lignes vides nettoyés."""
    t = str(texte or "")
    for sym, mot in _MOTS:
        t = t.replace(sym, mot)
    t = re.sub(r"[_|~#*]+", " ", t)
    return re.sub(r"[ \t]+", " ", t).strip()


def decouper(texte, maxi=3500):
    """Morceaux de moins de maxi caractères, coupés en fin de phrase (limite de la voix Android)."""
    morceaux, courant = [], ""
    for phrase in re.split(r"(?<=[.!?:;\n])\s+", texte):
        if len(courant) + len(phrase) + 1 > maxi and courant:
            morceaux.append(courant)
            courant = ""
        while len(phrase) > maxi:
            morceaux.append(phrase[:maxi])
            phrase = phrase[maxi:]
        courant = (courant + " " + phrase).strip()
    if courant:
        morceaux.append(courant)
    return morceaux


def disponible():
    try:
        from jnius import autoclass  # type: ignore
        autoclass("android.speech.tts.TextToSpeech")
        return True
    except Exception:
        return False


def _creer(rappel_pret):
    """Crée le moteur vocal (à appeler depuis le thread principal)."""
    from jnius import PythonJavaClass, autoclass, java_method  # type: ignore

    class _Init(PythonJavaClass):
        __javainterfaces__ = ["android/speech/tts/TextToSpeech$OnInitListener"]
        __javacontext__ = "app"

        def __init__(self, rappel):
            super().__init__()
            self.rappel = rappel

        @java_method("(I)V")
        def onInit(self, statut):
            self.rappel(int(statut) == 0)

    TextToSpeech = autoclass("android.speech.tts.TextToSpeech")
    act = autoclass("org.kivy.android.PythonActivity").mActivity
    _LECTEUR["ecoute"] = _Init(rappel_pret)  # gardé en mémoire : sinon Java perd le rappel
    return TextToSpeech(act, _LECTEUR["ecoute"])


def _dire(tts, morceaux, vitesse):
    from jnius import autoclass, cast  # type: ignore
    String = autoclass("java.lang.String")
    tts.setSpeechRate(float(vitesse))
    for i, m in enumerate(morceaux):
        texte = cast("java.lang.CharSequence", String(m))
        # 0 = on remplace ce qui se lit, 1 = on met à la suite
        tts.speak(texte, 0 if i == 0 else 1, None, f"ks_{uuid.uuid4().hex[:6]}")


def lire(texte, vitesse=0.95, rappel=None):
    """Lit le texte. rappel(ok, message) est appelé quand la lecture démarre ou échoue.

    À appeler depuis le thread principal (bouton). Retourne (ok, message).
    """
    morceaux = decouper(texte_pour_voix(texte))
    if not morceaux:
        return False, "Ce document ne contient pas de texte lu : choisissez un autre document."
    if not disponible():
        return False, "La lecture à voix haute fonctionne sur le téléphone Android."

    def demarrer(ok):
        tts = _LECTEUR["tts"]
        if not ok or tts is None:
            msg = "La voix d'Android n'a pas démarré (installez « Synthèse vocale Google » dans les paramètres)."
            if rappel:
                rappel(False, msg)
            return
        try:
            from jnius import autoclass  # type: ignore
            Locale = autoclass("java.util.Locale")
            code = tts.setLanguage(Locale("fr", "FR"))
            if int(code) < 0:  # -1 données absentes, -2 langue non gérée
                if rappel:
                    rappel(False, "Voix française absente : installez-la dans Paramètres > Synthèse vocale.")
                return
            _LECTEUR["pret"] = True
            _dire(tts, morceaux, vitesse)
            if rappel:
                rappel(True, "Lecture en cours.")
        except Exception as e:
            if rappel:
                rappel(False, f"Lecture impossible : {e}")

    try:
        if _LECTEUR["tts"] is not None and _LECTEUR["pret"]:
            _dire(_LECTEUR["tts"], morceaux, vitesse)
            return True, "Lecture en cours."
        arreter(liberer=True)
        _LECTEUR["tts"] = _creer(demarrer)
        return True, "Préparation de la voix…"
    except Exception as e:
        return False, f"Lecture impossible : {e}"


def arreter(liberer=False):
    tts = _LECTEUR.get("tts")
    if tts is None:
        return
    try:
        tts.stop()
        if liberer:
            tts.shutdown()
    except Exception:
        pass
    if liberer:
        _LECTEUR.update(tts=None, pret=False, ecoute=None)
