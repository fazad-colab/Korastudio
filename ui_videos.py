"""Menu Vidéos : grille de vignettes par jour, durée, onglets Tout / Dossiers."""
import os
import struct
import threading

from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label

from ui_pro import BoutonPro, Texte

_DUREES = {}


def duree_mp4(chemin):
    """Durée en secondes d'un MP4/MOV/3GP, sans Java (utilisable hors du fil principal). None si inconnue."""
    try:
        with open(chemin, "rb") as f:
            fin = os.path.getsize(chemin)
            while f.tell() + 8 <= fin:
                debut = f.tell()
                taille, nom = struct.unpack(">I4s", f.read(8))
                entete = 8
                if taille == 1:
                    taille, entete = struct.unpack(">Q", f.read(8))[0], 16
                elif taille == 0:
                    taille = fin - debut
                if taille < entete:
                    return None
                if nom == b"moov":          # on entre dedans
                    fin = debut + taille
                    continue
                if nom == b"mvhd":
                    if f.read(4)[0] == 1:
                        f.read(16)
                        echelle, duree = struct.unpack(">IQ", f.read(12))
                    else:
                        f.read(8)
                        echelle, duree = struct.unpack(">II", f.read(8))
                    return duree / echelle if echelle else None
                f.seek(debut + taille)
    except (OSError, struct.error, IndexError):
        pass
    return None


def texte_duree(s):
    if s is None:
        return ""
    s = int(round(s))
    h, m, s = s // 3600, s % 3600 // 60, s % 60
    return "%d:%02d:%02d" % (h, m, s) if h else "%02d:%02d" % (m, s)


def _pastille_duree(tuile):
    """Durée en bas à droite de la vignette, sur fond sombre."""
    txt = Label(font_size="12sp", color=(1, 1, 1, 1), size_hint=(None, None))
    with txt.canvas.before:
        Color(0, 0, 0, 0.6)
        fond = Rectangle()

    def placer(*_):
        w = txt.texture_size[0] + dp(10) if txt.text else 0
        txt.size = (w, dp(18) if txt.text else 0)
        txt.pos = (tuile.right - w - dp(4), tuile.y + dp(4))
        fond.pos, fond.size = txt.pos, txt.size
    tuile.bind(pos=placer, size=placer)
    txt.bind(texture_size=placer)
    tuile.add_widget(txt)
    return txt


class VuesVideos:
    def _vue_video(self):
        from ui_bibliotheque import _Onglets, _TuilePhoto, libelle_jour
        self._bandeau_acces()
        onglet = self.sous.get("video", "TOUT")
        self.contenu.add_widget(_Onglets(["TOUT", "DOSSIERS"], onglet, self._choisir_video))
        elements = sorted(self._filtrer(self.index.get("video", [])), key=lambda x: -x[2])
        if not elements:
            return self._vide("Aucune vidéo." if self.index else "Chargement…")
        dossier = self.sous.get("video_dossier")
        if onglet == "DOSSIERS" and not dossier:
            return self._dossiers_video(elements)
        if onglet == "DOSSIERS":
            b = BoutonPro(text="< " + (os.path.basename(dossier) or "Stockage"), variante="doux", height=dp(42))
            b.bind(on_release=lambda *_: self._ouvrir_dossier_video(None))
            self.contenu.add_widget(b)
            elements = [x for x in elements if os.path.dirname(x[0]) == dossier]
            if not elements:
                return self._vide("Ce dossier ne contient plus de vidéo.")
        self._ordre_courant = [x[0] for x in elements]
        visibles, suite = self._page(elements)
        compte = {}
        for x in elements:
            j = libelle_jour(x[2])
            compte[j] = compte.get(j, 0) + 1
        cote = (max(self.width - dp(20), dp(240)) - dp(8)) / 3
        jetons, grilles, a_mesurer = self._jeton, {}, []

        def ajouter(chemin, date):
            jour = libelle_jour(date)
            if jour not in grilles:
                self.contenu.add_widget(Texte(text="%s  (%d)" % (jour, compte[jour]), bold=True,
                                              size_hint_y=None, height=dp(38)))
                g = grilles[jour] = GridLayout(cols=3, spacing=dp(4), size_hint_y=None)
                g.bind(minimum_height=g.setter("height"))
                self.contenu.add_widget(g)
            t = _TuilePhoto(chemin, cote)
            t.bind(on_release=lambda *_: self._toucher(chemin))
            t.mode_selection(self.mode_sel)
            t.cocher(chemin in self.selection)
            duree = _pastille_duree(t)
            self._widgets[chemin] = t
            grilles[jour].add_widget(t)
            self._vignette_pour(t, chemin)
            a_mesurer.append((chemin, duree))

        def mesurer():
            def tache(liste):
                for chemin, etiquette in liste:
                    if jetons["annule"]:
                        return
                    if chemin not in _DUREES:
                        _DUREES[chemin] = duree_mp4(chemin)
                    Clock.schedule_once(lambda _dt, e=etiquette, d=_DUREES[chemin]:
                                        setattr(e, "text", texte_duree(d)))
            threading.Thread(target=tache, args=(list(a_mesurer),), daemon=True).start()

        self._lots([lambda c=c, d=m: ajouter(c, d) for c, _s, m in visibles]
                   + [mesurer] + ([suite] if suite else []))

    def _dossiers_video(self, elements):
        dossiers = {}
        for x in elements:
            dossiers.setdefault(os.path.dirname(x[0]), []).append(x)
        taches = []
        for d, e in sorted(dossiers.items(), key=lambda kv: -len(kv[1])):
            def ajouter(d=d, n=len(e)):
                b = BoutonPro(text="%s  (%d)" % (os.path.basename(d) or "Stockage", n),
                              variante="doux", height=dp(56))
                b.bind(on_release=lambda *_: self._ouvrir_dossier_video(d))
                self.contenu.add_widget(b)
            taches.append(ajouter)
        self._lots(taches)

    def _choisir_video(self, nom):
        self.sous["video_dossier"] = None
        self._choisir_onglet(nom)

    def _ouvrir_dossier_video(self, dossier):
        self.sous["video_dossier"] = dossier
        self._afficher()
