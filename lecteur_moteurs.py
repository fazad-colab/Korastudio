"""Moteurs de lecture audio concrets pour lecteur_core.Coeur."""
from lecteur_core import Moteur


class MoteurMediaPlayer(Moteur):
    """MediaPlayer d'Android (décodage matériel, formats du téléphone). contexte() -> Context Android ou None."""

    def __init__(self, contexte=lambda: None):
        self._contexte = contexte
        self.mp, self._fini, self._lance, self._ecouteur = None, False, False, None

    def ouvrir(self, chemin):
        from jnius import PythonJavaClass, autoclass, java_method  # type: ignore
        parent = self

        class _Fin(PythonJavaClass):
            __javainterfaces__ = ["android/media/MediaPlayer$OnCompletionListener"]

            @java_method("(Landroid/media/MediaPlayer;)V")
            def onCompletion(self, mp):
                parent._fini = True

        self._fini = self._lance = False
        mp = autoclass("android.media.MediaPlayer")()
        mp.setDataSource(str(chemin))
        mp.prepare()
        try:                       # processeur éveillé écran éteint (permission WAKE_LOCK)
            ctx = self._contexte()
            if ctx is not None:
                mp.setWakeMode(ctx, 1)
        except Exception:
            pass
        self._ecouteur = _Fin()    # garder une référence, sinon le ramasse-miettes le supprime
        mp.setOnCompletionListener(self._ecouteur)
        self.mp = mp

    def lire(self):
        self._fini, self._lance = False, True
        self.mp.start()

    def pause(self):
        self.mp.pause()

    def aller_a(self, sec):
        self.mp.seekTo(int(sec * 1000))

    def position(self):
        return self.mp.getCurrentPosition() / 1000.0 if self.mp else 0.0

    def duree(self):
        return self.mp.getDuration() / 1000.0 if self.mp else 0.0

    def termine(self):
        if self._fini:
            self._fini = False
            return True
        return False

    def liberer(self):
        mp, self.mp = self.mp, None
        if mp is not None:
            try:
                mp.setOnCompletionListener(None)
                mp.stop()
            except Exception:
                pass
            try:
                mp.release()
            except Exception:
                pass


class MoteurKivy(Moteur):
    """Lecteur de Kivy (SDL) : Pydroid, ordinateur."""

    def __init__(self):
        self.son, self._fini, self._pause_manuelle = None, False, False

    def ouvrir(self, chemin):
        from kivy.core.audio import SoundLoader
        son = SoundLoader.load(str(chemin))
        if son is None:
            raise OSError("format non pris en charge")
        son.bind(on_stop=self._sur_arret)
        self.son, self._fini = son, False

    def _sur_arret(self, *_):
        if not self._pause_manuelle:
            self._fini = True

    def lire(self):
        self._fini, self._pause_manuelle = False, False
        self.son.play()

    def pause(self):
        self._pause_manuelle = True
        self.son.stop()

    def aller_a(self, sec):
        try:
            self.son.seek(sec)
        except Exception:
            pass

    def position(self):
        try:
            return float(self.son.get_pos())
        except Exception:
            return 0.0

    def duree(self):
        try:
            return float(self.son.length)
        except Exception:
            return 0.0

    def termine(self):
        if self._fini:
            self._fini = False
            return True
        return False

    def liberer(self):
        son, self.son = self.son, None
        if son is not None:
            try:
                self._pause_manuelle = True
                son.unbind(on_stop=self._sur_arret)
                son.stop()
                son.unload()
            except Exception:
                pass
