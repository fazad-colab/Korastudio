"""Cœur du lecteur de musique de KoraStudio : file d'attente, morceau suivant / précédent et modes de boucle.

Sans aucune dépendance graphique ni Android : le même code tourne
  • dans le SERVICE Android (lecture en arrière-plan, notification),
  • dans l'application elle-même sur les appareils sans service (Pydroid, ordinateur).

Modes de boucle : « aucune » (la file se joue une fois), « une » (le morceau en cours se répète),
« liste » (toute la file recommence : plusieurs morceaux choisis, ou tous).
"""
import os
import time

MODES = ("aucune", "une", "liste")
LIBELLES_MODE = {"aucune": "Pas de boucle", "une": "Boucle : ce morceau", "liste": "Boucle : toute la file"}


class Moteur:
    """Interface d'un lecteur audio réel (MediaPlayer d'Android, lecteur de Kivy...)."""

    def ouvrir(self, chemin):            # lève une exception si le fichier est illisible
        raise NotImplementedError

    def lire(self): ...
    def pause(self): ...
    def aller_a(self, sec): ...
    def position(self): return 0.0
    def duree(self): return 0.0
    def termine(self): return False      # vrai quand le morceau est arrivé au bout
    def liberer(self): ...


class Coeur:
    def __init__(self, fabrique_moteur, apres_changement=None):
        self._fabrique = fabrique_moteur
        self._apres = apres_changement or (lambda: None)
        self.liste = []
        self.index = 0
        self.mode = "aucune"
        self.en_lecture = False
        self.erreur = ""
        self._moteur = None
        self._ouvert = None
        self._pos_pause = 0.0
        self.rev = 0                      # augmente quand la file change (pour ne la renvoyer que si besoin)
        self.aleatoire = False
        self._ordre_origine = []
        self.arret_a = 0.0                # minuterie de mise en sommeil : heure d'arrêt (0 = aucune)

    # ------------------------------------------------------------ état
    @property
    def chemin(self):
        return self.liste[self.index] if self.liste else None

    @property
    def titre(self):
        return os.path.splitext(os.path.basename(self.chemin))[0] if self.chemin else ""

    def duree(self):
        return float(self._moteur.duree()) if self._moteur else 0.0

    def position(self):
        if not self._moteur:
            return 0.0
        return float(self._moteur.position()) if self.en_lecture else self._pos_pause

    def etat(self):
        return {"chemin": self.chemin or "", "titre": self.titre, "index": self.index, "total": len(self.liste),
                "mode": self.mode, "lecture": self.en_lecture, "position": round(self.position(), 2),
                "duree": round(self.duree(), 2), "erreur": self.erreur, "heure": time.time(), "rev": self.rev,
                "aleatoire": self.aleatoire, "arret_dans": max(0, int(self.arret_a - time.time())) if self.arret_a else 0}

    def etat_complet(self):
        return dict(self.etat(), liste=list(self.liste))

    def _changement(self):
        try:
            self._apres()
        except Exception:
            pass

    # ------------------------------------------------------------ commandes
    def charger(self, liste, index=0, lire=True):
        """Remplace la file. Si le morceau demandé est déjà en cours, la lecture n'est pas interrompue."""
        liste = [str(c) for c in liste if c]
        if not liste:
            self.arreter()
            return
        index = max(0, min(int(index), len(liste) - 1))
        meme = (self.chemin == liste[index] and self._ouvert == liste[index] and not self.erreur)
        self.liste, self.index = liste, index
        self._ordre_origine = list(liste)
        if self.aleatoire:
            self._melanger_en_gardant_courant()
        self.rev += 1
        if meme:
            if lire and not self.en_lecture:
                self.lire()
            else:
                self._changement()
            return
        self._ouvrir_courant(lire)

    # ------------------------------------------------------------ aléatoire et minuterie
    def _melanger_en_gardant_courant(self):
        import random
        courant = self.liste[self.index] if self.liste else None
        autres = [x for x in self.liste if x != courant]
        random.shuffle(autres)
        self.liste = ([courant] if courant else []) + autres
        self.index = 0

    def regler_aleatoire(self, oui):
        oui = bool(oui)
        if oui == self.aleatoire:
            return
        self.aleatoire = oui
        if self.liste:
            if oui:
                self._ordre_origine = list(self.liste)
                self._melanger_en_gardant_courant()
            else:
                courant = self.chemin
                restants = [x for x in self.liste if x not in self._ordre_origine]
                self.liste = [x for x in self._ordre_origine if x in self.liste] + restants
                self.index = self.liste.index(courant) if courant in self.liste else 0
            self.rev += 1
        self._changement()

    def basculer_aleatoire(self):
        self.regler_aleatoire(not self.aleatoire)

    def regler_minuterie(self, minutes):
        """Arrête la musique dans N minutes (0 : annule)."""
        minutes = float(minutes or 0)
        self.arret_a = time.time() + minutes * 60 if minutes > 0 else 0.0
        self._changement()

    def ajouter(self, chemins):
        """Ajoute des morceaux à la fin de la file (sans doublon exact consécutif)."""
        for c in chemins:
            if c and (not self.liste or self.liste[-1] != str(c)):
                self.liste.append(str(c))
        self.rev += 1
        if self.liste and self._moteur is None and not self.erreur:
            self._ouvrir_courant(False)
        else:
            self._changement()

    def vider_file(self):
        """Garde seulement le morceau en cours."""
        if self.liste:
            self.liste, self.index = [self.chemin], 0
        self.rev += 1
        self._changement()

    def _ouvrir_courant(self, lire):
        self._liberer_moteur()
        self.erreur, self._pos_pause = "", 0.0
        chemin = self.chemin
        try:
            self._moteur = self._fabrique()
            self._moteur.ouvrir(chemin)
            self._ouvert = chemin
        except Exception as e:
            self._moteur, self._ouvert, self.en_lecture = None, None, False
            self.erreur = f"Illisible : {os.path.basename(chemin)} ({str(e)[:60]})"
            self._changement()
            return
        self.en_lecture = False
        if lire:
            self.lire()
        else:
            self._changement()

    def lire(self):
        if self._moteur is None and self.chemin:
            self._ouvrir_courant(True)
            return
        if self._moteur is None:
            return
        self._moteur.lire()
        if self._pos_pause:
            self._moteur.aller_a(self._pos_pause)
        self.en_lecture = True
        self._changement()

    def pause(self):
        if self._moteur and self.en_lecture:
            self._pos_pause = float(self._moteur.position())
            self._moteur.pause()
        self.en_lecture = False
        self._changement()

    def basculer(self):
        self.pause() if self.en_lecture else self.lire()

    def aller_a(self, sec):
        if self._moteur:
            self._pos_pause = max(0.0, float(sec))
            self._moteur.aller_a(self._pos_pause)
            self._changement()

    def suivant(self, auto=False):
        """auto=True : fin naturelle du morceau (les modes de boucle s'appliquent). Sinon : bouton « suivant »."""
        if not self.liste:
            return
        if auto and self.mode == "une":
            self._recommencer()
            return
        if self.index < len(self.liste) - 1:
            self.index += 1
            self._ouvrir_courant(True)
            return
        if self.mode == "liste" or not auto:       # dernier morceau : on revient au premier
            self.index = 0
            if len(self.liste) == 1:
                self._recommencer()
            else:
                self._ouvrir_courant(True)
            return
        self._terminer_file()                      # fin de la file, sans boucle

    def _recommencer(self):
        self._pos_pause = 0.0
        if self._moteur is None:
            self._ouvrir_courant(True)
            return
        self._moteur.aller_a(0)
        self._moteur.lire()
        self.en_lecture = True
        self._changement()

    def _terminer_file(self):
        self.en_lecture, self._pos_pause = False, 0.0
        if self._moteur:
            self._moteur.pause()
            self._moteur.aller_a(0)
        self._changement()

    def precedent(self):
        if not self.liste:
            return
        if self.position() > 3.0:                # comme partout : si le morceau a démarré, on le reprend au début
            self.aller_a(0)
            return
        self.index = (self.index - 1) % len(self.liste)
        self._ouvrir_courant(True)

    def regler_mode(self, mode):
        if mode in MODES:
            self.mode = mode
            self._changement()

    def cycler_mode(self):
        self.regler_mode(MODES[(MODES.index(self.mode) + 1) % len(MODES)])

    def arreter(self):
        self._liberer_moteur()
        self.liste, self.index, self.en_lecture, self.erreur, self._pos_pause = [], 0, False, "", 0.0
        self.rev += 1
        self._changement()

    def _liberer_moteur(self):
        if self._moteur:
            try:
                self._moteur.liberer()
            except Exception:
                pass
        self._moteur, self._ouvert = None, None

    # ------------------------------------------------------------ à appeler régulièrement (≈ 4 fois par seconde)
    def tic(self):
        if self.arret_a and time.time() >= self.arret_a:      # minuterie de mise en sommeil écoulée
            self.arret_a = 0.0
            self.pause()
        if self._moteur and self.en_lecture:
            try:
                fini = self._moteur.termine()
            except Exception:
                fini = False
            if fini:
                self.suivant(auto=True)

    def fermer(self):
        self._liberer_moteur()
