"""Menu principal : toutes les fonctions en haut, puis TOUS les fichiers récents par blocs.

La liste est « recyclée » (RecycleView) : seules les lignes visibles existent à l'écran, on peut donc tout
afficher, sans rien couper, même avec des milliers de fichiers. La liste trouvée est gardée sur le téléphone.
"""
import json
import math
import os
import threading
from pathlib import Path

from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.recycleboxlayout import RecycleBoxLayout
from kivy.uix.recycleview import RecycleView
from kivy.uix.recycleview.views import RecycleDataViewBehavior
from kivy.uix.widget import Widget

import formats_fichiers as FF
from parametres_omnimath import dossier_donnees
from ui_pro import T, BoutonPro, Icone, Texte, surface
from ui_vignettes import _CACHE, FABRIQUE, memoriser, texture_depuis

TYPES = ("audio", "video", "image", "document")
FONCTIONS = (("Scanner", "scan", "scanner"), ("Retouche", "image", "photo"), ("Média", "media", "media"),
             ("Notes", "note", "pdf"), ("Mes scans", "dossier", "classeur"), ("Dossiers", "bouclier", "admin"),
             ("Réglages", "reglages", "reglages"), ("Plus", "grille", "outils"))


# ====================================================================== liste gardée
def _fichier_index():
    return Path(dossier_donnees()) / "index_fichiers.json"


def charger_index():
    """(index, telechargements) enregistrés au dernier passage, ou ({}, [])."""
    try:
        d = json.loads(_fichier_index().read_text(encoding="utf-8"))
        index = {t: [tuple(x) for x in d["index"].get(t, [])] for t in TYPES}
        return index, [tuple(x) for x in d["tel"]]
    except Exception:
        return {}, []


def enregistrer_index(index, tel):
    def tache():
        try:
            p = _fichier_index()
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps({"index": index, "tel": tel}), encoding="utf-8")
            os.replace(tmp, p)
        except OSError:
            pass
    threading.Thread(target=tache, daemon=True).start()


