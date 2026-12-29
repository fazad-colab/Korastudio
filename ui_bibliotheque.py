"""Onglet « Fichiers » de KoraStudio, construit sur le modèle de SHAREit :

accueil (recherche, catégories avec compteurs, mémoire de l'appareil, fichiers récents) →
Musiques (Tout mélanger, Favoris, Lu récemment, Listes) · Vidéos · Photos (Tout / Dossiers / Reçu, par jour) ·
Documents (filtres par type) · Télécharger · Convertisseur (PDF en image / image en PDF) · Analyser · Corbeille.
Sélection multiple (partager, corbeille). Tout se fait sans bloquer l'écran : lecture du stockage en arrière-plan,
vignettes préparées par un seul fil, éléments créés par petits lots.
"""
import os
import random
import threading
import time
from pathlib import Path

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

import corbeille
import favoris
import formats_fichiers as FF
import outils_fichiers as O
from lecteur_client import LECTEUR
from ui_pro import T, BoutonIcone, BoutonPro, Carte, Icone, Popup, Texte, champ, liste, surface
from ui_selecteur import _Coche
from ui_vignettes import _CACHE, FABRIQUE, memoriser, texture_depuis

RACINE = "/storage/emulated/0"
IGNORER = {"android", "data", "obb", ".thumbnails", "cache", "node_modules", "lost+found"}
PAR_LOT = 8
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
RECU = ("whatsapp", "telegram", "shareit", "download", "bluetooth", "messenger", "received", "signal", "snapchat")

# couleurs des pastilles, comme SHAREit
COULEURS = {"audio": (0.97, 0.45, 0.43, 1), "video": (0.55, 0.40, 0.93, 1), "image": (0.20, 0.72, 0.42, 1),
            "document": (0.98, 0.62, 0.20, 1), "convertisseur": (0.93, 0.36, 0.33, 1),
            "telecharger": (0.40, 0.42, 0.95, 1), "corbeille": (0.45, 0.52, 0.64, 1), "analyse": (0.20, 0.62, 0.90, 1)}
EXT_COULEUR = {"pdf": (0.93, 0.33, 0.30, 1), "txt": (0.50, 0.50, 0.95, 1), "docx": (0.25, 0.47, 0.92, 1),
               "doc": (0.25, 0.47, 0.92, 1), "xlsx": (0.18, 0.66, 0.40, 1), "pptx": (0.95, 0.45, 0.20, 1),
               "html": (0.95, 0.55, 0.15, 1), "py": (0.20, 0.58, 0.85, 1), "xml": (0.60, 0.40, 0.85, 1),
               "json": (0.55, 0.65, 0.25, 1), "md": (0.40, 0.55, 0.65, 1), "zip": (0.85, 0.65, 0.15, 1)}
ICONES = {"audio": "musique", "video": "video", "image": "image", "document": "note"}
TITRES = {"audio": "Musiques", "video": "Vidéos", "image": "Photos", "document": "Documents",
          "telecharger": "Télécharger", "corbeille": "Corbeille", "convertisseur": "Convertisseur",
          "analyse": "Analyser la mémoire"}


# ====================================================================== lecture du stockage
def scanner(racine, progres=None, annuler=lambda: False):
    """{type: [(chemin, taille, date)]} pour tous les fichiers connus du stockage."""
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
                                if progres and n % 300 == 0:
                                    progres(n)
                    except OSError:
                        pass
        except OSError:
            pass
    return index


def scanner_telechargements(racine):
    """Tout ce qui est dans « Download » (même les formats inconnus)."""
    out, pile = [], [(os.path.join(racine, "Download"), 0)]
    while pile:
        d, prof = pile.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    if e.name.startswith("."):
                        continue
                    try:
                        if e.is_dir(follow_symlinks=False) and prof < 2:
                            pile.append((e.path, prof + 1))
                        elif e.is_file(follow_symlinks=False):
                            s = e.stat()
                            out.append((e.path, s.st_size, s.st_mtime))
                    except OSError:
                        pass
        except OSError:
            pass
    return out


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


def libelle_jour(ts):
    t, auj = time.localtime(ts), time.localtime()
    jour = (time.mktime(time.struct_time((auj.tm_year, auj.tm_mon, auj.tm_mday, 0, 0, 0, 0, 0, -1)))
            - time.mktime(time.struct_time((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1)))) / 86400
    if jour < 1:
        return "Aujourd'hui"
    if jour < 2:
        return "Hier"
    return f"{t.tm_mday} {MOIS[t.tm_mon - 1]} {t.tm_year}"


def date_courte(ts):
    t = time.localtime(ts)
    return f"{t.tm_mday} {MOIS[t.tm_mon - 1]} {t.tm_year}"


# ====================================================================== composants
class _Pastille(Widget):
    """Carré arrondi coloré avec une icône (ou quelques lettres) : le style de SHAREit."""

    def __init__(self, couleur, icone_nom=None, texte=None, cote=50, **kw):
        kw.setdefault("size_hint", (None, None))
        kw["size"] = (dp(cote), dp(cote))
        super().__init__(**kw)
        with self.canvas.before:
            self._c = Color(*couleur)
            self._r = RoundedRectangle(radius=[dp(cote * 0.28)])
        self.contenu = (Icone(icone_nom, (1, 1, 1, 1), int(cote * 0.5)) if icone_nom else
                        Label(text=texte or "", font_size=f"{max(9, int(cote * 0.26))}sp", bold=True, color=(1, 1, 1, 1)))
        self.add_widget(self.contenu)
        self.bind(pos=self._m, size=self._m)

    def _m(self, *_):
        self._r.pos, self._r.size = self.pos, self.size
        self.contenu.pos, self.contenu.size = self.pos, self.size

    def image(self, texture):
        """Remplace le fond par une vignette."""
        if texture is None:
            return
        self.canvas.before.clear()
        with self.canvas.before:
            Color(1, 1, 1, 1)
            self._r = RoundedRectangle(texture=texture, pos=self.pos, size=self.size, radius=[dp(12)])
        self.contenu.opacity = 0


