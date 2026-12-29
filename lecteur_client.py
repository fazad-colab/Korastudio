"""Lecteur de musique vu par l'interface (LECTEUR est l'objet unique à utiliser).

• Sur Android : l'application pilote le service « lecteur » (service_lecteur.py) qui joue la musique, affiche la
  notification et continue en arrière-plan. L'état revient par messages internes.
• Ailleurs (Pydroid, ordinateur) ou si le service est absent : même file d'attente et mêmes modes de boucle,
  joués dans l'application elle-même (sans notification).
"""
import json
import os
import time
import uuid

from kivy.clock import Clock

from lecteur_core import MODES, Coeur

ETAT_VIDE = {"chemin": "", "titre": "", "index": 0, "total": 0, "mode": "aucune", "lecture": False,
             "position": 0.0, "duree": 0.0, "erreur": "", "heure": 0.0, "aleatoire": False, "arret_dans": 0}


def _est_android():
    return "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ


class LecteurClient:
    def __init__(self):
        self._ecouteurs = []
        self._etat = dict(ETAT_VIDE)
        self._recu = 0.0
        self._mode = None            # "service" ou "local"
        self._pkg = ""
        self._activite = None
        self._recepteur = None
        self._coeur = None
        self._liste = []
        self._dernier_note = ""

    # ------------------------------------------------------------ démarrage
    def demarrer(self):
        """À appeler une fois au lancement : retrouve une lecture déjà en cours dans le service."""
        if self._mode:
            return
        if _est_android() and self._init_service():
            self._mode = "service"
            self._diffuser("etat")
        else:
            self._mode = "local"
            self._init_local()

    def _init_service(self):
        try:
            from android.broadcast import BroadcastReceiver  # type: ignore
            from jnius import autoclass  # type: ignore
            self._activite = autoclass("org.kivy.android.PythonActivity").mActivity
            self._pkg = str(self._activite.getPackageName())
            autoclass(self._pkg + ".ServiceLecteur")           # absent si l'APK n'a pas le service
            self._recepteur = BroadcastReceiver(self._sur_message, actions=[self._pkg + ".LECTEUR_ETAT"])
            self._recepteur.start()
            return True
        except Exception:
            return False

    def _init_local(self):
        from lecteur_moteurs import MoteurKivy, MoteurMediaPlayer
        if _est_android():
            def fabrique():
                return MoteurMediaPlayer(lambda: self._contexte_local())
        else:
            fabrique = MoteurKivy
        self._coeur = Coeur(fabrique, self._sur_changement_local)
        Clock.schedule_interval(self._tic_local, 0.25)

    def _contexte_local(self):
        try:
            from jnius import autoclass  # type: ignore
            return autoclass("org.kivy.android.PythonActivity").mActivity
        except Exception:
            return None

    def _tic_local(self, _dt):
        self._coeur.tic()
        self._maj_depuis_coeur()

    def _sur_changement_local(self):
        self._maj_depuis_coeur()
        self._notifier()

    def _maj_depuis_coeur(self):
        self._etat = self._coeur.etat()
        self._liste = self._coeur.liste
        self._recu = time.time()

    # ------------------------------------------------------------ messages du service
    def _sur_message(self, contexte, intent):
        try:
            texte = str(intent.getStringExtra("etat") or "")
        except Exception:
            return
        Clock.schedule_once(lambda _dt, t=texte: self._appliquer(t))

    def _appliquer(self, texte):
        try:
            d = json.loads(texte)
        except Exception:
            return
        if d.get("fin"):
            d = dict(ETAT_VIDE)
            self._liste = []
        if "liste" in d:
            self._liste = list(d.pop("liste"))
        self._etat, self._recu = {**ETAT_VIDE, **d}, time.time()
        self._notifier()

    def vivant(self):
        return (time.time() - self._recu) < 6.0

    # ------------------------------------------------------------ écoute
    def ecouter(self, fonction):
        if fonction not in self._ecouteurs:
            self._ecouteurs.append(fonction)

    def retirer(self, fonction):
        if fonction in self._ecouteurs:
            self._ecouteurs.remove(fonction)

    def _noter_historique(self):
        """Mémorise les morceaux lus (onglet « Lu récemment »)."""
        if self._etat["lecture"] and self._etat["chemin"] and self._etat["chemin"] != self._dernier_note:
            self._dernier_note = self._etat["chemin"]
            try:
                import favoris
                favoris.noter_lu(self._dernier_note)
            except Exception:
                pass

    def _notifier(self):
        self._noter_historique()
        for f in list(self._ecouteurs):
            try:
                f()
            except Exception:
                pass

    # ------------------------------------------------------------ envoi de commandes (service)
    def _diffuser(self, cmd, val="", seq=""):
        from jnius import autoclass  # type: ignore
        Intent = autoclass("android.content.Intent")
        i = Intent(self._pkg + ".LECTEUR_CMD")
        i.setPackage(self._pkg)
        i.putExtra("cmd", cmd)
        i.putExtra("val", val)
        i.putExtra("seq", seq)
        self._activite.sendBroadcast(i)

    def _commande(self, cmd, val=""):
        if self._mode is None:
            self.demarrer()
        if self._mode != "service":
            return False
        seq = uuid.uuid4().hex[:8]
        try:
            if not self.vivant():                                  # service arrêté : on le démarre avec la commande
                from jnius import autoclass  # type: ignore
                autoclass(self._pkg + ".ServiceLecteur").start(self._activite, f"{cmd}|{seq}|{val}")
            self._diffuser(cmd, val, seq)
            return True
        except Exception:
            self._passer_en_local()                                # le service ne démarre pas : lecture dans l'application
            return False

    def _passer_en_local(self):
        try:
            if self._recepteur:
                self._recepteur.stop()
        except Exception:
            pass
        self._mode = "local"
        self._init_local()

    # ------------------------------------------------------------ API
    @property
    def actif(self):
        return self._etat["total"] > 0

    liste = property(lambda s: list(s._liste))
    chemin = property(lambda s: s._etat["chemin"])
    titre = property(lambda s: s._etat["titre"])
    index = property(lambda s: s._etat["index"])
    total = property(lambda s: s._etat["total"])
    mode = property(lambda s: s._etat["mode"])
    en_lecture = property(lambda s: bool(s._etat["lecture"]))
    erreur = property(lambda s: s._etat["erreur"])
    aleatoire = property(lambda s: bool(s._etat.get("aleatoire")))
    arret_dans = property(lambda s: int(s._etat.get("arret_dans", 0)))

    def duree(self):
        return float(self._etat["duree"])

    def position(self):
        p = float(self._etat["position"])
        if self._mode == "service" and self._etat["lecture"]:
            p += max(0.0, time.time() - self._recu)                # entre deux messages du service
        d = self.duree()
        return min(p, d) if d else p

    def _optimiste(self, **changements):
        self._etat = {**self._etat, **changements}
        self._recu = time.time()
        self._notifier()

    def charger(self, liste, index=0, lire=True):
        liste = [str(c) for c in liste if c]
        if not liste:
            return
        index = max(0, min(int(index), len(liste) - 1))
        if self._mode is None:
            self.demarrer()
        if self._mode == "local":
            self._coeur.charger(liste, index, lire)
            return
        self._liste = list(liste)
        self._optimiste(chemin=liste[index], titre=os.path.splitext(os.path.basename(liste[index]))[0],
                        index=index, total=len(liste), lecture=bool(lire), position=0.0, erreur="")
        if not self._commande("charger", json.dumps({"liste": liste, "index": index, "lire": bool(lire)})):
            if self._mode == "local":
                self._coeur.charger(liste, index, lire)

    def _deleguer(self, nom, *args, cmd=None, val="", optimiste=None):
        if self._mode is None:
            self.demarrer()
        if self._mode == "local":
            getattr(self._coeur, nom)(*args)
            return
        if optimiste:
            self._optimiste(**optimiste)
        if not self._commande(cmd or nom, val) and self._mode == "local":
            getattr(self._coeur, nom)(*args)

    def ajouter(self, chemins):
        chemins = [str(c) for c in chemins if c]
        if chemins:
            self._deleguer("ajouter", chemins, cmd="ajouter", val=json.dumps(chemins))

    def vider_file(self):
        self._deleguer("vider_file", cmd="vider")

    def lire(self):
        self._deleguer("lire", optimiste={"lecture": True})

    def pause(self):
        self._deleguer("pause", optimiste={"lecture": False})

    def basculer(self):
        self.pause() if self.en_lecture else self.lire()

    def suivant(self):
        self._deleguer("suivant")

    def precedent(self):
        self._deleguer("precedent")

    def regler_mode(self, mode):
        if mode in MODES:
            self._deleguer("regler_mode", mode, cmd="mode", val=mode, optimiste={"mode": mode})

    def cycler_mode(self):
        self.regler_mode(MODES[(MODES.index(self.mode) + 1) % len(MODES)])

    def basculer_aleatoire(self):
        self._deleguer("basculer_aleatoire", cmd="aleatoire", optimiste={"aleatoire": not self.aleatoire})

    def regler_minuterie(self, minutes):
        self._deleguer("regler_minuterie", minutes, cmd="minuterie", val=str(float(minutes)),
                       optimiste={"arret_dans": int(float(minutes) * 60)})

    def aller_a(self, sec):
        self._deleguer("aller_a", sec, cmd="aller", val=str(float(sec)), optimiste={"position": float(sec)})

    def arreter(self):
        if self._mode is None:
            return
        if self._mode == "local":
            self._coeur.arreter()
            return
        self._liste = []
        self._optimiste(**ETAT_VIDE)
        if self.vivant():
            self._commande("arreter")


LECTEUR = LecteurClient()