def faire_blocs(index, tel, libelle_jour):
    """[(jour, dossier, type, [(chemin, taille, date)])], du plus récent au plus ancien."""
    tous = {x[0]: (x, t) for t in TYPES for x in index.get(t, [])}
    for x in tel:                                   # zip, apk... du dossier Download
        tous.setdefault(x[0], (x, FF.type_de(x[0]) or "document"))
    blocs, ordre, jours = {}, [], {}
    for x, t in sorted(tous.values(), key=lambda v: -v[0][2]):
        heure = int(x[2] // 3600)                   # le libellé du jour n'est calculé qu'une fois par heure
        if heure not in jours:
            jours[heure] = libelle_jour(x[2])
        cle = (jours[heure], os.path.dirname(x[0]), t)
        if cle not in blocs:
            blocs[cle] = []
            ordre.append(cle)
        blocs[cle].append(x)
    return [cle + (blocs[cle],) for cle in ordre]


# ====================================================================== lignes recyclées
def _colorer(widget, couleur, rayon):
    """Fond arrondi qui suit le widget, bien placé dès sa création. Retourne la couleur (modifiable)."""
    with widget.canvas.before:
        c = Color(*couleur)
        r = RoundedRectangle(radius=[rayon], pos=widget.pos, size=widget.size)
    widget.bind(pos=lambda w, v: setattr(r, "pos", v), size=lambda w, v: setattr(r, "size", v))
    return c

def _texte(taille, couleur, va="middle", gras=False, halign="left"):
    lbl = Label(font_size=taille, color=couleur, bold=gras, halign=halign, valign=va)
    lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
    return lbl


class _Ligne(RecycleDataViewBehavior, BoxLayout):
    """Base : un morceau de la carte d'un bloc (haut arrondi, milieu droit, bas arrondi)."""
    COINS = (0, 0, 0, 0)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.info = None
        with self.canvas.before:
            Color(*T.CARD)
            self._fond = RoundedRectangle(radius=[dp(c) for c in self.COINS])
        self.bind(pos=self._m, size=self._m)

    def _m(self, *_):
        self._fond.pos, self._fond.size = self.pos, self.size

    def refresh_view_attrs(self, rv, index, data):
        self.info = data["info"]
        self.remplir(self.info)


class RvTete(ButtonBehavior, _Ligne):
    COINS = (18, 18, 0, 0)

    def __init__(self, **kw):
        super().__init__(padding=[dp(12), dp(10), dp(12), dp(4)], spacing=dp(10), **kw)
        self.rond = BoxLayout(size_hint=(None, None), size=(dp(30), dp(30)), pos_hint={"center_y": .5},
                              padding=dp(7))
        self._c = _colorer(self.rond, (1, 1, 1, 1), dp(9))
        self.add_widget(self.rond)
        self.nom = _texte("13.5sp", T.TEXT, gras=True)
        self.add_widget(self.nom)
        self.nombre = _texte("11.5sp", T.MUTED, halign="right")
        self.nombre.size_hint_x = None
        self.nombre.width = dp(96)
        self.add_widget(self.nombre)

    def remplir(self, i):
        self._c.rgba = i["couleur"]
        self.rond.clear_widgets()
        self.rond.add_widget(Icone(i["icone"], (1, 1, 1, 1), 15))
        self.nom.text = i["nom"]
        n = i["nombre"]
        self.nombre.text = f"{n} élément{'s' if n > 1 else ''}  ›"

    def on_release(self):
        self.info["action"]()


class RvFichier(ButtonBehavior, _Ligne):
    def __init__(self, **kw):
        super().__init__(padding=[dp(12), dp(4)], spacing=dp(10), **kw)
        self.pastille = Label(size_hint=(None, None), size=(dp(44), dp(44)), font_size="11.5sp", bold=True,
                              pos_hint={"center_y": .5})
        self._c = _colorer(self.pastille, (1, 1, 1, 1), dp(12))
        self.add_widget(self.pastille)
        textes = BoxLayout(orientation="vertical")
        self.nom = _texte("13sp", T.TEXT, "bottom")       # nom entier, sur plusieurs lignes si besoin
        self.detail = _texte("10.5sp", T.MUTED, "top")
        self.detail.size_hint_y, self.detail.height = None, dp(16)
        textes.add_widget(self.nom)
        textes.add_widget(self.detail)
        self.add_widget(textes)
        b = BoutonPro(text="OUVRIR", variante="doux", size_hint_x=None, width=dp(82), height=dp(34),
                      font_size="12sp", pos_hint={"center_y": .5})
        b.bind(on_release=lambda *_: self.info["action"]())
        self.add_widget(b)

    def remplir(self, i):
        self._c.rgba = i["couleur"]
        self.pastille.text = i["lettres"]
        self.nom.text = i["nom"]
        self.detail.text = i["detail"]

    def on_release(self):
        self.info["action"]()


class _Tuile(ButtonBehavior, Widget):
    def __init__(self, **kw):
        super().__init__(size_hint=(None, None), **kw)
        self.info, self._jeton = None, {"annule": False}
        with self.canvas:
            self._cf = Color(*T.INPUT)
            self._f = RoundedRectangle(radius=[dp(6)])
            self._ci = Color(1, 1, 1, 0)
            self._i = RoundedRectangle(radius=[dp(6)])
        self.repere = Icone("lecture", (1, 1, 1, .9), 24)
        self.add_widget(self.repere)
        self.bind(pos=self._m, size=self._m)

    def _m(self, *_):
        for r in (self._f, self._i):
            r.pos, r.size = self.pos, self.size
        self.repere.pos, self.repere.size = self.pos, self.size

    def montrer(self, info):
        """info = (chemin, est_video, action) ou None (case vide)."""
        ancien = self.info[0] if self.info else None
        self.info = info
        self.opacity, self.disabled = (1, False) if info else (0, True)
        self.repere.opacity = 1 if info and info[1] else 0
        chemin = info[0] if info else None
        if chemin == ancien and self._ci.a:
            return
        self._jeton["annule"] = True                 # la vignette demandée pour l'ancien fichier est abandonnée
        self._jeton = {"annule": False}
        self._ci.a = 0
        if not chemin:
            return
        try:
            cle = (chemin, os.path.getmtime(chemin))
        except OSError:
            return
        if cle in _CACHE:
            return self._poser(_CACHE[cle])

        def recu(donnees, k=cle, jeton=self._jeton):
            tex = texture_depuis(donnees)
            memoriser(k, tex)
            if not jeton["annule"]:
                self._poser(tex)
        FABRIQUE.demander(chemin, recu, self._jeton)

    def _poser(self, tex):
        if tex is not None:
            self._i.texture = tex
            self._ci.a = 1

    def on_release(self):
        if self.info:
            self.info[2]()


class RvPhotos(_Ligne):
    def __init__(self, **kw):
        super().__init__(padding=[dp(12), dp(3)], spacing=dp(6), **kw)
        self.tuiles = [_Tuile() for _ in range(4)]
        for t in self.tuiles:
            self.add_widget(t)
        self.bind(width=self._tailles)

    def _tailles(self, *_):
        cote = (self.width - dp(24) - dp(18)) / 4
        for t in self.tuiles:
            t.size = (cote, cote)

    def remplir(self, i):
        self._tailles()
        for k, t in enumerate(self.tuiles):
            t.montrer(i["tuiles"][k] if k < len(i["tuiles"]) else None)


class RvPied(RecycleDataViewBehavior, BoxLayout):
    """Date du bloc, bas de la carte, puis un espace avant le bloc suivant."""

    def __init__(self, **kw):
        super().__init__(padding=[dp(12), dp(2), dp(12), dp(14)], **kw)
        with self.canvas.before:
            Color(*T.CARD)
            self._fond = RoundedRectangle(radius=[0, 0, dp(18), dp(18)])
        self.lbl = _texte("11sp", T.MUTED)
        self.add_widget(self.lbl)
        self.bind(pos=self._m, size=self._m)

    def _m(self, *_):
        self._fond.pos, self._fond.size = (self.x, self.y + dp(10)), (self.width, self.height - dp(10))

    def refresh_view_attrs(self, rv, index, data):
        self.lbl.text = data["info"]["jour"]


class RvTitre(RecycleDataViewBehavior, BoxLayout):
    """Grand titre qui sépare les fonctions des fichiers récents."""

    def __init__(self, **kw):
        super().__init__(padding=[dp(4), dp(14), dp(4), dp(8)], spacing=dp(8), **kw)
        trait = Widget(size_hint=(None, None), size=(dp(4), dp(22)), pos_hint={"center_y": .5})
        _colorer(trait, T.ACCENT, dp(2))
        self.add_widget(trait)
        self.lbl = _texte("16sp", T.TEXT, gras=True)
        self.add_widget(self.lbl)

    def refresh_view_attrs(self, rv, index, data):
        self.lbl.text = data["info"]["texte"]


class RvLibre(RecycleDataViewBehavior, BoxLayout):
    """Contient un élément préparé à l'avance (menu, message)."""

    def refresh_view_attrs(self, rv, index, data):
        w = data["info"]["widget"]
        if w.parent is not self:
            if w.parent is not None:
                w.parent.remove_widget(w)
            self.clear_widgets()
            self.add_widget(w)


class ListeRecents(RecycleView):
    def __init__(self, **kw):
        super().__init__(do_scroll_x=False, bar_width=dp(3), **kw)
        boite = RecycleBoxLayout(orientation="vertical", size_hint_y=None, default_size=(None, dp(56)),
                                 default_size_hint=(1, None), key_size="taille")
        boite.bind(minimum_height=boite.setter("height"))
        self.add_widget(boite)
        self.key_viewclass = "viewclass"


def _element(classe, hauteur, **info):
    return {"viewclass": classe, "taille": (None, hauteur), "info": info}


# ====================================================================== écran
class VuesRecents:
    """Partie « menu principal » de l'écran Fichiers."""

    def _menu_principal(self):
        """Les fonctions, dans un panneau violet bien distinct des cartes des fichiers."""
        import ui_bibliotheque as B
        panneau = BoxLayout(orientation="vertical", padding=[dp(8), dp(10)], spacing=dp(6), size_hint_y=None)
        panneau.bind(minimum_height=panneau.setter("height"))
        surface(panneau, (0.19, 0.13, 0.36, 1) if T.TEXT[0] > .5 else (0.90, 0.87, 1, 1), rayon=20)

        def section(titre, colonnes, tuiles):
            panneau.add_widget(Texte(text=titre, bold=True, font_size="12sp", color=T.ACCENT))
            g = GridLayout(cols=colonnes, spacing=dp(2), size_hint_y=None)
            g.bind(minimum_height=g.setter("height"))
            for nom, icone, couleur, compteur, action in tuiles:
                t = B._TuileCategorie(nom, icone, couleur, compteur)
                t.bind(on_release=lambda _w, a=action: a())
                g.add_widget(t)
            panneau.add_widget(g)

        section("OUTILS", 4, [(nom, ic, (0.48, 0.34, 0.95, 1), "", lambda c=cible: self.app._changer_onglet(c))
                              for nom, ic, cible in FONCTIONS])
        compte = self._compte
        section("MES FICHIERS", 3, [
            (nom, ic, B.COULEURS[coul], n, lambda c=cible: self.ouvrir_vue(c)) for nom, ic, coul, cible, n in (
                ("Musiques", "musique", "audio", "audio", compte("audio")),
                ("Vidéos", "video", "video", "video", compte("video")),
                ("Photos", "image", "image", "image", compte("image")),
                ("Documents", "note", "document", "document", compte("document")),
                ("Convertisseur", "rotation", "convertisseur", "convertisseur", ""),
                ("Télécharger", "bas", "telecharger", "telecharger",
                 len(self.telechargements) if self.index else "…"))])
        return panneau

    def _hauteur_menu(self):
        # titres (2), deux rangées d'outils et deux rangées de fichiers, marges
        return dp(20 + 2 * 22 + 4 * 98 + 2 * 2 + 3 * 6)

    def _donnees_bloc(self, bloc):
        import ui_bibliotheque as B
        jour, dossier, type_, elems = bloc
        nom = Path(dossier).name or dossier
        chemins = [x[0] for x in elems]

        def ouvrir(chemin):
            self._ordre_courant = chemins
            self._ouvrir(chemin)

        yield _element("RvTete", dp(48), nom=nom, nombre=len(elems), couleur=B.COULEURS[type_],
                       icone=B.ICONES[type_], action=lambda: self._ouvrir_groupe(nom, elems))
        if type_ in ("image", "video"):
            cote = (self._largeur_liste() - dp(42)) / 4
            for i in range(0, len(elems), 4):
                yield _element("RvPhotos", cote + dp(6), tuiles=[
                    (c, type_ == "video", lambda c=c: ouvrir(c)) for c in chemins[i:i + 4]])
        else:
            par_ligne = max(8, int((self._largeur_liste() - dp(24 + 44 + 82 + 20)) / dp(7.6)))
            for chemin, taille, _date in elems:
                ext = FF.extension(chemin)
                nom_f = os.path.basename(chemin)
                lignes = max(1, math.ceil(len(nom_f) / par_ligne))
                audio = type_ == "audio"
                yield _element(
                    "RvFichier", max(dp(56), dp(30 + 19 * lignes)), nom=nom_f, detail=FF.taille_lisible(taille),
                    couleur=(0.36, 0.56, 0.86, 1) if audio else B.EXT_COULEUR.get(ext, (0.5, 0.52, 0.95, 1)),
                    lettres=(ext[:4] or "?").upper(), action=lambda c=chemin: ouvrir(c))
        yield _element("RvPied", dp(40), jour=jour)

    def _largeur_liste(self):
        return (self.width if self.width > dp(200) else Window.width) - dp(20)

    def _message_libre(self, widget, hauteur):
        return _element("RvLibre", hauteur, widget=widget)

    def _vue_accueil(self):
        import ui_bibliotheque as B
        position = self.liste_recents.scroll_y if self.liste_recents.data else 1
        # pendant une recherche, le menu s'efface pour laisser voir les résultats
        donnees = [] if self.filtre else [self._message_libre(self._menu_principal(), self._hauteur_menu())]
        if not getattr(self, "autorise", True):              # rien n'est lu avant l'acceptation des accords
            self.liste_recents.data = donnees
            return
        if not B.acces_total_accorde():
            b = BoutonPro(text="Autoriser l'accès à tous les fichiers", variante="primaire", height=dp(48))
            b.bind(on_release=lambda *_: B.demander_acces_total())
            donnees.append(self._message_libre(b, dp(56)))
        donnees.append(_element("RvTitre", dp(52), texte="Résultats" if self.filtre else "Fichiers récents"))
        index, tel = self.index, self.telechargements
        if self.filtre:
            index = {t: self._filtrer(v) for t, v in index.items()}
            tel = self._filtrer(tel)
        blocs = faire_blocs(index, tel, B.libelle_jour) if self.index else []
        for bloc in blocs:
            donnees.extend(self._donnees_bloc(bloc))
        if not blocs:
            texte = "Chargement…" if (self._scan_en_cours or not self.index) else "Aucun fichier."
            donnees.append(self._message_libre(Texte(text=texte, color=T.MUTED, halign="center"), dp(70)))
        self.liste_recents.data = donnees
        self.liste_recents.scroll_y = position

    def _ouvrir_groupe(self, nom, elems):
        self._groupe = (nom, list(elems))
        self.ouvrir_vue("groupe")

    def _vue_groupe(self):
        nom, elems = self._groupe
        elems = [x for x in self._filtrer(elems) if os.path.isfile(x[0])]
        self.titre.text = nom
        if not elems:
            return self._vide("Aucun fichier.")
        self._ordre_courant = [x[0] for x in elems]
        visibles, suite = self._page(elems)
        self._lots([lambda c=c, t=s, d=m: self._ajouter_ligne(c, t, d) for c, s, m in visibles]
                   + ([suite] if suite else []))
