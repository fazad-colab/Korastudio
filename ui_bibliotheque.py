"""Écran « Fichiers » : tous les fichiers de l'appareil par catégorie, lecture directe, réparation,
conversion, allègement, et corbeille générale."""
import os
import threading
import time
from io import BytesIO
from pathlib import Path

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.uix.widget import Widget

import corbeille
import formats_fichiers as FF
import outils_fichiers as O
from ui_vignettes import FABRIQUE, memoriser, texture_depuis, _CACHE
from ui_pro import (T, BoutonIcone, BoutonPro, Carte, Icone, Popup, Texte, champ, liste, surface)

RACINE = "/storage/emulated/0"
PAR_PAGE = 36
IGNORER = {"android", "data", "obb", ".thumbnails", "cache", "node_modules", "lost+found"}
_ICONES = {"audio": "musique", "video": "video", "document": "note", "image": "image"}
CATEGORIES = (("audio", "Audio"), ("image", "Photos"), ("video", "Vidéos"), ("document", "Docs"),
              ("corbeille", "Corbeille"))


def acces_total_accorde():
    """Android 11+ : sans l'accès à tous les fichiers, les documents des autres applications restent invisibles."""
    try:
        from jnius import autoclass  # type: ignore
        if int(autoclass("android.os.Build$VERSION").SDK_INT) < 30:
            return True
        return bool(autoclass("android.os.Environment").isExternalStorageManager())
    except Exception:
        return True


def demander_acces_total():
    try:
        from jnius import autoclass  # type: ignore
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        Intent, Uri = autoclass("android.content.Intent"), autoclass("android.net.Uri")
        reglages = autoclass("android.provider.Settings")
        intent = Intent(reglages.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION)
        intent.setData(Uri.parse("package:" + str(act.getPackageName())))
        act.startActivity(intent)
        return True
    except Exception:
        return False


def scanner(racine, progres=None, annuler=lambda: False):
    """Parcourt le stockage et classe les fichiers connus. Retourne {type: [(chemin, taille, date)]}."""
    index = {"audio": [], "image": [], "video": [], "document": []}
    pile, n = [(racine, 0)], 0
    while pile and not annuler():
        dossier, prof = pile.pop()
        try:
            with os.scandir(dossier) as it:
                for e in it:
                    nom = e.name
                    if nom.startswith("."):
                        continue
                    try:
                        if e.is_dir(follow_symlinks=False):
                            if prof < 9 and nom.lower() not in IGNORER:
                                pile.append((e.path, prof + 1))
                        else:
                            t = FF.type_de(nom)
                            if t:
                                s = e.stat()
                                index[t].append((e.path, s.st_size, s.st_mtime))
                                n += 1
                                if progres and n % 200 == 0:
                                    progres(n)
                    except OSError:
                        pass
        except OSError:
            pass
    return index


class _TuileMedia(ButtonBehavior, Widget):
    """Vignette carrée d'une photo ou d'une vidéo ; le bouton ⋯ ouvre le menu d'actions."""

    def __init__(self, chemin, type_, on_menu, **kw):
        super().__init__(size_hint=(None, None), opacity=0, **kw)
        self.chemin, self.type_ = chemin, type_
        surface(self, T.CARD, rayon=14)
        self.icone = Icone(_ICONES[type_], T.ACCENT, 30)
        self.add_widget(self.icone)
        self._img = None
        self.menu = BoutonIcone("reglages", lambda *_: on_menu(chemin), (1, 1, 1, 1), size=(dp(32), dp(32)))
        self.add_widget(self.menu)
        self.bind(pos=self._m, size=self._m)
        Animation(opacity=1, d=0.22).start(self)

    def _m(self, *_):
        self.icone.pos, self.icone.size = self.pos, self.size
        self.menu.pos = (self.right - dp(36), self.y + dp(4))
        if self._img is not None:
            self._img.pos, self._img.size = self.pos, self.size

    def mettre_texture(self, tex):
        if tex is None:
            return
        with self.canvas:
            Color(1, 1, 1, 1)
            self._img = RoundedRectangle(texture=tex, pos=self.pos, size=self.size, radius=[dp(14)])
        self.icone.opacity = 0
        self._m()