class _TuileCategorie(ButtonBehavior, BoxLayout):
    def __init__(self, nom, icone_nom, couleur, compteur, **kw):
        super().__init__(orientation="vertical", spacing=dp(4), size_hint_y=None, height=dp(98), **kw)
        ligne = BoxLayout(size_hint_y=None, height=dp(58))
        ligne.add_widget(Widget())
        ligne.add_widget(_Pastille(couleur, icone_nom, cote=56))
        ligne.add_widget(Widget())
        self.add_widget(ligne)
        self.add_widget(Label(text=nom, font_size="11.5sp", bold=True, color=T.TEXT, size_hint_y=None, height=dp(16),
                              shorten=True, shorten_from="right"))
        self.lbl_n = Label(text=str(compteur), font_size="10.5sp", color=T.MUTED, size_hint_y=None, height=dp(14))
        self.add_widget(self.lbl_n)


class _Ligne(ButtonBehavior, BoxLayout):
    """Ligne de fichier : pastille / vignette, nom, taille et date, bouton ⋮ (ou case en mode sélection)."""

    def __init__(self, chemin, taille, date, type_, on_menu, **kw):
        super().__init__(size_hint_y=None, height=dp(64), padding=[dp(8), dp(7)], spacing=dp(12), opacity=0, **kw)
        Animation(opacity=1, d=0.18).start(self)
        self.chemin = chemin
        ext = FF.extension(chemin)
        if type_ == "audio":
            self.pastille = _Pastille((0.62, 0.80, 0.98, 1), "musique", cote=48)
        elif type_ in ("image", "video"):
            self.pastille = _Pastille(COULEURS[type_], ICONES[type_], cote=48)
        else:
            self.pastille = _Pastille(EXT_COULEUR.get(ext, (0.5, 0.52, 0.95, 1)), texte=(ext[:4] or "?").upper(), cote=48)
        self.coche = _Coche(pos_hint={"center_y": 0.5})
        self.add_widget(self.coche)
        self.coche.opacity, self.coche.size = 0, (0, dp(24))
        self.add_widget(self.pastille)
        textes = BoxLayout(orientation="vertical")
        for texte, taille_f, coul, va in ((Path(chemin).name, "13.5sp", T.TEXT, "bottom"),
                                          (f"{FF.taille_lisible(taille)}   {date_courte(date)}", "10.5sp", T.MUTED, "top")):
            lbl = Label(text=texte, font_size=taille_f, color=coul, halign="left", valign=va, shorten=True,
                        shorten_from="center")
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            textes.add_widget(lbl)
        self.add_widget(textes)
        self.menu = BoutonIcone("points", lambda *_: on_menu(chemin), T.MUTED, size=(dp(36), dp(36)),
                                pos_hint={"center_y": 0.5})
        self.add_widget(self.menu)

    def mode_selection(self, oui):
        self.coche.size = (dp(24), dp(24)) if oui else (0, dp(24))
        self.coche.opacity = 1 if oui else 0
        self.menu.opacity = 0 if oui else 1
        self.menu.disabled = oui

    def cocher(self, oui):
        self.coche.mettre(oui)


class _TuilePhoto(ButtonBehavior, Widget):
    """Vignette carrée d'une photo (grille serrée comme SHAREit)."""

    def __init__(self, chemin, cote, **kw):
        super().__init__(size_hint=(None, None), size=(cote, cote), opacity=0, **kw)
        Animation(opacity=1, d=0.2).start(self)
        self.chemin, self._img = chemin, None
        surface(self, T.CARD, rayon=3, contour=False)
        self.coche = _Coche()
        self.coche.opacity = 0
        self.add_widget(self.coche)
        self.bind(pos=self._m, size=self._m)

    def _m(self, *_):
        self.coche.pos = (self.right - dp(30), self.top - dp(30))
        if self._img is not None:
            self._img.pos, self._img.size = self.pos, self.size

    def mettre_texture(self, tex):
        if tex is None:
            return
        with self.canvas:
            Color(1, 1, 1, 1)
            self._img = RoundedRectangle(texture=tex, pos=self.pos, size=self.size, radius=[dp(2)])
        self._m()

    def mode_selection(self, oui):
        self.coche.opacity = 1 if oui else 0

    def cocher(self, oui):
        self.coche.mettre(oui)


class _CarteDossier(ButtonBehavior, BoxLayout):
    """Dossier de photos : couverture, nom, nombre (onglet DOSSIERS)."""

    def __init__(self, nom, nombre, **kw):
        super().__init__(orientation="vertical", spacing=dp(2), size_hint_y=None, height=dp(210), **kw)
        self.couverture = _Pastille(T.CARD, "image", cote=150)
        self.couverture.size_hint = (1, None)
        self.couverture.height = dp(150)
        self.add_widget(self.couverture)
        for texte, taille, coul, gras in ((nom, "13.5sp", T.TEXT, True), (str(nombre), "11sp", T.MUTED, False)):
            lbl = Label(text=texte, font_size=taille, color=coul, bold=gras, halign="left", valign="middle",
                        size_hint_y=None, height=dp(24), shorten=True, shorten_from="right")
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            self.add_widget(lbl)
        self.couverture.bind(size=lambda *_: None)

    def pastille_pleine(self):
        self.couverture.size = (self.width, dp(150))


class _Onglets(BoxLayout):
    """Rangée d'onglets soulignés (TOUT / DOSSIERS / REÇU...), défilante si besoin."""

    def __init__(self, noms, actif, action, **kw):
        super().__init__(size_hint_y=None, height=dp(40), **kw)
        sv = ScrollView(do_scroll_y=False, bar_width=0)
        rang = BoxLayout(size_hint_x=None, spacing=dp(4), padding=[dp(4), 0])
        rang.bind(minimum_width=rang.setter("width"))
        for n in noms:
            b = BoutonPro(text=n, size_hint_x=None, width=dp(max(70, 14 + 9 * len(n))), height=dp(36),
                          font_size="12.5sp", variante="primaire" if n == actif else "doux")
            b.bind(on_release=lambda _b, n=n: action(n))
            rang.add_widget(b)
        sv.add_widget(rang)
        self.add_widget(sv)


