"""Sélecteur de fichiers de KoraStudio.

• grille de vignettes (photos, vidéos) ou icônes claires pour les autres fichiers ;
• bouton « œil » sur chaque fichier : on le voit, on l'écoute ou on le lit AVANT de l'importer ;
• recherche, tri (récents / nom / taille), cases à cocher visibles, compteur de sélection ;
• même appel qu'avant : SelecteurPopup(titre, extensions, multi, callback, dossier_depart).
"""
import os
import threading

from kivy.clock import Clock
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

import formats_fichiers as FF
from ui_vignettes import FABRIQUE, texture_depuis
from ui_pro import T, BoutonIcone, BoutonPro, Icone, Texte, champ, surface

RACINE = "/storage/emulated/0"
PAR_PAGE = 48
LOT = 8                  # vignettes créées par image affichée : l'écran répond tout de suite
_ICONES = {"audio": "musique", "video": "video", "document": "note", "image": "image"}


class _BoutonOeil(ButtonBehavior, Widget):
    def __init__(self, **kw):
        kw.setdefault("size_hint", (None, None))
        kw.setdefault("size", (dp(34), dp(34)))
        super().__init__(**kw)
        with self.canvas.before:
            Color(0.06, 0.05, 0.12, 0.82)
            self._r = RoundedRectangle(radius=[dp(10)])
        self.ic = Icone("oeil", (1, 1, 1, 1), 18)
        self.add_widget(self.ic)
        self.bind(pos=self._m, size=self._m)

    def _m(self, *_):
        self._r.pos, self._r.size = self.pos, self.size
        self.ic.pos, self.ic.size = self.pos, self.size


class _Coche(Widget):
    def __init__(self, **kw):
        kw.setdefault("size_hint", (None, None))
        kw.setdefault("size", (dp(24), dp(24)))
        super().__init__(**kw)
        with self.canvas.before:
            self._c = Color(0.06, 0.05, 0.12, 0.7)
            self._r = RoundedRectangle(radius=[dp(8)])
        self.ic = Icone("coche", (1, 1, 1, 1), 15)
        self.ic.opacity = 0
        self.add_widget(self.ic)
        self.bind(pos=self._m, size=self._m)

    def _m(self, *_):
        self._r.pos, self._r.size = self.pos, self.size
        self.ic.pos, self.ic.size = self.pos, self.size

    def mettre(self, oui):
        self._c.rgba = T.PRIMAIRE if oui else (0.06, 0.05, 0.12, 0.7)
        self.ic.opacity = 1 if oui else 0


class _Fichier(ButtonBehavior, Widget):
    """Tuile : vignette ou icône, nom, case à cocher, œil d'aperçu."""

    def __init__(self, chemin, nom, taille, on_oeil, **kw):
        super().__init__(size_hint=(None, None), **kw)
        self.chemin, self.type_ = chemin, FF.type_de(chemin) or "document"
        surface(self, T.INPUT, rayon=14)
        self._vignette = None
        self.icone = Icone(_ICONES.get(self.type_, "fichier"), T.ACCENT, 34)
        self.add_widget(self.icone)
        nom = nom.replace("[", "(").replace("]", ")")
        self.lbl = Label(text=f"{nom}\n[size=9sp][color=9a95b5]{taille}[/color][/size]", markup=True, font_size="10sp",
                         color=T.TEXT, halign="center", valign="middle", shorten=True, shorten_from="center",
                         max_lines=3)
        self.add_widget(self.lbl)
        self.coche = _Coche()
        self.oeil = _BoutonOeil()
        self.oeil.bind(on_release=lambda *_: on_oeil(chemin))
        self.add_widget(self.coche)
        self.add_widget(self.oeil)
        with self.canvas.after:
            self._c_sel = Color(T.PRIMAIRE[0], T.PRIMAIRE[1], T.PRIMAIRE[2], 0)
            self._l_sel = Line(width=dp(2.2))
        self.bind(pos=self._m, size=self._m)
        self._m()

    def _m(self, *_):
        x, y = self.pos
        w, h = self.size
        zone = h * 0.72
        self.icone.pos, self.icone.size = (x, y + h - zone), (w, zone)
        self.lbl.pos, self.lbl.size = (x + dp(3), y + dp(2)), (w - dp(6), max(h - zone, 1))
        self.lbl.text_size = self.lbl.size
        self.coche.pos = (x + dp(5), y + h - dp(29))
        self.oeil.pos = (x + w - dp(39), y + h - dp(39))
        self._l_sel.rounded_rectangle = (x, y, w, h, dp(14))
        if self._vignette is not None:
            self._vignette.pos = (x, y + h - zone)
            self._vignette.size = (w, zone)

    def mettre_texture(self, tex):
        w, h = self.size
        with self.canvas:
            Color(1, 1, 1, 1)
            self._vignette = RoundedRectangle(texture=tex, pos=self.pos, size=(w, h * 0.72), radius=[dp(14)])
        self.icone.opacity = 0
        self._m()

    def cocher(self, oui):
        self.coche.mettre(oui)
        self._c_sel.a = 1 if oui else 0