class _Ligne(ButtonBehavior, BoxLayout):
    def __init__(self, chemin, taille, date, type_, on_menu, on_ouvrir, **kw):
        super().__init__(size_hint_y=None, height=dp(66), padding=[dp(8), dp(7)], spacing=dp(10), opacity=0, **kw)
        Animation(opacity=1, d=0.2).start(self)
        self.chemin = chemin
        surface(self, T.CARD, rayon=16)
        self.vignette = BoxLayout(size_hint=(None, None), size=(dp(50), dp(50)))
        surface(self.vignette, T.BTN, rayon=12, contour=False)
        self.vignette.add_widget(Icone(_ICONES[type_], T.ACCENT, 24))
        self.add_widget(self.vignette)
        textes = BoxLayout(orientation="vertical")
        for texte, taille_f, couleur, va in (
                (Path(chemin).name, "13sp", T.TEXT, "bottom"),
                (f"{FF.taille_lisible(taille)}  •  {time.strftime('%d/%m/%Y', time.localtime(date))}  •  "
                 f"{FF.extension(chemin).upper()}", "10.5sp", T.MUTED, "top")):
            lbl = Label(text=texte, font_size=taille_f, color=couleur, halign="left", valign=va, shorten=True,
                        shorten_from="center")
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            textes.add_widget(lbl)
        self.add_widget(textes)
        self.add_widget(BoutonIcone("lecture" if type_ in ("audio", "video") else "oeil",
                                    lambda *_: on_ouvrir(chemin), T.ACCENT, pos_hint={"center_y": 0.5}))
        self.add_widget(BoutonIcone("reglages", lambda *_: on_menu(chemin), T.TEXT, pos_hint={"center_y": 0.5}))
        self.bind(on_release=lambda *_: on_ouvrir(chemin))

    def montrer_image(self, texture):
        if texture is None:
            return
        self.vignette.clear_widgets()
        with self.vignette.canvas:
            Color(1, 1, 1, 1)
            r = RoundedRectangle(texture=texture, pos=self.vignette.pos, size=self.vignette.size, radius=[dp(12)])
        self.vignette.bind(pos=lambda w, v: setattr(r, "pos", v), size=lambda w, v: setattr(r, "size", v))