# ====================================================================== écran
class EcranBibliotheque(BoxLayout):
    def __init__(self, app, **kw):
        super().__init__(orientation="vertical", padding=[dp(10), dp(6), dp(10), 0], spacing=dp(6), **kw)
        self.app = app
        self.index, self.telechargements = {}, []
        self._scan_en_cours, self._scan_date = False, 0
        self.pile = ["accueil"]
        self.sous = {}                      # onglet actif par vue
        self.filtre, self._jeton = "", {"annule": False}
        self.mode_sel, self.selection, self._widgets = False, set(), {}
        self._ordre_courant = []            # chemins affichés (contexte de lecture / visionneuse)
        self._sale = False

        self.entete = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        self.b_retour = BoutonIcone("gauche", lambda *_: self.retour(), T.TEXT, size=(dp(40), dp(40)),
                                    pos_hint={"center_y": 0.5})
        self.titre = Label(text="Fichiers", font_size="19sp", bold=True, color=T.TEXT, halign="left", valign="middle")
        self.titre.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.b_cherche = BoutonIcone("recherche", lambda *_: self._basculer_recherche(), T.TEXT, size=(dp(40), dp(40)),
                                     pos_hint={"center_y": 0.5})
        self.b_select = BoutonIcone("coche", lambda *_: self._basculer_selection(), T.TEXT, size=(dp(40), dp(40)),
                                    pos_hint={"center_y": 0.5})
        self.entete.add_widget(self.b_retour)
        self.entete.add_widget(self.titre)
        self.entete.add_widget(self.b_cherche)
        self.entete.add_widget(self.b_select)
        self.add_widget(self.entete)

        self.recherche = champ("", "Rechercher des fichiers locaux")
        self.recherche.bind(text=self._sur_recherche)
        self.recherche.opacity, self.recherche.height = 0, 0
        self.recherche.disabled = True
        self.add_widget(self.recherche)

        self.defil = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.contenu = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        self.contenu.bind(minimum_height=self.contenu.setter("height"))
        self.defil.add_widget(self.contenu)
        self.add_widget(self.defil)

        self.barre_sel = BoxLayout(size_hint_y=None, height=0, spacing=dp(8), padding=[0, dp(4)], opacity=0)
        self.add_widget(self.barre_sel)
        self._afficher()

    # ------------------------------------------------------------ navigation
    @property
    def vue(self):
        return self.pile[-1]

    def ouvrir_vue(self, nom):
        self._quitter_selection()
        self.filtre = ""
        self.recherche.text = ""
        self.pile.append(nom)
        self._afficher()

    def retour(self):
        """Retour d'un écran ; retourne False si on est déjà à l'accueil (la touche retour change d'onglet)."""
        if self.mode_sel and self.vue != "convertisseur":
            self._quitter_selection()
            return True
        if self.recherche.opacity:
            self._basculer_recherche()
            return True
        if len(self.pile) > 1:
            self.pile.pop()
            self._afficher()
            return True
        return False

    def a_l_ouverture(self):
        if not self.index or time.time() - self._scan_date > 180:
            self.analyser()
        elif self._sale:
            self._afficher()

    def analyser(self, force=False):
        if self._scan_en_cours:
            return
        racine = RACINE if os.path.isdir(RACINE) else os.path.expanduser("~")
        self._scan_en_cours = True

        def tache():
            idx = scanner(racine)
            tel = scanner_telechargements(racine)
            Clock.schedule_once(lambda *_: self._fin_scan(idx, tel))
        threading.Thread(target=tache, daemon=True).start()

    def _fin_scan(self, idx, tel):
        self.index, self.telechargements = idx, tel
        self._scan_en_cours, self._scan_date, self._sale = False, time.time(), False
        self._afficher()

    # ------------------------------------------------------------ outils d'affichage
    def _lots(self, taches, par=PAR_LOT):
        jeton, pos = self._jeton, [0]

        def etape(_dt):
            if jeton["annule"]:
                return False
            for t in taches[pos[0]:pos[0] + par]:
                t()
            pos[0] += par
            return pos[0] < len(taches)
        if taches:
            Clock.schedule_interval(etape, 0)

    def _afficher(self, *_):
        self._jeton["annule"] = True
        self._jeton = {"annule": False}
        v = self.vue
        if not (v == "convertisseur" and self.sous.get("convertisseur") == "IMAGE EN PDF"):
            self._quitter_selection()
        self._widgets, self._ordre_courant = {}, []
        self.contenu.clear_widgets()
        self.defil.scroll_y = 1
        self.titre.text = ("Fichiers" if v == "accueil" else
                           TITRES.get(v, Path(v.split(":", 1)[1]).name if v.startswith("dossier:") else v))
        self.b_retour.opacity, self.b_retour.disabled = (0, True) if v == "accueil" else (1, False)
        self.b_cherche.opacity = 1
        self.b_select.opacity = 1 if v not in ("accueil", "convertisseur", "analyse", "corbeille") else 0
        if v == "accueil":
            self._vue_accueil()
        elif v in ("audio", "video", "document"):
            getattr(self, f"_vue_{v}")()
        elif v == "image":
            self._vue_images()
        elif v.startswith("dossier:"):
            self._vue_dossier(v.split(":", 1)[1])
        elif v == "telecharger":
            self._vue_telecharger()
        elif v == "convertisseur":
            self._vue_convertisseur()
        elif v == "analyse":
            self._vue_analyse()
        elif v == "corbeille":
            self._vue_corbeille()
        self._sale = False

    def _bandeau_acces(self):
        if acces_total_accorde():
            return
        carte = Carte(padding=dp(12), spacing=dp(8))
        carte.add_widget(Texte(text="Pour voir tous vos documents, audios et vidéos, autorisez l'accès à tous les "
                                    "fichiers, puis revenez ici.", color=T.MUTED, font_size="12sp"))
        ba = BoutonPro(text="Autoriser l'accès aux fichiers", variante="primaire")
        ba.bind(on_release=lambda *_: demander_acces_total())
        carte.add_widget(ba)
        self.contenu.add_widget(carte)

    def _vide(self, texte):
        self.contenu.add_widget(Texte(text=texte, color=T.MUTED, halign="center", size_hint_y=None, height=dp(90)))

    # ------------------------------------------------------------ accueil
    def _compte(self, t):
        return len(self.index.get(t, [])) if self.index else "…"

    def _vue_accueil(self):
        self._bandeau_acces()
        grille = GridLayout(cols=4, spacing=dp(2), size_hint_y=None, padding=[0, dp(4)])
        grille.bind(minimum_height=grille.setter("height"))
        corbeilles = len(corbeille.lister())
        for nom, ic, coul, cible, n in (
                ("Musiques", "musique", COULEURS["audio"], "audio", self._compte("audio")),
                ("Vidéos", "video", COULEURS["video"], "video", self._compte("video")),
                ("Photos", "image", COULEURS["image"], "image", self._compte("image")),
                ("Documents", "note", COULEURS["document"], "document", self._compte("document")),
                ("Convertisseur", "rotation", COULEURS["convertisseur"], "convertisseur", ""),
                ("Télécharger", "bas", COULEURS["telecharger"], "telecharger", len(self.telechargements) if self.index else "…"),
                ("Corbeille", "corbeille", COULEURS["corbeille"], "corbeille", corbeilles),
                ("Analyser", "info", COULEURS["analyse"], "analyse", "")):
            t = _TuileCategorie(nom, ic, coul, n)
            t.bind(on_release=lambda _w, c=cible: self.ouvrir_vue(c))
            grille.add_widget(t)
        carte = Carte(padding=[dp(8), dp(8)], spacing=0)
        carte.add_widget(grille)
        self.contenu.add_widget(carte)

        # mémoire de l'appareil
        st = Carte(padding=dp(14), spacing=dp(6))
        try:
            v = os.statvfs(RACINE if os.path.isdir(RACINE) else os.path.expanduser("~"))
            total, libre = v.f_blocks * v.f_frsize, v.f_bavail * v.f_frsize
            utilise = total - libre
            part = utilise / max(total, 1)
        except Exception:
            total = utilise = 0
            part = 0
        st.add_widget(Texte(text="Mémoire de l'appareil", bold=True, font_size="14sp"))
        barre = Widget(size_hint_y=None, height=dp(8))
        with barre.canvas:
            Color(*T.INPUT)
            fond = RoundedRectangle(radius=[dp(4)])
            Color(*(COULEURS["document"] if part > 0.85 else T.PRIMAIRE))
            avant = RoundedRectangle(radius=[dp(4)])

        def maj(w, *_):
            fond.pos, fond.size = w.pos, w.size
            avant.pos, avant.size = w.pos, (w.width * part, w.height)
        barre.bind(pos=maj, size=maj)
        st.add_widget(barre)
        rang = BoxLayout(size_hint_y=None, height=dp(24))
        rang.add_widget(Texte(text=f"{FF.taille_lisible(utilise)} / {FF.taille_lisible(total)}", color=T.MUTED,
                              font_size="12sp"))
        ba = BoutonPro(text="Analyser", variante="texte", size_hint_x=None, width=dp(100), height=dp(26),
                       font_size="12.5sp")
        ba.bind(on_release=lambda *_: self.ouvrir_vue("analyse"))
        rang.add_widget(ba)
        st.add_widget(rang)
        self.contenu.add_widget(st)

        # fichiers récents
        tout = [x for t in ("audio", "video", "image", "document") for x in self.index.get(t, [])]
        tout.sort(key=lambda x: -x[2])
        if tout:
            self.contenu.add_widget(Texte(text="FICHIERS RÉCENTS", bold=True, font_size="12.5sp", color=T.MUTED,
                                          size_hint_y=None, height=dp(26)))
            self._ordre_courant = [x[0] for x in tout[:10]]
            self._lots([lambda c=c, t=s, d=m: self._ajouter_ligne(c, t, d) for c, s, m in tout[:10]])
        elif self._scan_en_cours or not self.index:
            self._vide("Analyse du stockage…")

    # ------------------------------------------------------------ lignes et ouverture
    def _type_de(self, chemin):
        return FF.type_de(chemin) or "document"

    def _ajouter_ligne(self, chemin, taille, date, conteneur=None):
        t = self._type_de(chemin)
        ligne = _Ligne(chemin, taille, date, t, self._menu)
        ligne.bind(on_release=lambda *_: self._toucher(chemin))
        ligne.mode_selection(self.mode_sel)
        ligne.cocher(chemin in self.selection)
        self._widgets[chemin] = ligne
        (conteneur or self.contenu).add_widget(ligne)
        if t in ("image", "video"):
            self._vignette_pour(ligne.pastille, chemin)
        return ligne

    def _vignette_pour(self, widget, chemin):
        try:
            cle = (chemin, os.path.getmtime(chemin))
        except OSError:
            return
        if cle in _CACHE:
            widget.image(_CACHE[cle]) if hasattr(widget, "image") else widget.mettre_texture(_CACHE[cle])
            return

        def recu(donnees, w=widget, k=cle):
            tex = texture_depuis(donnees)
            memoriser(k, tex)
            if w.parent is not None:
                w.image(tex) if hasattr(w, "image") else w.mettre_texture(tex)
        FABRIQUE.demander(chemin, recu, self._jeton)

    def _toucher(self, chemin):
        if self.mode_sel:
            self._basculer_element(chemin)
        else:
            self._ouvrir(chemin)

    def _ouvrir(self, chemin, lire=True):
        from ui_apercu import ouvrir_apercu
        t = self._type_de(chemin)
        ordre = [c for c in self._ordre_courant if self._type_de(c) == t] or [chemin]
        if chemin not in ordre:
            ordre = [chemin]
        i = ordre.index(chemin)
        if t == "audio":
            debut = max(0, i - 100)
            fen = ouvrir_apercu(chemin, liste=ordre[debut:debut + 500], index=i - debut, lire=lire)
        elif t == "video":
            fen = ouvrir_apercu(chemin, liste=ordre[:300], index=min(i, 299))
        elif t == "image":
            fen = ouvrir_apercu(chemin, liste=ordre, index=i, on_supprime=self._apres_suppression)
        else:
            fen = ouvrir_apercu(chemin)
        if fen is None:
            self.titre.text = "Fichier introuvable"
        else:
            fen.bind(on_dismiss=lambda *_: self._sale and self._afficher())

    def _apres_suppression(self, chemin):
        for t, elems in self.index.items():
            self.index[t] = [x for x in elems if x[0] != chemin]
        self.telechargements = [x for x in self.telechargements if x[0] != chemin]
        self._sale = True

    # ------------------------------------------------------------ musiques
    def _vue_audio(self):
        self._bandeau_acces()
        onglet = self.sous.get("audio", "TOUS")
        elements = self._filtrer(self.index.get("audio", []))
        if onglet == "FAVORIS":
            fav = set(favoris.favoris())
            elements = [x for x in self.index.get("audio", []) if x[0] in fav]
        elif onglet == "LU RÉCEMMENT":
            rec = favoris.recents()
            dico = {x[0]: x for x in self.index.get("audio", [])}
            elements = [dico[c] for c in rec if c in dico]
        else:
            elements.sort(key=lambda x: -x[2])
        self.contenu.add_widget(_Onglets(["TOUS", "FAVORIS", "LU RÉCEMMENT", "LISTES"], onglet, self._choisir_onglet))
        if onglet == "LISTES":
            return self._vue_listes()
        if not elements:
            return self._vide("Aucun morceau." if self.index else "Analyse du stockage…")
        tete = BoxLayout(size_hint_y=None, height=dp(54), spacing=dp(10), padding=[dp(4), dp(4)])
        play = BoutonIcone("lecture", lambda *_: self._lire_liste(elements, melange=True), (1, 1, 1, 1),
                           size=(dp(44), dp(44)), pos_hint={"center_y": 0.5})
        with play.canvas.before:
            Color(0.18, 0.46, 0.96, 1)
            rond = RoundedRectangle(radius=[dp(22)])
        play.bind(pos=lambda w, v: setattr(rond, "pos", v), size=lambda w, v: setattr(rond, "size", v))
        tete.add_widget(play)
        lbl = Label(text=f"Tout mélanger  [color=9a95b5][size=12sp]({len(elements)} morceaux)[/size][/color]",
                    markup=True, font_size="15sp", bold=True, color=T.TEXT, halign="left", valign="middle")
        lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
        tete.add_widget(lbl)
        tout = BoutonPro(text="Tout lire", variante="doux", size_hint_x=None, width=dp(96), height=dp(36),
                         font_size="12.5sp")
        tout.bind(on_release=lambda *_: self._lire_liste(elements, melange=False))
        tete.add_widget(tout)
        self.contenu.add_widget(tete)
        self._ordre_courant = [x[0] for x in elements]
        self._lots([lambda c=c, t=s, d=m: self._ajouter_ligne(c, t, d) for c, s, m in elements])

    def _lire_liste(self, elements, melange):
        chemins = [x[0] for x in elements]
        if not chemins:
            return
        from ui_apercu import ouvrir_apercu
        if melange:
            random.shuffle(chemins)
            if not LECTEUR.aleatoire:
                LECTEUR.basculer_aleatoire()
        chemins = chemins[:500]
        ouvrir_apercu(chemins[0], liste=chemins, index=0, lire=True)

    def _vue_listes(self):
        courante = LECTEUR.liste
        if courante:
            b = BoutonPro(text=f"Enregistrer la file actuelle ({len(courante)} morceaux)", icone_nom="dossier_plus",
                          variante="primaire")
            b.bind(on_release=lambda *_: (favoris.enregistrer_liste("", courante), self._afficher()))
            self.contenu.add_widget(b)
        listes = favoris.listes()
        if not listes:
            return self._vide("Aucune liste de lecture. Lancez des morceaux, puis enregistrez la file.")
        for nom, chemins in listes.items():
            carte = Carte(padding=dp(12), spacing=dp(6))
            carte.add_widget(Texte(text=nom, bold=True, font_size="14.5sp"))
            carte.add_widget(Texte(text=f"{len(chemins)} morceaux", color=T.MUTED, font_size="11.5sp"))
            rang = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
            lire = BoutonPro(text="Lire", variante="primaire", icone_nom="lecture")
            lire.bind(on_release=lambda *_, c=chemins: self._lire_liste([(x, 0, 0) for x in c], False))
            sup = BoutonPro(text="Supprimer", variante="doux")
            sup.bind(on_release=lambda *_, n=nom: (favoris.supprimer_liste(n), self._afficher()))
            rang.add_widget(lire)
            rang.add_widget(sup)
            carte.add_widget(rang)
            self.contenu.add_widget(carte)

    def _choisir_onglet(self, nom):
        self.sous[self.vue] = nom
        self._afficher()

    def _filtrer(self, elements):
        f = self.filtre
        return [x for x in elements if not f or f in os.path.basename(x[0]).lower()]

    # ------------------------------------------------------------ vidéos et documents
    def _vue_video(self):
        self._bandeau_acces()
        elements = sorted(self._filtrer(self.index.get("video", [])), key=lambda x: -x[2])
        if not elements:
            return self._vide("Aucune vidéo." if self.index else "Analyse du stockage…")
        self._ordre_courant = [x[0] for x in elements]
        self._lots([lambda c=c, t=s, d=m: self._ajouter_ligne(c, t, d) for c, s, m in elements])

    def _vue_document(self):
        self._bandeau_acces()
        tous = self._filtrer(self.index.get("document", []))
        compte = {}
        for c, _s, _m in tous:
            e = FF.extension(c)
            compte[e] = compte.get(e, 0) + 1
        noms = ["RÉCENT(ES)", "TOUT"] + [e.upper() for e, _n in sorted(compte.items(), key=lambda kv: -kv[1])[:14]]
        onglet = self.sous.get("document", "TOUT")
        if onglet not in noms:
            onglet = "TOUT"
        self.contenu.add_widget(_Onglets(noms, onglet, self._choisir_onglet))
        if onglet == "RÉCENT(ES)":
            limite = time.time() - 30 * 86400
            elements = sorted([x for x in tous if x[2] >= limite], key=lambda x: -x[2])[:60]
        elif onglet == "TOUT":
            elements = sorted(tous, key=lambda x: -x[2])
        else:
            elements = sorted([x for x in tous if FF.extension(x[0]).upper() == onglet], key=lambda x: -x[2])
        if not elements:
            return self._vide("Aucun document." if self.index else "Analyse du stockage…")
        self._ordre_courant = [x[0] for x in elements]
        self._lots([lambda c=c, t=s, d=m: self._ajouter_ligne(c, t, d) for c, s, m in elements])

    def _vue_telecharger(self):
        self._bandeau_acces()
        elements = sorted(self._filtrer(self.telechargements), key=lambda x: -x[2])
        if not elements:
            return self._vide("Le dossier Téléchargements est vide.")
        self._ordre_courant = [x[0] for x in elements]
        self._lots([lambda c=c, t=s, d=m: self._ajouter_ligne(c, t, d) for c, s, m in elements])

    # ------------------------------------------------------------ photos
    def _cote_photo(self):
        return (max(self.width - dp(20), dp(240)) - dp(4)) / 3

    def _vue_images(self):
        self._bandeau_acces()
        onglet = self.sous.get("image", "TOUT")
        self.contenu.add_widget(_Onglets(["TOUT", "DOSSIERS", "REÇU"], onglet, self._choisir_onglet))
        images = self._filtrer(self.index.get("image", []))
        if not images:
            return self._vide("Aucune photo." if self.index else "Analyse du stockage…")
        if onglet == "DOSSIERS":
            return self._grille_dossiers(images)
        if onglet == "REÇU":
            images = [x for x in images if any(m in x[0].lower() for m in RECU)]
            if not images:
                return self._vide("Aucune photo reçue.")
        self._grille_par_jour(sorted(images, key=lambda x: -x[2]))

    def _grille_par_jour(self, images):
        cote = self._cote_photo()
        groupes, ordre = {}, []
        for x in images:
            j = libelle_jour(x[2])
            if j not in groupes:
                groupes[j] = []
                ordre.append(j)
            groupes[j].append(x)
        self._ordre_courant = [x[0] for x in images]
        taches = []
        for j in ordre:
            elems = groupes[j]
            en_tete = Label(text=f"{j}  [color=9a95b5]({len(elems)})[/color]", markup=True, font_size="14.5sp",
                            bold=True, color=T.TEXT, halign="left", valign="middle", size_hint_y=None, height=dp(34))
            en_tete.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
            self.contenu.add_widget(en_tete)
            g = GridLayout(cols=3, spacing=dp(2), size_hint_y=None, row_force_default=True, row_default_height=cote)
            lignes = -(-len(elems) // 3)
            g.height = lignes * cote + max(0, lignes - 1) * dp(2)
            self.contenu.add_widget(g)
            for c, _s, _m in elems:
                taches.append(lambda c=c, g=g: self._ajouter_tuile(g, c, cote))
        self._lots(taches, par=12)

    def _ajouter_tuile(self, grille, chemin, cote):
        t = _TuilePhoto(chemin, cote)
        t.bind(on_release=lambda *_: self._toucher(chemin))
        t.mode_selection(self.mode_sel)
        t.cocher(chemin in self.selection)
        self._widgets[chemin] = t
        grille.add_widget(t)
        self._vignette_pour(t, chemin)

    def _grille_dossiers(self, images):
        dossiers = {}
        for x in sorted(images, key=lambda x: -x[2]):
            dossiers.setdefault(os.path.dirname(x[0]), []).append(x)
        g = GridLayout(cols=2, spacing=dp(12), size_hint_y=None, padding=[dp(4), dp(8)])
        g.bind(minimum_height=g.setter("height"))
        self.contenu.add_widget(g)
        cote = (max(self.width - dp(20), dp(240)) - dp(28)) / 2
        taches = []
        for d, elems in sorted(dossiers.items(), key=lambda kv: -len(kv[1])):
            def ajouter(d=d, elems=elems):
                carte = _CarteDossier(os.path.basename(d) or "Stockage", len(elems))
                carte.couverture.size = (cote, dp(150))
                carte.bind(on_release=lambda *_: self.ouvrir_vue("dossier:" + d))
                g.add_widget(carte)
                self._vignette_pour(carte.couverture, elems[0][0])
            taches.append(ajouter)
        self._lots(taches, par=4)

    def _vue_dossier(self, dossier):
        images = sorted([x for x in self._filtrer(self.index.get("image", [])) if os.path.dirname(x[0]) == dossier],
                        key=lambda x: -x[2])
        if not images:
            return self._vide("Dossier vide.")
        cote = self._cote_photo()
        g = GridLayout(cols=3, spacing=dp(2), size_hint_y=None, row_force_default=True, row_default_height=cote)
        lignes = -(-len(images) // 3)
        g.height = lignes * cote + max(0, lignes - 1) * dp(2)
        self.contenu.add_widget(g)
        self._ordre_courant = [x[0] for x in images]
        self._lots([lambda c=c, g=g: self._ajouter_tuile(g, c, cote) for c, _s, _m in images], par=12)

    # ------------------------------------------------------------ convertisseur
    def _vue_convertisseur(self):
        onglet = self.sous.get("convertisseur", "PDF EN IMAGE")
        self.contenu.add_widget(_Onglets(["PDF EN IMAGE", "IMAGE EN PDF"], onglet, self._choisir_onglet))
        self.etat_conv = Texte(text="", color=T.MUTED, font_size="12sp", size_hint_y=None, height=dp(34))
        self.contenu.add_widget(self.etat_conv)
        if onglet == "PDF EN IMAGE":
            pdfs = sorted([x for x in self.index.get("document", []) if FF.extension(x[0]) == "pdf"],
                          key=lambda x: -x[2])
            if not pdfs:
                return self._vide("Aucun PDF trouvé." if self.index else "Analyse du stockage…")
            for c, s, m in pdfs[:120]:
                self.contenu.add_widget(self._ligne_conversion(c, s, m))
        else:
            self.mode_sel, self.selection = True, set()
            images = sorted(self.index.get("image", []), key=lambda x: -x[2])[:300]
            if not images:
                return self._vide("Aucune photo." if self.index else "Analyse du stockage…")
            self.contenu.add_widget(Texte(text="Touchez les images à mettre dans le PDF, dans l'ordre voulu.",
                                          color=T.MUTED, font_size="12sp", size_hint_y=None, height=dp(22)))
            cote = self._cote_photo()
            g = GridLayout(cols=3, spacing=dp(2), size_hint_y=None, row_force_default=True, row_default_height=cote)
            lignes = -(-len(images) // 3)
            g.height = lignes * cote + max(0, lignes - 1) * dp(2)
            self.contenu.add_widget(g)
            self._lots([lambda c=c, g=g: self._ajouter_tuile(g, c, cote) for c, _s, _m in images], par=12)
            self._barre_creation_pdf()

    def _ligne_conversion(self, chemin, taille, date):
        ligne = BoxLayout(size_hint_y=None, height=dp(64), padding=[dp(8), dp(7)], spacing=dp(12))
        ligne.add_widget(_Pastille(EXT_COULEUR["pdf"], texte="PDF", cote=48))
        textes = BoxLayout(orientation="vertical")
        for texte, tf, coul, va in ((Path(chemin).name, "13.5sp", T.TEXT, "bottom"),
                                    (f"{FF.taille_lisible(taille)}   {date_courte(date)}", "10.5sp", T.MUTED, "top")):
            lbl = Label(text=texte, font_size=tf, color=coul, halign="left", valign=va, shorten=True,
                        shorten_from="center")
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            textes.add_widget(lbl)
        ligne.add_widget(textes)
        b = BoutonPro(text="CONVERTIR", variante="doux", size_hint_x=None, width=dp(110), height=dp(38),
                      font_size="12sp")
        b.bind(on_release=lambda *_: self._convertir_pdf(chemin))
        ligne.add_widget(b)
        return ligne

    def _convertir_pdf(self, chemin):
        self.etat_conv.text, self.etat_conv.color = f"Conversion de {Path(chemin).name}…", T.MUTED

        def progres(i, n):
            Clock.schedule_once(lambda *_: setattr(self.etat_conv, "text", f"Page {i} / {n}…"))

        def tache():
            ok, msg, _d = O.pdf_vers_images(chemin, dict(self.app.params_app), progres)
            Clock.schedule_once(lambda *_: (setattr(self.etat_conv, "text", msg),
                                            setattr(self.etat_conv, "color", T.OK if ok else T.WARN)))
        threading.Thread(target=tache, daemon=True).start()

    def _barre_creation_pdf(self):
        self.barre_sel.clear_widgets()
        self.b_pdf = BoutonPro(text="Créer le PDF (0)", variante="primaire", height=dp(46))
        self.b_pdf.bind(on_release=lambda *_: self._creer_pdf())
        self.barre_sel.add_widget(self.b_pdf)
        self.barre_sel.height, self.barre_sel.opacity = dp(54), 1

    def _creer_pdf(self):
        chemins = [c for c in self._ordre_selection if c in self.selection]
        if not chemins:
            self.etat_conv.text, self.etat_conv.color = "Choisissez au moins une image.", T.WARN
            return
        self.etat_conv.text, self.etat_conv.color = "Création du PDF…", T.MUTED

        def tache():
            ok, msg, _p = O.images_vers_pdf(chemins, dict(self.app.params_app))
            Clock.schedule_once(lambda *_: (setattr(self.etat_conv, "text", msg),
                                            setattr(self.etat_conv, "color", T.OK if ok else T.WARN)))
        threading.Thread(target=tache, daemon=True).start()

    # ------------------------------------------------------------ analyse
    def _vue_analyse(self):
        if not self.index:
            return self._vide("Analyse du stockage…")
        carte = Carte(padding=dp(14), spacing=dp(8))
        carte.add_widget(Texte(text="Occupation par catégorie", bold=True, font_size="14.5sp"))
        sommes = {t: sum(x[1] for x in self.index.get(t, [])) for t in ("audio", "video", "image", "document")}
        maxi = max(sommes.values()) or 1
        for t, s in sorted(sommes.items(), key=lambda kv: -kv[1]):
            rang = BoxLayout(size_hint_y=None, height=dp(30), spacing=dp(8))
            rang.add_widget(Label(text=TITRES[t], font_size="12sp", color=T.TEXT, size_hint_x=None, width=dp(84),
                                  halign="left", valign="middle"))
            barre = Widget()
            with barre.canvas:
                Color(*COULEURS[t])
                r = RoundedRectangle(radius=[dp(4)])
            barre.bind(pos=lambda w, v, r=r: setattr(r, "pos", (w.x, w.y + dp(8))),
                       size=lambda w, v, r=r, p=s / maxi: setattr(r, "size", (max(dp(4), w.width * p), dp(14))))
            rang.add_widget(barre)
            rang.add_widget(Label(text=FF.taille_lisible(s), font_size="11.5sp", color=T.MUTED, size_hint_x=None,
                                  width=dp(70)))
            carte.add_widget(rang)
        self.contenu.add_widget(carte)
        self.contenu.add_widget(Texte(text="LES PLUS GROS FICHIERS", bold=True, font_size="12.5sp", color=T.MUTED,
                                      size_hint_y=None, height=dp(26)))
        gros = sorted([x for t in sommes for x in self.index.get(t, [])], key=lambda x: -x[1])[:25]
        self._ordre_courant = [x[0] for x in gros]
        self._lots([lambda c=c, t=s, d=m: self._ajouter_ligne(c, t, d) for c, s, m in gros])

    # ------------------------------------------------------------ corbeille
    def _vue_corbeille(self):
        try:
            corbeille.purger_anciens()
        except Exception:
            pass
        elements = corbeille.lister()
        self.titre.text = f"Corbeille  ({len(elements)})"
        if not elements:
            return self._vide("La corbeille est vide.\nLes fichiers supprimés y restent "
                              f"{corbeille.DUREE_JOURS} jours.")
        self.contenu.add_widget(Texte(
            text=f"{FF.taille_lisible(corbeille.taille_totale())} — effacés pour de bon après "
                 f"{corbeille.DUREE_JOURS} jours", color=T.MUTED, font_size="11.5sp", size_hint_y=None, height=dp(24)))
        b_vider = BoutonPro(text="Vider la corbeille", variante="danger", icone_nom="corbeille")
        b_vider.bind(on_release=lambda *_: self._confirmer(
            "Vider la corbeille ?", "Les fichiers seront effacés définitivement.",
            lambda: (corbeille.vider(), self._afficher())))
        self.contenu.add_widget(b_vider)
        self._lots([lambda e=e: self.contenu.add_widget(self._carte_corbeille(e)) for e in elements], par=6)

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
        self._scan_date = 0
        self._afficher()
        self.titre.text = msg if not ok else self.titre.text

    # ------------------------------------------------------------ recherche
    def _basculer_recherche(self):
        if self.recherche.opacity:
            self.recherche.text = ""
            self.recherche.opacity, self.recherche.height, self.recherche.disabled = 0, 0, True
            self.filtre = ""
            self._afficher()
        else:
            self.recherche.opacity, self.recherche.height, self.recherche.disabled = 1, dp(44), False
            self.recherche.focus = True

    def _sur_recherche(self, _w, texte):
        self.filtre = texte.strip().lower()
        Clock.unschedule(self._lancer_recherche)
        Clock.schedule_once(self._lancer_recherche, 0.3)

    def _lancer_recherche(self, *_):
        if self.vue == "accueil":
            self._afficher_resultats()
        else:
            self._afficher()

    def _afficher_resultats(self):
        """Recherche sur l'accueil : tous les fichiers dont le nom contient le texte."""
        self._jeton["annule"] = True
        self._jeton = {"annule": False}
        self.contenu.clear_widgets()
        if not self.filtre:
            return self._afficher()
        res = [x for t in ("audio", "video", "image", "document") for x in self.index.get(t, [])
               if self.filtre in os.path.basename(x[0]).lower()]
        res.sort(key=lambda x: -x[2])
        self.contenu.add_widget(Texte(text=f"{len(res)} résultat(s)", color=T.MUTED, font_size="12sp",
                                      size_hint_y=None, height=dp(24)))
        self._ordre_courant = [x[0] for x in res[:100]]
        self._lots([lambda c=c, t=s, d=m: self._ajouter_ligne(c, t, d) for c, s, m in res[:100]])

    # ------------------------------------------------------------ sélection multiple
    @property
    def _ordre_selection(self):
        return getattr(self, "_ordre_sel", [])

    def _basculer_selection(self):
        if self.mode_sel:
            self._quitter_selection()
            return
        self.mode_sel, self.selection, self._ordre_sel = True, set(), []
        for w in self._widgets.values():
            w.mode_selection(True)
        self._maj_barre_selection()

    def _quitter_selection(self):
        self.mode_sel, self.selection, self._ordre_sel = False, set(), []
        for w in self._widgets.values():
            w.mode_selection(False)
            w.cocher(False)
        self.barre_sel.clear_widgets()
        self.barre_sel.height, self.barre_sel.opacity = 0, 0

    def _basculer_element(self, chemin):
        if chemin in self.selection:
            self.selection.discard(chemin)
            if chemin in self._ordre_sel:
                self._ordre_sel.remove(chemin)
        else:
            self.selection.add(chemin)
            self._ordre_sel = getattr(self, "_ordre_sel", []) + [chemin]
        w = self._widgets.get(chemin)
        if w:
            w.cocher(chemin in self.selection)
        self._maj_barre_selection()

    def _maj_barre_selection(self):
        n = len(self.selection)
        if self.vue == "convertisseur":
            self.b_pdf.text = f"Créer le PDF ({n})"
            return
        self.barre_sel.clear_widgets()
        self.barre_sel.height, self.barre_sel.opacity = dp(54), 1
        for texte, var, action in ((f"Partager ({n})", "doux", self._partager_selection),
                                   (f"Corbeille ({n})", "danger", self._corbeille_selection),
                                   ("Annuler", None, self._quitter_selection)):
            b = BoutonPro(text=texte, variante=var, height=dp(46), font_size="12.5sp")
            b.bind(on_release=lambda *_, a=action: a())
            self.barre_sel.add_widget(b)

    def _partager_selection(self):
        if not self.selection:
            return
        try:
            import partage_android
            ok, msg = partage_android.partager(sorted(self.selection))
        except Exception as e:
            ok, msg = False, str(e)
        self.titre.text = msg[:40]

    def _corbeille_selection(self):
        n_ok, derniere = 0, ""
        for c in list(self.selection):
            ok, msg = corbeille.mettre(c)
            if ok:
                n_ok += 1
                self._apres_suppression(c)
            else:
                derniere = msg
        self._quitter_selection()
        self._afficher()
        if derniere:
            self._info("Corbeille", f"{n_ok} fichier(s) déplacé(s).\n{derniere}")

    # ------------------------------------------------------------ menu d'un fichier (⋮)
    def _info(self, titre, texte):
        box = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        box.add_widget(Texte(text=texte, color=T.MUTED, halign="center"))
        pop = Popup(title=titre, content=box, size_hint=(0.88, None), height=dp(230))
        b = BoutonPro(text="OK", variante="primaire", height=dp(44), size_hint_y=None)
        b.bind(on_release=lambda *_: pop.dismiss())
        box.add_widget(b)
        pop.open()

    def _menu(self, chemin):
        type_ = self._type_de(chemin)
        formats = O.FORMATS_SORTIE.get(type_, O.FORMATS_SORTIE["document"])
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        try:
            taille = os.path.getsize(chemin)
        except OSError:
            taille = 0
        box.add_widget(Texte(text=f"{FF.taille_lisible(taille)}  •  {FF.extension(chemin).upper()}  •  "
                                  f"{os.path.dirname(chemin)}", color=T.MUTED, font_size="11.5sp"))
        etat = Texte(text="", font_size="12sp", color=T.MUTED)
        pop = Popup(title=Path(chemin).name, content=box, size_hint=(0.94, None),
                    height=dp(560 if type_ == "audio" else 510))

        def lancer(nom_action, fmt=None):
            etat.text, etat.color = "Travail en cours…", T.MUTED

            def tache():
                try:
                    ok, msg, sortie = O.action(type_ if type_ in O.FORMATS_SORTIE else "document", nom_action, chemin,
                                               fmt, dict(self.app.params_app))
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
                        self._sale = True
                except OSError:
                    pass

        b = BoutonPro(text="Lire" if type_ == "audio" else "Ouvrir", icone_nom="lecture" if type_ == "audio" else "oeil",
                      variante="primaire")
        b.bind(on_release=lambda *_: (pop.dismiss(), self._ouvrir(chemin)))
        box.add_widget(b)
        if type_ == "audio":
            b_file = BoutonPro(text="Ajouter à la file d'attente", icone_nom="plus")

            def ajouter(*_):
                LECTEUR.ajouter([chemin])
                etat.text, etat.color = "Ajouté à la file d'attente.", T.OK
            b_file.bind(on_release=ajouter)
            box.add_widget(b_file)
            b_fav = BoutonPro(text="Retirer des favoris" if favoris.est_favori(chemin) else "Ajouter aux favoris",
                              icone_nom="coeur")

            def fav(*_):
                oui = favoris.basculer_favori(chemin)
                b_fav.text = "Retirer des favoris" if oui else "Ajouter aux favoris"
            b_fav.bind(on_release=fav)
            box.add_widget(b_fav)
        rang = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        for texte, nom in (("Réparer", "reparer"), ("Alléger", "alleger")):
            bx = BoutonPro(text=texte)
            bx.bind(on_release=lambda *_, n=nom: lancer(n))
            rang.add_widget(bx)
        box.add_widget(rang)
        conv = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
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
            self._apres_suppression(chemin)
            self._afficher()
        else:
            self._info("Suppression impossible", msg)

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