class _Dossier(ButtonBehavior, BoxLayout):
    def __init__(self, nom, **kw):
        super().__init__(size_hint_y=None, height=dp(52), padding=[dp(12), dp(6)], spacing=dp(12), **kw)
        surface(self, T.INPUT, rayon=14)
        self.add_widget(Icone("dossier", T.ACCENT, 24, size_hint_x=None, width=dp(30)))
        lbl = Label(text=nom, font_size="13.5sp", color=T.TEXT, halign="left", valign="middle", shorten=True,
                    shorten_from="right")
        lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.add_widget(lbl)
        self.add_widget(Icone("droite", T.MUTED, 18, size_hint_x=None, width=dp(22)))


class SelecteurPopup(ModalView):
    """Même appel qu'avant : callback(liste_des_chemins, dossier)."""

    def __init__(self, titre, extensions, multi, callback, dossier_depart=None, **kw):
        super().__init__(size_hint=(1, 1), auto_dismiss=False, background="", overlay_color=(0, 0, 0, 0.85), **kw)
        self.callback, self.multi = callback, multi
        self.exts = tuple(e.replace("*", "").lower() for e in extensions)
        self.selection, self._tuiles, self._generation, self._elements = [], {}, 0, []
        self._jeton = {"annule": False}
        self._dossiers, self._fichiers, self._erreur, self._grille = [], [], None, None
        self.tri, self.filtre = "recent", ""
        racine_ok = os.path.isdir(RACINE)
        self.racine = RACINE if racine_ok else os.path.expanduser("~")
        self.dossier = dossier_depart if dossier_depart and os.path.isdir(dossier_depart) else self.racine

        corps = BoxLayout(orientation="vertical", padding=[dp(10), dp(10), dp(10), dp(8)], spacing=dp(8))
        with corps.canvas.before:
            Color(T.BASE[0], T.BASE[1], T.BASE[2], 1)
            self._fond = RoundedRectangle()
        corps.bind(pos=lambda w, v: setattr(self._fond, "pos", v), size=lambda w, v: setattr(self._fond, "size", v))

        haut = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        lbl = Label(text=titre, font_size="16sp", bold=True, color=T.TEXT, halign="left", valign="middle",
                    shorten=True, shorten_from="right")
        lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
        haut.add_widget(lbl)
        haut.add_widget(BoutonIcone("fermer", lambda *_: self.dismiss(), T.TEXT, pos_hint={"center_y": 0.5}))
        corps.add_widget(haut)

        raccourcis = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(6))
        self._raccourcis = []
        for nom, chemin in (("Téléch.", "Download"), ("Photos", "DCIM"), ("Images", "Pictures"),
                            ("Musique", "Music"), ("Docs", "Documents"), ("Tout", "")):
            chemin = os.path.join(self.racine, chemin) if chemin else self.racine
            if os.path.isdir(chemin):
                b = BoutonPro(text=nom, height=dp(38), font_size="11.5sp")
                b.bind(on_release=lambda _b, c=chemin: self._ouvrir(c))
                self._raccourcis.append((b, chemin))
                raccourcis.add_widget(b)
        if self._raccourcis:
            corps.add_widget(raccourcis)

        fil = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(8))
        fil.add_widget(BoutonIcone("gauche", lambda *_: self._monter()))
        self.lbl_chemin = Label(font_size="12sp", color=T.MUTED, halign="left", valign="middle", shorten=True,
                                shorten_from="left")
        self.lbl_chemin.bind(size=lambda w, s: setattr(w, "text_size", s))
        fil.add_widget(self.lbl_chemin)
        self.b_tri = BoutonPro(text="Récents", size_hint_x=None, width=dp(92), height=dp(38), font_size="11.5sp",
                               variante="doux")
        self.b_tri.bind(on_release=self._changer_tri)
        fil.add_widget(self.b_tri)
        corps.add_widget(fil)

        self.recherche = champ("", "Rechercher dans ce dossier…")
        self.recherche.bind(text=self._filtrer)
        corps.add_widget(self.recherche)

        self.defil = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.contenu = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        self.contenu.bind(minimum_height=self.contenu.setter("height"))
        self.defil.add_widget(self.contenu)
        corps.add_widget(self.defil)

        barre = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(8))
        b_non = BoutonPro(text="Annuler", size_hint_x=0.38, height=dp(50))
        b_non.bind(on_release=lambda *_: self.dismiss())
        self.b_ok = BoutonPro(text="Importer", variante="primaire", height=dp(50))
        self.b_ok.bind(on_release=self._ok)
        barre.add_widget(b_non)
        barre.add_widget(self.b_ok)
        corps.add_widget(barre)
        self.add_widget(corps)
        self._ouvrir(self.dossier)

    # ------------------------------------------------------------ navigation
    def _monter(self):
        parent = os.path.dirname(self.dossier)
        if parent and len(parent) >= len(self.racine) and self.dossier != self.racine:
            self._ouvrir(parent)
        else:
            self.dismiss()

    def _changer_tri(self, *_):
        ordre = ["recent", "nom", "taille"]
        self.tri = ordre[(ordre.index(self.tri) + 1) % 3]
        self.b_tri.text = {"recent": "Récents", "nom": "Nom A-Z", "taille": "Taille"}[self.tri]
        self._afficher()

    def _filtrer(self, _w, texte):
        self.filtre = texte.strip().lower()
        Clock.unschedule(self._afficher)
        Clock.schedule_once(self._afficher, 0.25)

    def _ouvrir(self, dossier):
        if not dossier or not os.path.isdir(dossier):
            return
        self.dossier, self.selection = dossier, []
        relatif = dossier[len(self.racine):].strip("/") if dossier.startswith(self.racine) else dossier
        self.lbl_chemin.text = "Stockage" + (" / " + relatif.replace("/", " / ") if relatif else "")
        for b, chemin in self._raccourcis:
            b.set_bg(T.ACTIVE if chemin == dossier else T.BTN)
        if self.filtre or self.recherche.text:
            self.recherche.unbind(text=self._filtrer)
            self.recherche.text, self.filtre = "", ""
            self.recherche.bind(text=self._filtrer)
        self._jeton["annule"] = True
        self._jeton = {"annule": False}
        self.contenu.clear_widgets()
        self.contenu.add_widget(Texte(text="Chargement…", color=T.MUTED, halign="center", size_hint_y=None,
                                      height=dp(60)))
        self._maj_bouton()
        threading.Thread(target=self._lire_dossier, args=(dossier, self._jeton), daemon=True).start()

    def _lire_dossier(self, dossier, jeton):
        """Parcourt le dossier hors du thread principal : un dossier de 5 000 photos ne fige plus l'écran."""
        dossiers, fichiers, erreur = [], [], None
        try:
            with os.scandir(dossier) as it:
                for e in it:
                    if jeton["annule"]:
                        return
                    if e.name.startswith("."):
                        continue
                    try:
                        if e.is_dir():
                            dossiers.append((e.name, e.path, None))
                        elif e.name.lower().endswith(self.exts):
                            fichiers.append((e.name, e.path, e.stat()))
                    except OSError:
                        pass
        except OSError:
            erreur = "Ce dossier est protégé par Android."
        Clock.schedule_once(lambda _dt: self._fin_lecture(dossiers, fichiers, erreur, jeton))

    def _fin_lecture(self, dossiers, fichiers, erreur, jeton):
        if jeton["annule"]:
            return
        self._erreur = erreur
        self._dossiers, self._fichiers = sorted(dossiers, key=lambda x: x[0].lower()), fichiers
        self._afficher()

    def _afficher(self, *_):
        self._generation += 1
        self._jeton["annule"] = True            # les vignettes de l'ancien dossier ne sont plus demandées
        self._jeton = {"annule": False}
        self.contenu.clear_widgets()
        self._tuiles, self._grille = {}, None
        self.defil.scroll_y = 1
        f = self.filtre
        dossiers = [d for d in self._dossiers if not f or f in d[0].lower()]
        fichiers = [x for x in self._fichiers if not f or f in x[0].lower()]
        cle = {"recent": lambda x: -x[2].st_mtime, "nom": lambda x: x[0].lower(), "taille": lambda x: -x[2].st_size}
        fichiers.sort(key=cle[self.tri])
        self._elements = fichiers
        for nom, chemin, _ in dossiers:
            d = _Dossier(nom)
            d.bind(on_release=lambda _b, c=chemin: self._ouvrir(c))
            self.contenu.add_widget(d)
        if not dossiers and not fichiers:
            self.contenu.add_widget(Texte(text=self._erreur or "Aucun fichier compatible ici.", color=T.MUTED,
                                          halign="center", size_hint_y=None, height=dp(60)))
        self._ajouter_page(0)
        self._maj_bouton()

    def _ajouter_page(self, debut):
        if self._grille is None and self._elements:
            self._grille = GridLayout(cols=3, spacing=dp(8), size_hint_y=None, row_force_default=True)
            self._grille.bind(width=self._cote_tuiles)
            self.contenu.add_widget(self._grille)
        fin = min(debut + PAR_PAGE, len(self._elements))
        jeton, position = self._jeton, [debut]

        def lot(_dt):
            if jeton["annule"]:
                return False
            medias = []
            for nom, chemin, stat in self._elements[position[0]:min(position[0] + LOT, fin)]:
                t = _Fichier(chemin, nom, FF.taille_lisible(stat.st_size), self._apercu)
                t.bind(on_release=lambda w, c=chemin: self._basculer(c))
                t.cocher(chemin in self.selection)
                self._tuiles[chemin] = t
                self._grille.add_widget(t)
                if FF.type_de(chemin) in ("image", "video"):
                    medias.append(chemin)
            position[0] += LOT
            self._cote_tuiles()
            for chemin in medias:
                FABRIQUE.demander(chemin, lambda d, c=chemin, j=jeton: self._poser(c, d, j), jeton)
            if position[0] >= fin:
                if fin < len(self._elements):
                    b = BoutonPro(text=f"Afficher plus ({len(self._elements) - fin})", variante="texte")

                    def plus(bouton):
                        self.contenu.remove_widget(bouton)
                        self._ajouter_page(fin)
                    b.bind(on_release=plus)
                    self.contenu.add_widget(b)
                return False
            return True
        if self._elements:
            Clock.schedule_interval(lot, 0)

    def _cote_tuiles(self, *_):
        g = self._grille
        if not g:
            return
        w = g.width
        cols = 3 if w < dp(560) else 5
        g.cols = cols
        cote = (w - dp(8) * (cols - 1)) / cols if w > 10 else dp(100)
        haut = cote * 1.12
        g.row_default_height = haut
        for t in g.children:
            t.size = (cote, haut)
        n = len(g.children)
        lignes = -(-n // cols)
        g.height = lignes * haut + max(0, lignes - 1) * dp(8)

    def _poser(self, chemin, donnees, jeton):
        if not jeton.get("annule") and chemin in self._tuiles:
            tex = texture_depuis(donnees)
            if tex is not None:
                self._tuiles[chemin].mettre_texture(tex)

    # ------------------------------------------------------------ aperçu avant import
    def _apercu(self, chemin):
        from ui_apercu import ouvrir_apercu
        ouvrir_apercu(chemin)

    # ------------------------------------------------------------ sélection
    def _basculer(self, chemin):
        if chemin in self.selection:
            self.selection.remove(chemin)
        else:
            if not self.multi:
                self.selection = []
            self.selection.append(chemin)
        for c, t in self._tuiles.items():
            t.cocher(c in self.selection)
        self._maj_bouton()

    def _maj_bouton(self):
        n = len(self.selection)
        self.b_ok.text = f"Importer ({n})" if n else "Importer"
        self.b_ok.opacity = 1 if n else 0.45
        self.b_ok.disabled = not n

    def _ok(self, *_):
        sel, dossier = list(self.selection), self.dossier
        self.dismiss()
        if sel:
            self.callback(sel, dossier)