class EcranBibliotheque(BoxLayout):
    def __init__(self, app, **kw):
        super().__init__(orientation="vertical", padding=[dp(12), dp(8), dp(12), 0], spacing=dp(8), **kw)
        self.app = app
        self.categorie = "audio"
        self.index, self._scan_en_cours, self._scan_date = {}, False, 0
        self.tri, self.filtre, self._generation = "recent", "", 0
        self._jeton = {"annule": False}
        self._depart = None

        puces = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self.puces = {}
        for cle, nom in CATEGORIES:
            b = BoutonPro(text=nom, height=dp(40), font_size="11.5sp")
            b.bind(on_release=lambda _b, c=cle: self.choisir(c))
            self.puces[cle] = b
            puces.add_widget(b)
        self.add_widget(puces)

        rang = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(8))
        self.recherche = champ("", "Rechercher un fichier…")
        self.recherche.bind(text=self._filtrer)
        rang.add_widget(self.recherche)
        self.b_tri = BoutonPro(text="Récents", size_hint_x=None, width=dp(88), height=dp(42), font_size="11.5sp",
                               variante="doux")
        self.b_tri.bind(on_release=self._changer_tri)
        rang.add_widget(self.b_tri)
        rang.add_widget(BoutonIcone("restaurer", lambda *_: self.analyser(True), T.ACCENT,
                                    pos_hint={"center_y": 0.5}, size=(dp(42), dp(42))))
        self.add_widget(rang)
        self.lbl = Texte(text="", color=T.MUTED, font_size="11.5sp", size_hint_y=None, height=dp(20))
        self.add_widget(self.lbl)

        self.defil = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.contenu = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        self.contenu.bind(minimum_height=self.contenu.setter("height"))
        self.defil.add_widget(self.contenu)
        self.add_widget(self.defil)
        self._maj_puces()

    # ------------------------------------------------------------ glissement entre catégories
    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self._depart = (touch.x, touch.y)
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        depart, self._depart = self._depart, None
        if depart and self.defil.collide_point(*depart):
            dx, dy = touch.x - depart[0], touch.y - depart[1]
            if abs(dx) > dp(90) and abs(dy) < abs(dx) * 0.45:
                cles = [c for c, _ in CATEGORIES]
                i = cles.index(self.categorie) + (-1 if dx > 0 else 1)
                if 0 <= i < len(cles):
                    self.choisir(cles[i])
        return super().on_touch_up(touch)

    # ------------------------------------------------------------ cycle de vie
    def a_l_ouverture(self):
        if self.categorie == "corbeille":
            self._afficher()
        elif not self.index or time.time() - self._scan_date > 120:
            self.analyser()
        else:
            self._afficher()

    def choisir(self, cat):
        if cat == self.categorie and self.contenu.children:
            return
        self.categorie = cat
        self._maj_puces()
        self.recherche.text = ""
        if cat != "corbeille" and not self.index:
            self.analyser()
        else:
            self._afficher()

    def _maj_puces(self):
        for cle, b in self.puces.items():
            b.set_bg(T.PRIMAIRE if cle == self.categorie else T.BTN)
            b._variante = "primaire" if cle == self.categorie else "secondaire"
            b._peindre()

    def analyser(self, force=False):
        if self._scan_en_cours:
            return
        racine = RACINE if os.path.isdir(RACINE) else os.path.expanduser("~")
        self._scan_en_cours = True
        self.lbl.text = "Analyse du stockage…"

        def tache():
            idx = scanner(racine, lambda n: Clock.schedule_once(lambda *_: setattr(self.lbl, "text", f"Analyse… {n} fichiers")))
            Clock.schedule_once(lambda *_: self._fin_scan(idx))
        threading.Thread(target=tache, daemon=True).start()

    def _fin_scan(self, idx):
        self.index, self._scan_en_cours, self._scan_date = idx, False, time.time()
        self._afficher()

    # ------------------------------------------------------------ liste
    def _changer_tri(self, *_):
        ordre = ["recent", "nom", "taille"]
        self.tri = ordre[(ordre.index(self.tri) + 1) % 3]
        self.b_tri.text = {"recent": "Récents", "nom": "Nom A-Z", "taille": "Taille"}[self.tri]
        self._afficher()

    def _filtrer(self, _w, texte):
        self.filtre = texte.strip().lower()
        Clock.unschedule(self._afficher)
        Clock.schedule_once(self._afficher, 0.3)

    def _afficher(self, *_):
        self._generation += 1
        self._jeton["annule"] = True          # on n'envoie plus de travail pour l'ancienne liste
        self._jeton = {"annule": False}
        self.contenu.clear_widgets()
        self.defil.scroll_y = 1
        if self.categorie == "corbeille":
            self._afficher_corbeille()
            return
        if not acces_total_accorde():
            carte = Carte(padding=dp(12), spacing=dp(8))
            carte.add_widget(Texte(text="Pour voir tous vos documents, audios et vidéos, autorisez l'accès à tous les "
                                        "fichiers, puis revenez et touchez ↻.", color=T.MUTED, font_size="12sp"))
            ba = BoutonPro(text="Autoriser l'accès aux fichiers", variante="primaire")
            ba.bind(on_release=lambda *_: demander_acces_total())
            carte.add_widget(ba)
            self.contenu.add_widget(carte)
        elements = [x for x in self.index.get(self.categorie, []) if not self.filtre or self.filtre in os.path.basename(x[0]).lower()]
        cle = {"recent": lambda x: -x[2], "nom": lambda x: os.path.basename(x[0]).lower(), "taille": lambda x: -x[1]}
        elements.sort(key=cle[self.tri])
        total = sum(x[1] for x in elements)
        nom = dict(CATEGORIES)[self.categorie]
        self.lbl.text = f"{len(elements)} fichier(s) • {FF.taille_lisible(total)}  —  {nom}"
        if not elements:
            self.contenu.add_widget(Texte(text="Aucun fichier trouvé." if self.index else "Analyse en cours…",
                                          color=T.MUTED, halign="center", size_hint_y=None, height=dp(80)))
            return
        self._elements = elements
        self._page(0)

    def _page(self, debut):
        morceau = self._elements[debut:debut + PAR_PAGE]
        grille = self.categorie in ("image", "video")
        if grille:
            g = GridLayout(cols=3, spacing=dp(8), size_hint_y=None, row_force_default=True)
            largeur = max(self.width - dp(24), dp(240))
            cote = (largeur - dp(16)) / 3
            g.row_default_height = cote
            for chemin, taille, date in morceau:
                t = _TuileMedia(chemin, self.categorie, self._menu, size=(cote, cote))
                t.bind(on_release=lambda w, c=chemin: self._ouvrir(c))
                g.add_widget(t)
                self._vignette_pour(t)
            lignes = -(-len(morceau) // 3)
            g.height = lignes * cote + max(0, lignes - 1) * dp(8)
            self.contenu.add_widget(g)
        else:
            for chemin, taille, date in morceau:
                self.contenu.add_widget(_Ligne(chemin, taille, date, self.categorie, self._menu, self._ouvrir))
        suite = debut + PAR_PAGE
        if suite < len(self._elements):
            btn = BoutonPro(text=f"Afficher plus ({len(self._elements) - suite})", variante="texte")

            def plus(bouton):
                self.contenu.remove_widget(bouton)
                self._page(suite)
            btn.bind(on_release=plus)
            self.contenu.add_widget(btn)

    def _vignette_pour(self, tuile):
        try:
            cle = (tuile.chemin, os.path.getmtime(tuile.chemin))
        except OSError:
            return
        if cle in _CACHE:
            tuile.mettre_texture(_CACHE[cle])
            return

        def recu(donnees, t=tuile, k=cle):
            tex = texture_depuis(donnees)
            memoriser(k, tex)
            if t.parent is not None:
                t.mettre_texture(tex)
        FABRIQUE.demander(tuile.chemin, recu, self._jeton)

    def _ouvrir(self, chemin):
        from ui_apercu import ouvrir_apercu
        if not ouvrir_apercu(chemin):
            self.lbl.text = "Fichier introuvable."

    # ------------------------------------------------------------ menu d'actions
    def _menu(self, chemin):
        type_ = FF.type_de(chemin) or "document"
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        box.add_widget(Texte(text=f"{FF.taille_lisible(os.path.getsize(chemin))}  •  {FF.extension(chemin).upper()}",
                             color=T.MUTED, font_size="12sp"))
        etat = Texte(text="", font_size="12sp", color=T.MUTED)
        pop = Popup(title=Path(chemin).name, content=box, size_hint=(0.94, None), height=dp(470))

        def lancer(nom_action, fmt=None):
            etat.text, etat.color = "Travail en cours…", T.MUTED

            def tache():
                try:
                    ok, msg, sortie = O.action(type_, nom_action, chemin, fmt, dict(self.app.params_app))
                except Exception as e:
                    ok, msg, sortie = False, f"Échec : {e}", None
                Clock.schedule_once(lambda *_: fin(ok, msg, sortie))
            threading.Thread(target=tache, daemon=True).start()

        def fin(ok, msg, sortie):
            etat.text, etat.color = msg, (T.OK if ok else T.WARN)
            if ok and sortie and os.path.isfile(sortie):
                try:
                    s = os.stat(sortie)
                    t = FF.type_de(sortie)
                    if t:
                        self.index.setdefault(t, []).append((sortie, s.st_size, s.st_mtime))
                except OSError:
                    pass

        b = BoutonPro(text="Ouvrir / Lire", icone_nom="oeil", variante="primaire")
        b.bind(on_release=lambda *_: (pop.dismiss(), self._ouvrir(chemin)))
        box.add_widget(b)
        rang = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        b1 = BoutonPro(text="Réparer", icone_nom="reglages")
        b1.bind(on_release=lambda *_: lancer("reparer"))
        b2 = BoutonPro(text="Alléger", icone_nom="bas")
        b2.bind(on_release=lambda *_: lancer("alleger"))
        rang.add_widget(b1)
        rang.add_widget(b2)
        box.add_widget(rang)
        conv = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        formats = O.FORMATS_SORTIE[type_]
        sp = liste(formats[0], formats, size_hint_x=0.4)
        b3 = BoutonPro(text="Convertir", icone_nom="rotation")
        b3.bind(on_release=lambda *_: lancer("convertir", sp.text))
        conv.add_widget(sp)
        conv.add_widget(b3)
        box.add_widget(conv)
        rang2 = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        b4 = BoutonPro(text="Partager", icone_nom="partage")
        b4.bind(on_release=lambda *_: self._partager(chemin, etat))
        b5 = BoutonPro(text="Corbeille", icone_nom="corbeille", variante="danger")
        b5.bind(on_release=lambda *_: (pop.dismiss(), self._vers_corbeille(chemin)))
        rang2.add_widget(b4)
        rang2.add_widget(b5)
        box.add_widget(rang2)
        box.add_widget(etat)
        b_f = BoutonPro(text="Fermer", variante="texte")
        b_f.bind(on_release=lambda *_: pop.dismiss())
        box.add_widget(b_f)
        pop.open()

    def _partager(self, chemin, etat):
        try:
            import partage_android
            ok, msg = partage_android.partager([chemin])
        except Exception as e:
            ok, msg = False, str(e)
        etat.text, etat.color = msg, (T.OK if ok else T.WARN)

    def _vers_corbeille(self, chemin):
        ok, msg = corbeille.mettre(chemin)
        if ok:
            for t, elems in self.index.items():
                self.index[t] = [x for x in elems if x[0] != chemin]
            self._afficher()
        self.lbl.text = msg

    # ------------------------------------------------------------ corbeille
    def _afficher_corbeille(self):
        try:
            corbeille.purger_anciens()
        except Exception:
            pass
        elements = corbeille.lister()
        self.lbl.text = (f"{len(elements)} élément(s) • {FF.taille_lisible(corbeille.taille_totale())}  —  "
                         f"effacés pour de bon après {corbeille.DUREE_JOURS} jours")
        if not elements:
            self.contenu.add_widget(Texte(text="La corbeille est vide.", color=T.MUTED, halign="center",
                                          size_hint_y=None, height=dp(80)))
            return
        b_vider = BoutonPro(text="Vider la corbeille", variante="danger", icone_nom="corbeille")
        b_vider.bind(on_release=lambda *_: self._confirmer(
            "Vider la corbeille ?", "Les fichiers seront effacés définitivement.",
            lambda: (corbeille.vider(), self._afficher())))
        self.contenu.add_widget(b_vider)
        for e in elements:
            self.contenu.add_widget(self._carte_corbeille(e))

    def _carte_corbeille(self, e):
        c = Carte(padding=dp(12), spacing=dp(6))
        c.add_widget(Texte(text=e["nom"], bold=True, font_size="13.5sp"))
        c.add_widget(Texte(text=f"{FF.taille_lisible(e['taille'])}  •  supprimé le "
                                f"{time.strftime('%d/%m/%Y %H:%M', time.localtime(e['date']))}\n"
                                f"Depuis : {os.path.dirname(e['origine'])}", color=T.MUTED, font_size="11sp"))
        rang = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        b0 = BoutonPro(text="Voir", height=dp(42), font_size="12sp")
        b0.bind(on_release=lambda *_: self._ouvrir(corbeille.chemin_dans_corbeille(e)))
        b1 = BoutonPro(text="Restaurer", variante="doux", height=dp(42), font_size="12sp")
        b1.bind(on_release=lambda *_: self._restaurer(e["id"]))
        b2 = BoutonPro(text="Effacer", variante="danger", height=dp(42), font_size="12sp")
        b2.bind(on_release=lambda *_: self._confirmer(
            "Effacer définitivement ?", e["nom"], lambda: (corbeille.supprimer_definitivement(e["id"]), self._afficher())))
        for b in (b0, b1, b2):
            rang.add_widget(b)
        c.add_widget(rang)
        return c

    def _restaurer(self, ident):
        ok, msg = corbeille.restaurer(ident)
        self._afficher()
        self.lbl.text = msg
        if ok:
            self._scan_date = 0           # le fichier revient : il faudra le revoir dans la liste

    def _confirmer(self, titre, texte, action):
        box = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(12))
        box.add_widget(Texte(text=texte, color=T.MUTED, halign="center"))
        rang = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        pop = Popup(title=titre, content=box, size_hint=(0.88, None), height=dp(210))
        non = BoutonPro(text="Annuler")
        non.bind(on_release=lambda *_: pop.dismiss())
        oui = BoutonPro(text="Confirmer", variante="danger")
        oui.bind(on_release=lambda *_: (pop.dismiss(), action()))
        rang.add_widget(non)
        rang.add_widget(oui)
        box.add_widget(rang)
        pop.open()
