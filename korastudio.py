"""KoraStudio 2.0 — OmniMath (compte développeur : fazad-colab).

Convertisseur photo / audio / vidéo + notes PDF, 100 % hors ligne.
Interface Kivy ; tout le traitement est dans moteur_korastudio.py.
"""
import os
import random

try:
    import compat_android  # noqa: F401  (répare fontTools sur téléphone)
except ImportError:
    pass
import PIL
import threading
from io import BytesIO
from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.graphics.transformation import Matrix
from kivy.metrics import dp
from kivy.resources import resource_find
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image as KivyImage
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.popup import Popup
from kivy.uix.progressbar import ProgressBar
from kivy.uix.scatter import Scatter
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.spinner import Spinner
from kivy.uix.stencilview import StencilView
from kivy.uix.switch import Switch
from kivy.uix.textinput import TextInput

from moteur_korastudio import (
    COULEURS_RAPIDES, DEFAULT_CONFIG, EXT_IMAGES, EXT_MEDIA, FILTRES,scanner_document_parfait, photos_scannees_vers_pdf, FONDS_MODES, FORMATS_20,
    FORMATS_AUDIO, FORMATS_VIDEO, FREQUENCES, MODELES_PDF, SYMBOLES_MATHS, TAILLES_PRESET,
    charger_config, charger_ou_reparer_image, construire_resultat, convertir_media_hors_ligne,
    couper_media, decouper_en_morceaux, detecter_format_reel, dimensions_finales, diagnostic_fond, dossier_temp,
    definir_fond_utilisateur, duree_media, enregistrer_log, encoder_image, exporter_pdf_notes,
    extraire_images_video, ffmpeg_disponible, fmt_octets, fmt_temps, generer_signature, hex_vers_rgb,
    infos_fichier, lire_log, lire_signature, nom_final, nettoyer_temp, parse_temps, photos_vers_pdf,
    preparer_assets, reparer_image, retirer_fond_utilisateur, sauvegarder_config, sur_damier,
    traiter_image, vider_log, creer_collage, generer_pack_icones, images_vers_anime,
)
from maths_manuscrit import trouver_police
from scanner_fidele import (DESCRIPTIONS_MODES, MODES_SCAN, PAGES_SCAN, POIDS_SCAN, POLICES_SCAN, SORTIES_SCAN,
                            apercu_scan, ocr_disponible, scanner_document, trouver_coins)
from scanner_fidele import _tourner as tourner_page
from parametres_omnimath import (
    OMNIMATH_META, PARAMETRES_DEFAUT, charger_parametres_app, sauvegarder_parametres_app,
)

# --------------------------------------------------------------------------- thème

class T:
    """Palette courante ; appliquer_theme() la bascule clair / sombre."""
    BASE = (0.03, 0.02, 0.06, 1)
    CARD = (0.07, 0.06, 0.12, 0.50)
    INPUT = (0.05, 0.04, 0.08, 0.90)
    BTN = (0.18, 0.15, 0.28, 0.94)
    ACTIVE = (0.38, 0.22, 0.68, 0.97)
    OK = (0.14, 0.62, 0.42, 0.96)
    WARN = (0.76, 0.20, 0.26, 0.96)
    TEXT = (0.96, 0.96, 0.99, 1)
    MUTED = (0.78, 0.76, 0.86, 1)
    TIP = (0.95, 0.80, 0.35, 1)


def appliquer_theme(sombre):
    if sombre:
        T.BASE, T.CARD, T.INPUT = (0.03, 0.02, 0.06, 1), (0.07, 0.06, 0.12, 0.50), (0.05, 0.04, 0.08, 0.90)
        T.BTN, T.ACTIVE = (0.18, 0.15, 0.28, 0.94), (0.38, 0.22, 0.68, 0.97)
        T.TEXT, T.MUTED, T.TIP = (0.96, 0.96, 0.99, 1), (0.78, 0.76, 0.86, 1), (0.95, 0.80, 0.35, 1)
    else:
        T.BASE, T.CARD, T.INPUT = (0.94, 0.93, 0.98, 1), (1, 1, 1, 0.60), (1, 1, 1, 0.96)
        T.BTN, T.ACTIVE = (0.50, 0.40, 0.76, 0.96), (0.33, 0.17, 0.62, 0.98)
        T.TEXT, T.MUTED, T.TIP = (0.08, 0.07, 0.14, 1), (0.34, 0.32, 0.45, 1), (0.62, 0.38, 0.0, 1)


def _f(valeur, defaut):
    try:
        return float(valeur)
    except Exception:
        return defaut


# --------------------------------------------------------------------------- astuces

ASTUCES = {
    "scanner": [
        "Posez la feuille à plat, bien éclairée : KoraStudio redresse et rogne la page tout seul.",
        "« Texte retapé » réécrit le sujet en vrai texte PDF : parfait avant de l'imprimer.",
        "Les photos HEIC (iPhone, Samsung récents) sont acceptées comme les JPG et PNG.",
        "Touchez Aperçu pour vérifier la première page avant de créer tout le document.",
        "Les maths tapées (x^2, sqrt(x), pi) deviennent des symboles : x², √x, π.",
        "Utilisez la flèche pour réordonner les pages avant de créer le PDF.",
    ],
    "photo": [
        "Filtre « Document » : idéal pour photographier cahiers, tableaux et corrigés.",
        "Indiquez une taille cible en Ko pour envoyer vos photos légères sur WhatsApp.",
        "Gardez les proportions activées pour ne jamais déformer une photo.",
        "L'option EXIF retire la position GPS avant de partager une photo.",
        "L'aperçu en direct montre le résultat : essayez les filtres sans rien enregistrer.",
        "Touchez « Plein écran / zoom » pour inspecter chaque détail avant de convertir.",
        "Supprimer le fond fonctionne mieux sur un fond uni : réglez la tolérance.",
        "Chaque fichier créé porte _korastudio et une signature interne vérifiable dans Outils.",
        "Par défaut, une copie est créée : l'original reste intact.",
    ],
    "media": [
        "Sans FFmpeg : vidéo vers images, vidéo vers audio M4A et découpe MP4 marchent grâce à Android.",
        "Vidéo vers audio : extrayez la voix d'un cours enregistré en MP3.",
        "Découpage précis : tapez 1500ms ou 0:01.500, au millième de seconde.",
        "Vidéo vers images : une image toutes les 100 ms pour animer un jeu ou une application.",
    ],
    "pdf": [
        "Touchez un symbole pour l'insérer à l'endroit du curseur.",
        "Utilisez un modèle (fiche de cours, exercice corrigé) pour gagner du temps.",
        "Votre brouillon est enregistré automatiquement.",
    ],
    "outils": [
        "Le créateur d'icônes produit tous les formats Android et Play Store depuis une seule image.",
        "Collage et GIF animé utilisent les photos importées dans l'onglet Photos, dans l'ordre de la liste.",
        "Photos vers PDF : transformez vos photos de cours en un seul document.",
        "Les préréglages configurent format, taille et qualité en un seul geste.",
    ],
    "reglages": [
        "Réglez l'opacité du fond pour mieux lire les textes.",
        "Tout reste sur votre téléphone : aucune photo n'est envoyée sur Internet.",
        "Le dossier d'export s'applique aux photos, audio, vidéo et PDF.",
    ],
}

PRESETS = {
    "Icône Play Store 512": dict(format_cible="PNG", taille_preset="512x512", garder_ratio=False, fond_transparence="RGBA"),
    "Photo d'identité": dict(format_cible="JPG", taille_preset="413x531", garder_ratio=False, fond_transparence="Blanc"),
    "Statut WhatsApp": dict(format_cible="JPG", taille_preset="1080x1920", garder_ratio=True, taille_cible_ko="600"),
    "Post carré 1080": dict(format_cible="JPG", taille_preset="1080x1080", garder_ratio=True),
    "Autocollant (fond supprimé)": dict(format_cible="PNG", taille_preset="512x512", garder_ratio=True, fond_mode="Supprimer le fond"),
    "Photo sur fond blanc": dict(format_cible="JPG", fond_mode="Fond de couleur", fond_couleur="#FFFFFF"),
    "Léger (< 200 Ko)": dict(format_cible="JPG", taille_preset="1920x1080", garder_ratio=True, taille_cible_ko="200"),
    "Document net": dict(format_cible="JPG", filtre="Document", taille_cible_ko="400"),
}


# --------------------------------------------------------------------------- widgets de base

class Texte(Label):
    """Label qui retourne à la ligne et ajuste sa hauteur tout seul."""

    def __init__(self, **kw):
        kw.setdefault("color", T.TEXT)
        kw.setdefault("halign", "left")
        kw.setdefault("size_hint_y", None)
        kw.setdefault("font_size", "14sp")
        super().__init__(**kw)
        self.bind(width=self._w, texture_size=self._h)

    def _w(self, *_):
        self.text_size = (self.width, None)

    def _h(self, *_):
        self.height = max(dp(22), self.texture_size[1] + dp(6))


class Carte(BoxLayout):
    """Carte translucide à hauteur automatique."""

    def __init__(self, titre="", auto=True, **kw):
        kw.setdefault("orientation", "vertical")
        kw.setdefault("padding", dp(12))
        kw.setdefault("spacing", dp(8))
        kw.setdefault("size_hint_y", None)
        super().__init__(**kw)
        with self.canvas.before:
            Color(*T.CARD)
            self._bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(16)])
        self.bind(pos=self._maj, size=self._maj)
        if auto:
            self.bind(minimum_height=self.setter("height"))
        if titre:
            self.add_widget(Texte(text=titre, bold=True, font_size="16sp"))

    def _maj(self, *_):
        self._bg.pos, self._bg.size = self.pos, self.size


class CarteRepliable(Carte):
    """Carte dont le contenu se déplie au toucher : allège les écrans chargés."""

    def __init__(self, titre="", ouverte=False, **kw):
        super().__init__(titre="", **kw)
        self._corps, self._ouverte, self._titre = [], bool(ouverte), titre
        self._entete = BoutonPro(text="", bg=(0, 0, 0, 0.22), height=dp(40))
        self._entete.halign, self._entete.valign = "left", "middle"
        self._entete.bind(size=lambda w, s: setattr(w, "text_size", (s[0] - dp(12), s[1])),
                          on_press=self.basculer)
        self._maj_titre()
        super().add_widget(self._entete)

    def _maj_titre(self):
        self._entete.text = ("-   " if self._ouverte else "+   ") + self._titre

    def add_widget(self, widget, *a, **k):
        if not hasattr(self, "_corps") or widget is getattr(self, "_entete", None):
            return super().add_widget(widget, *a, **k)
        self._corps.append(widget)
        if self._ouverte:
            super().add_widget(widget, *a, **k)

    def basculer(self, *_):
        self._ouverte = not self._ouverte
        for w in self._corps:
            if self._ouverte:
                super().add_widget(w)
            else:
                self.remove_widget(w)
        self._maj_titre()


class BoutonPro(Button):
    def __init__(self, bg=None, **kw):
        kw.setdefault("size_hint_y", None)
        kw.setdefault("height", dp(46))
        super().__init__(**kw)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        self.color = (1, 1, 1, 1)
        self.bold = True
        self.font_size = "14sp"
        self._bg = bg or T.BTN
        with self.canvas.before:
            self._c = Color(*self._bg)
            self._r = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(12)])
        self.bind(pos=self._maj, size=self._maj, state=self._etat)

    def set_bg(self, bg):
        self._bg = bg
        self._c.rgba = bg

    def _etat(self, *_):
        r, g, b, a = self._bg
        self._c.rgba = (min(1, r + .15), min(1, g + .15), min(1, b + .15), a) if self.state == "down" else self._bg

    def _maj(self, *_):
        self._r.pos, self._r.size = self.pos, self.size


def champ(texte="", hint="", **kw):
    kw.setdefault("multiline", False)
    t = TextInput(
        text=str(texte), hint_text=hint, background_normal="", background_active="",
        background_color=T.INPUT, foreground_color=T.TEXT, hint_text_color=T.MUTED,
        cursor_color=T.ACTIVE, selection_color=(0.38, 0.22, 0.68, 0.4),
        padding=[dp(10), dp(11), dp(10), dp(8)], font_size="14sp", **kw,
    )
    return t


def liste(texte, valeurs, **kw):
    return Spinner(text=str(texte), values=valeurs, background_normal="", background_down="",
                   background_color=T.INPUT, color=T.TEXT, font_size="14sp", **kw)


def ligne(libelle, widget, h=44):
    r = BoxLayout(size_hint_y=None, height=dp(h), spacing=dp(8))
    r.add_widget(Texte(text=libelle, size_hint=(0.42, 1), font_size="13sp"))
    widget.size_hint_x = 0.58
    r.add_widget(widget)
    return r


def ligne_switch(libelle, actif):
    r = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
    r.add_widget(Texte(text=libelle, size_hint=(0.78, 1), font_size="13sp"))
    s = Switch(active=bool(actif), size_hint_x=0.22)
    r.add_widget(s)
    return r, s


def scroll_box():
    sv = ScrollView(do_scroll_x=False, bar_width=dp(3))
    box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10),
                    padding=(dp(2), dp(2), dp(2), dp(16)))
    box.bind(minimum_height=box.setter("height"))
    sv.add_widget(box)
    return sv, box


def image_contenue(**kw):
    im = KivyImage(**kw)
    if hasattr(KivyImage, "fit_mode"):
        im.fit_mode = "contain"
    else:
        im.allow_stretch = True
        im.keep_ratio = True
    return im


class SelecteurPopup(Popup):
    def __init__(self, titre, extensions, multi, callback, dossier_depart=None, **kw):
        super().__init__(title=titre, size_hint=(0.96, 0.9),
                         background_color=(0.06, 0.05, 0.10, 1), **kw)
        self.callback = callback
        exts = tuple(e.replace("*", "").lower() for e in extensions)
        box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(8))

        racine = "/storage/emulated/0"
        depart = dossier_depart if dossier_depart and os.path.isdir(dossier_depart) else (
            racine if os.path.isdir(racine) else os.path.expanduser("~"))

        raccourcis = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self.fc = FileChooserIconView(
            path=depart, multiselect=multi,
            filters=[lambda dossier, nom: nom.lower().endswith(exts)],
        )
        for nom, chemin in (("Téléch.", f"{racine}/Download"), ("Photos", f"{racine}/DCIM"),
                            ("Images", f"{racine}/Pictures"), ("Tout", racine)):
            if os.path.isdir(chemin):
                b = BoutonPro(text=nom, height=dp(40), font_size="12sp")
                b.bind(on_press=lambda _b, c=chemin: setattr(self.fc, "path", c))
                raccourcis.add_widget(b)
        if raccourcis.children:
            box.add_widget(raccourcis)
        box.add_widget(self.fc)

        bar = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        b_cancel = BoutonPro(text="Annuler", bg=T.WARN)
        b_cancel.bind(on_press=lambda *_: self.dismiss())
        b_ok = BoutonPro(text="Valider", bg=T.OK)
        b_ok.bind(on_press=self._ok)
        bar.add_widget(b_cancel)
        bar.add_widget(b_ok)
        box.add_widget(bar)
        self.content = box

    def _ok(self, *_):
        sel = list(self.fc.selection)
        dossier = self.fc.path
        self.dismiss()
        if sel:
            self.callback(sel, dossier)


def popup_texte(titre, texte):
    sv = ScrollView()
    lbl = Texte(text=texte, color=(0.95, 0.95, 0.98, 1), font_size="12sp")
    lbl.size_hint_y = None
    sv.add_widget(lbl)
    box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(8))
    box.add_widget(sv)
    p = Popup(title=titre, content=box, size_hint=(0.95, 0.85), background_color=(0.06, 0.05, 0.10, 1))
    b = BoutonPro(text="Fermer", bg=T.BTN)
    b.bind(on_press=lambda *_: p.dismiss())
    box.add_widget(b)
    p.open()
    return p


# --------------------------------------------------------------------------- application

class CadreImage(BoxLayout):
    """Cadre sombre contenant une image ; vide = rien d'affiché (plus de grand rectangle blanc)."""

    def __init__(self, **kw):
        super().__init__(**kw)
        with self.canvas.before:
            Color(0.02, 0.02, 0.05, 0.9)
            self._r = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(10)])
        self.bind(pos=self._maj, size=self._maj)
        self.img = image_contenue()
        self.img.opacity = 0
        self.add_widget(self.img)

    def _maj(self, *_):
        self._r.pos, self._r.size = self.pos, self.size

    def set_texture(self, tex):
        self.img.texture = tex
        self.img.opacity = 1 if tex is not None else 0


class ZoneClip(StencilView, FloatLayout):
    """Zone qui rogne ce qui dépasse quand on zoome."""


class ScatterZoom(Scatter):
    """Image déplaçable et zoomable à volonté : pincement au doigt, molette à la souris, double-tap = ajuster."""

    def __init__(self, **kw):
        kw.setdefault("do_rotation", False)
        kw.setdefault("scale_min", 0.2)
        kw.setdefault("scale_max", 100.0)
        kw.setdefault("auto_bring_to_front", False)
        kw.setdefault("size_hint", (None, None))
        super().__init__(**kw)
        self.rappel_ajuster = None

    def zoomer(self, facteur, ancre):
        nouveau = max(self.scale_min, min(self.scale_max, self.scale * facteur))
        f = nouveau / self.scale
        if abs(f - 1) > 1e-6:
            self.apply_transform(Matrix().scale(f, f, f), anchor=ancre)

    def on_touch_down(self, touch):
        if getattr(touch, "is_mouse_scrolling", False):
            if self.parent is not None and self.parent.collide_point(*touch.pos):
                self.zoomer(1.25 if touch.button == "scrolldown" else 1 / 1.25, touch.pos)
                return True
        if getattr(touch, "is_double_tap", False) and self.collide_point(*touch.pos) and self.rappel_ajuster:
            self.rappel_ajuster()
            return True
        return super().on_touch_down(touch)


class VisionneusePopup(ModalView):
    """Plein écran : bascule Actuelle / Résultat, zoom illimité, déplacement."""

    def __init__(self, app, quel, **kw):
        super().__init__(size_hint=(1, 1), background_color=(0, 0, 0, 0.97), auto_dismiss=False, **kw)
        self.app, self.sc, self.tex_taille = app, None, (1, 1)
        racine = BoxLayout(orientation="vertical", padding=dp(6), spacing=dp(6))
        haut = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(4))
        self.b_act = BoutonPro(text="Actuelle", font_size="12sp", height=dp(44))
        self.b_res = BoutonPro(text="Résultat", font_size="12sp", height=dp(44))
        b_fit = BoutonPro(text="Ajuster", font_size="12sp", height=dp(44))
        b_plus = BoutonPro(text="+", font_size="20sp", height=dp(44), size_hint_x=0.5)
        b_moins = BoutonPro(text="-", font_size="20sp", height=dp(44), size_hint_x=0.5)
        b_x = BoutonPro(text="Fermer", bg=T.WARN, font_size="12sp", height=dp(44))
        self.b_act.bind(on_press=lambda *_: self.afficher("actuelle"))
        self.b_res.bind(on_press=lambda *_: self.afficher("resultat"))
        b_fit.bind(on_press=lambda *_: self.ajuster())
        b_plus.bind(on_press=lambda *_: self._zoom(1.5))
        b_moins.bind(on_press=lambda *_: self._zoom(1 / 1.5))
        b_x.bind(on_press=lambda *_: self.dismiss())
        for b in (self.b_act, self.b_res, b_fit, b_plus, b_moins, b_x):
            haut.add_widget(b)
        self.lbl = Texte(text="Chargement…", font_size="12sp", color=(1, 1, 1, 1))
        self.zone = ZoneClip()
        racine.add_widget(haut)
        racine.add_widget(self.lbl)
        racine.add_widget(self.zone)
        racine.add_widget(Texte(text="Pincez pour zoomer, glissez pour déplacer, double-touchez pour ajuster.",
                                font_size="11sp", color=(0.8, 0.8, 0.9, 1)))
        self.add_widget(racine)
        self.zone.bind(size=lambda *_: Clock.schedule_once(lambda dt: self.ajuster(), 0))
        self._quel_initial = quel
        Clock.schedule_once(lambda dt: self.afficher(quel), 0.1)

    def afficher(self, quel):
        self.b_act.set_bg(T.ACTIVE if quel == "actuelle" else T.BTN)
        self.b_res.set_bg(T.ACTIVE if quel == "resultat" else T.BTN)
        self.lbl.text = "Calcul en cours…"
        Clock.schedule_once(lambda dt: self._charger(quel), 0.05)

    def _charger(self, quel):
        try:
            tex, texte = self.app._plein(quel)
        except Exception as e:
            self.lbl.text = f"Impossible d'afficher : {e}"
            return
        self.lbl.text = texte
        if self.sc is not None:
            self.zone.remove_widget(self.sc)
        self.tex_taille = tex.size
        self.img = KivyImage(texture=tex, size_hint=(None, None))
        self.sc = ScatterZoom()
        self.sc.rappel_ajuster = self.ajuster
        self.sc.add_widget(self.img)
        self.zone.add_widget(self.sc)
        self.ajuster()

    def ajuster(self):
        if self.sc is None or self.zone.width <= 0:
            return
        tw, th = self.tex_taille
        f = min(self.zone.width / tw, self.zone.height / th) * 0.98
        self.sc.transform = Matrix()
        self.sc.size = (tw * f, th * f)
        self.img.size = self.sc.size
        self.sc.center = self.zone.center

    def _zoom(self, f):
        if self.sc is not None:
            self.sc.zoomer(f, self.zone.center)


class CadrageCoins(FloatLayout):
    """Image + quadrilatère à quatre poignées : on glisse les coins sur ceux de la feuille."""

    def __init__(self, texture, coins, **kw):
        super().__init__(**kw)
        self.tex = texture
        self.coins = [list(c) for c in coins]
        self._actif = None
        self.bind(pos=self._dessiner, size=self._dessiner)

    def _rect(self):
        tw, th = self.tex.size
        e = min(self.width / tw, self.height / th)
        w, h = tw * e, th * e
        return self.x + (self.width - w) / 2, self.y + (self.height - h) / 2, w, h

    def _pos(self, c):
        x, y, w, h = self._rect()
        return x + c[0] * w, y + (1 - c[1]) * h

    def _dessiner(self, *_):
        if self.width <= 1 or self.height <= 1:
            return
        self.canvas.clear()
        x, y, w, h = self._rect()
        pts = [self._pos(c) for c in self.coins]
        with self.canvas:
            Color(1, 1, 1, 1)
            Rectangle(texture=self.tex, pos=(x, y), size=(w, h))
            Color(0.95, 0.80, 0.35, 1)
            Line(points=[v for p in pts for v in p], close=True, width=dp(1.8))
            for px, py in pts:
                Color(0.38, 0.22, 0.68, 0.85)
                Ellipse(pos=(px - dp(15), py - dp(15)), size=(dp(30), dp(30)))
                Color(1, 1, 1, 1)
                Line(circle=(px, py, dp(15)), width=dp(1.5))

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False
        d = [((self._pos(c)[0] - touch.x) ** 2 + (self._pos(c)[1] - touch.y) ** 2, i) for i, c in enumerate(self.coins)]
        dist, i = min(d)
        if dist <= dp(56) ** 2:
            self._actif = i
            touch.grab(self)
            return True
        return False

    def on_touch_move(self, touch):
        if touch.grab_current is self and self._actif is not None:
            x, y, w, h = self._rect()
            self.coins[self._actif] = [max(0.0, min(1.0, (touch.x - x) / w)),
                                       max(0.0, min(1.0, 1 - (touch.y - y) / h))]
            self._dessiner()
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if touch.grab_current is self:
            touch.ungrab(self)
            self._actif = None
            return True
        return super().on_touch_up(touch)


class NomPopup(Popup):
    """Demande le nom du fichier ; « _korastudio » est toujours ajouté."""

    def __init__(self, titre, defaut, ext, multi, callback, **kw):
        super().__init__(title=titre, size_hint=(0.92, None), height=dp(340),
                         background_color=(0.06, 0.05, 0.10, 1), auto_dismiss=False, **kw)
        self.callback, self.defaut, self.ext, self.multi = callback, defaut or "", ext, multi
        clair = (0.95, 0.95, 0.98, 1)
        box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        box.add_widget(Texte(text="Choisissez le nom du fichier. Le suffixe « _korastudio » est toujours ajouté.",
                             font_size="12sp", color=clair))
        self.ti = champ(self.defaut, "Nom du fichier", size_hint_y=None, height=dp(46))
        self.ti.bind(text=self._maj)
        box.add_widget(self.ti)
        if multi:
            box.add_widget(Texte(text="Plusieurs fichiers : ils seront numérotés. Laissez vide pour garder leurs noms d'origine.",
                                 font_size="11sp", color=(0.8, 0.8, 0.9, 1)))
        self.lbl = Texte(text="", font_size="13sp", bold=True, color=T.TIP if T.TIP[0] > 0.9 else (0.95, 0.8, 0.35, 1))
        box.add_widget(self.lbl)
        bar = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        b1 = BoutonPro(text="Annuler", bg=T.WARN)
        b1.bind(on_press=lambda *_: self.dismiss())
        b2 = BoutonPro(text="Valider", bg=T.OK)
        b2.bind(on_press=self._ok)
        bar.add_widget(b1)
        bar.add_widget(b2)
        box.add_widget(bar)
        self.content = box
        self._maj()

    def _maj(self, *_):
        nom = self.ti.text.strip() or self.defaut or "fichier"
        self.lbl.text = "Fichier créé : " + nom_final(nom, self.ext, 1 if (self.multi and self.ti.text.strip()) else None,
                                                    2 if (self.multi and self.ti.text.strip()) else 1)

    def _ok(self, *_):
        nom = self.ti.text.strip()
        self.dismiss()
        self.callback(nom)


class KoraStudioApp(App):
    title = "KoraStudio"

    # ------------------------------------------------------------ construction
    def build(self):
        Window.softinput_mode = "below_target"  # le clavier ne cache plus les champs
        self.params_app = charger_parametres_app()
        appliquer_theme(self.params_app["theme_sombre"])
        Window.clearcolor = T.BASE
        self.cfg = charger_config()
        self.cfg["format_cible"] = self.cfg.get("format_cible") or self.params_app["format_image_defaut"]

        self.fichiers_photo = []
        self.index_apercu = 0
        self.fichier_media = None
        self.photos_scan = []
        self.rot_scan = {}      # rotation choisie par page (degrés)
        self.coins_scan = {}    # cadrage (4 coins) choisi par page
        self._exports = []      # derniers fichiers créés, pour le partage
        self.onglet = "scanner"
        self._occupe = False
        self._miniatures = {}
        self._ev_apercu = None
        self._ev_sauve = None
        self._ev_astuce = None
        self._ev_calc = None
        self._infos_cache = {}
        self._poids_cache = {}
        self._calc_en_cours = set()
        self._dernier_dossier = None
        self.bg_path, self.logo_path = preparer_assets()

        Window.bind(on_keyboard=self._touche)
        return self._construire_racine()

    def on_start(self):
        if self.params_app.get("nettoyage_fichiers_temp"):
            nettoyer_temp()
        self._demander_permissions()
        self._ev_astuce = Clock.schedule_interval(lambda dt: self._astuce_suivante(), 14)

    def on_stop(self):
        try:
            self._lire_cfg()
            self.cfg["note_pdf_texte"] = self.ti_pdf_texte.text
            self.cfg["note_pdf_titre"] = self.ti_pdf_titre.text
            sauvegarder_config(self.cfg)
        except Exception:
            pass
        if self.params_app.get("nettoyage_fichiers_temp"):
            nettoyer_temp()

    def _demander_permissions(self):
        try:
            from android.permissions import Permission, request_permissions
            noms = ("READ_EXTERNAL_STORAGE", "WRITE_EXTERNAL_STORAGE",
                    "READ_MEDIA_IMAGES", "READ_MEDIA_VIDEO", "READ_MEDIA_AUDIO")
            request_permissions([getattr(Permission, n) for n in noms if hasattr(Permission, n)])
        except Exception:
            pass  # hors Android

    def _touche(self, _win, key, *_):
        if key == 27:  # bouton retour Android
            if self.onglet == "reglages":
                self._changer_onglet("outils")
                return True
            if self.onglet != "scanner":
                self._changer_onglet("scanner")
                return True
        return False

    def _construire_racine(self):
        racine = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))

        # ---- fond : peint sur la racine, centré et rogné (« cover »), opacité réglable
        self._tex_fond = None
        if self.bg_path:
            try:
                self._tex_fond = CoreImage(self.bg_path).texture
            except Exception:
                self._tex_fond = None
        with racine.canvas.before:
            self._col_base = Color(*self._couleur_base())
            self._rect_base = Rectangle(pos=racine.pos, size=racine.size)
            self._col_art = Color(1, 1, 1, self._opacite_fond())
            self._rect_art = Rectangle(texture=self._tex_fond, pos=racine.pos, size=racine.size)
        racine.bind(pos=self._maj_fond, size=self._maj_fond)
        self._racine = racine

        # ---- en-tête
        header = Carte(orientation="horizontal", padding=dp(8), spacing=dp(10), height=dp(62), auto=False)
        if self.params_app["afficher_logo"] and self.logo_path:
            header.add_widget(KivyImage(source=self.logo_path, size_hint_x=None, width=dp(46)))
        bloc = BoxLayout(orientation="vertical")
        bloc.add_widget(Label(text="KoraStudio", font_size="19sp", bold=True, color=T.TEXT,
                              halign="left", valign="bottom", text_size=(dp(240), None)))
        bloc.add_widget(Label(text="par OmniMath  •  100 % hors ligne", font_size="11sp", color=T.MUTED,
                              halign="left", valign="top", text_size=(dp(240), None)))
        header.add_widget(bloc)
        racine.add_widget(header)

        # ---- écrans
        self.zone_ecran = BoxLayout()
        self.ecran_photo = self._ecran_photo()
        self.ecran_media = self._ecran_media()
        self.ecran_scanner = self._ecran_scanner()
        self.ecran_pdf = self._ecran_pdf()
        self.ecran_outils = self._ecran_outils()
        self.ecran_reglages = self._ecran_reglages()
        racine.add_widget(self.zone_ecran)

        # ---- ruban d'astuces
        self.bandeau = BoutonPro(text="", bg=(0, 0, 0, 0.30), height=dp(34), font_size="11sp", bold=False)
        self.bandeau.color = T.TIP
        self.bandeau.halign = "left"
        self.bandeau.bind(size=lambda w, s: setattr(w, "text_size", (s[0] - dp(16), None)))
        self.bandeau.bind(on_press=lambda *_: self._astuce_suivante())
        racine.add_widget(self.bandeau)

        # ---- navigation du bas
        nav = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(5))
        self.nav_btns = {}
        for cle, txt in (("scanner", "Scanner"), ("photo", "Photos"), ("media", "Média"),
                         ("pdf", "Notes"), ("outils", "Plus")):
            b = BoutonPro(text=txt, font_size="12sp", height=dp(48))
            b.bind(on_press=lambda _b, k=cle: self._changer_onglet(k))
            self.nav_btns[cle] = b
            nav.add_widget(b)
        racine.add_widget(nav)

        self._changer_onglet(self.onglet)
        self._maj_infos_visu()
        return racine

    def _couleur_base(self):
        if self.params_app.get("fond_app_mode") == "couleur":
            r, g, b = hex_vers_rgb(self.params_app.get("fond_app_couleur"), (42, 20, 80))
            return (r / 255, g / 255, b / 255, 1)
        return T.BASE

    def _opacite_fond(self):
        if self.params_app.get("fond_app_mode") == "couleur" or not self.params_app["afficher_art_fond"]:
            return 0.0
        return float(self.params_app["opacite_art_fond"])

    def _recharger_fond(self):
        """Recharge l'image de fond sans reconstruire l'interface."""
        self.bg_path, self.logo_path = preparer_assets()
        try:
            self._tex_fond = CoreImage(self.bg_path).texture if self.bg_path else None
        except Exception:
            self._tex_fond = None
        self._rect_art.texture = self._tex_fond
        self._col_base.rgba = self._couleur_base()
        self._col_art.rgba = (1, 1, 1, self._opacite_fond())
        self._maj_fond()
        if hasattr(self, "lbl_diag_fond"):
            self.lbl_diag_fond.text = diagnostic_fond()

    def _maj_fond(self, *_):
        r = self._racine
        self._rect_base.pos, self._rect_base.size = r.pos, r.size
        tex = self._tex_fond
        if tex is None:
            return
        w, h = r.size
        tw, th = tex.size
        if tw <= 0 or th <= 0 or w <= 0 or h <= 0:
            return
        s = max(w / tw, h / th)
        dw, dh = tw * s, th * s
        self._rect_art.size = (dw, dh)
        self._rect_art.pos = (r.x + (w - dw) / 2, r.y + (h - dh) / 2)

    def _reconstruire(self):
        """Reconstruit toute l'interface (changement de thème, logo...)."""
        try:
            self._lire_cfg()
            self.cfg["note_pdf_texte"] = self.ti_pdf_texte.text
            self.cfg["note_pdf_titre"] = self.ti_pdf_titre.text
        except Exception:
            pass
        appliquer_theme(self.params_app["theme_sombre"])
        Window.clearcolor = T.BASE
        Window.remove_widget(self.root)
        self.root = self._construire_racine()
        Window.add_widget(self.root)

    # ------------------------------------------------------------ navigation & astuces
    def _changer_onglet(self, nom):
        self.onglet = nom
        self.zone_ecran.clear_widgets()
        actif = "outils" if nom == "reglages" else nom
        for k, b in self.nav_btns.items():
            b.set_bg(T.ACTIVE if k == actif else T.BTN)
        self.zone_ecran.add_widget({
            "scanner": self.ecran_scanner, "photo": self.ecran_photo, "media": self.ecran_media,
            "pdf": self.ecran_pdf, "outils": self.ecran_outils, "reglages": self.ecran_reglages}[nom])
        self._astuce_suivante()

    def _astuce_suivante(self):
        if not self.params_app.get("afficher_astuces", True):
            self.bandeau.text = ""
            self.bandeau.height = 0
            self.bandeau.opacity = 0
            return
        self.bandeau.opacity = 1
        self.bandeau.height = dp(34)
        self.bandeau.text = "Astuce : " + random.choice(ASTUCES.get(self.onglet, ASTUCES["photo"]))

    # ------------------------------------------------------------ partage
    def _barre_partage(self):
        """Boutons WhatsApp / WhatsApp Business / autres applications / Téléchargements."""
        zone = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(42 * 2 + 6 + 22), spacing=dp(6))
        zone.add_widget(Texte(text="Envoyer le dernier fichier créé :", color=T.MUTED, font_size="11sp"))
        r1 = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        vert = (0.07, 0.52, 0.28, 0.96)
        for txt, cle, bg in (("WhatsApp", "whatsapp", vert), ("WhatsApp Business", "business", vert),
                             ("Autres…", None, T.BTN)):
            b = BoutonPro(text=txt, bg=bg, height=dp(42), font_size="12sp")
            b.bind(on_press=lambda _b, c=cle: self._partager(c))
            r1.add_widget(b)
        zone.add_widget(r1)
        b_dl = BoutonPro(text="Enregistrer dans Téléchargements / KoraStudio", height=dp(42), font_size="12sp")
        b_dl.bind(on_press=lambda *_: self._enregistrer_telechargements())
        zone.add_widget(b_dl)
        return zone

    def _lancer_partage(self, fonction):
        if not self._exports:
            popup_texte("Partage", "Créez d'abord un fichier : le partage envoie le dernier résultat.")
            return
        fichiers = list(self._exports)

        def tache():
            try:
                ok, msg = fonction(fichiers)
            except Exception as e:
                ok, msg = False, str(e)
            if not ok:
                Clock.schedule_once(lambda dt: popup_texte("Partage", msg))

        threading.Thread(target=tache, daemon=True).start()

    def _module_partage(self):
        """Charge partage_android ; sinon explique quoi faire au lieu de planter."""
        try:
            import partage_android
            return partage_android
        except ImportError:
            popup_texte("Partage indisponible",
                        "Le fichier partage_android.py est introuvable.\n\n"
                        "Copiez-le dans le MÊME dossier que korastudio.py (et ajoutez-le aussi au dépôt GitHub "
                        "pour qu'il soit dans l'APK), puis relancez l'application.")
            return None

    def _partager(self, cle=None):
        pa = self._module_partage()
        if pa is not None:
            self._lancer_partage(lambda f: pa.partager(f, cle))

    def _enregistrer_telechargements(self):
        pa = self._module_partage()
        if pa is None:
            return

        def faire(fichiers):
            ok, msg = pa.publier_telechargements(fichiers)
            Clock.schedule_once(lambda dt: popup_texte("Téléchargements", msg))
            return True, msg

        self._lancer_partage(faire)

    def _message(self, label, texte, couleur=None):
        label.text = texte
        label.color = couleur or T.TEXT

    # ------------------------------------------------------------ utilitaires communs
    @staticmethod
    def _id_sig(sig):
        parts = str(sig).split("|")
        return f"{parts[5]}" if len(parts) > 5 else "historique"

    def _tex(self, im):
        tampon = BytesIO()
        im.convert("RGBA").save(tampon, format="PNG", compress_level=1)
        return CoreImage(BytesIO(tampon.getvalue()), ext="png").texture

    def _demander_nom(self, titre, defaut, ext, multi, suite):
        NomPopup(titre, defaut, ext, multi, suite).open()

    def _nom_defaut_photo(self):
        return Path(self.fichiers_photo[self.index_apercu]).stem if len(self.fichiers_photo) == 1 else ""

    # ------------------------------------------------------------ écran Photos
    def _ecran_photo(self):
        sv, box = scroll_box()
        cfg = self.cfg

        # --- import
        c1 = Carte("Mes photos")
        self.lbl_photos = Texte(text="Aucune photo importée.", color=T.MUTED, font_size="13sp")
        c1.add_widget(self.lbl_photos)
        rang = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        b_imp = BoutonPro(text="+ Importer", bg=T.ACTIVE)
        b_imp.bind(on_press=self._ouvrir_import_photos)
        b_diag = BoutonPro(text="Vérifier", size_hint_x=0.6)
        b_diag.bind(on_press=self._verifier_extensions)
        b_vide = BoutonPro(text="Vider", bg=T.WARN, size_hint_x=0.5)
        b_vide.bind(on_press=self._vider_photos)
        for b in (b_imp, b_diag, b_vide):
            rang.add_widget(b)
        c1.add_widget(rang)
        box.add_widget(c1)

        # --- comparaison actuelle / résultat
        c_v = Carte("Actuelle et résultat")
        self.lbl_banniere = Texte(text="", bold=True, font_size="13sp")
        c_v.add_widget(self.lbl_banniere)
        duo = BoxLayout(size_hint_y=None, height=dp(310), spacing=dp(8))
        for cle, titre in (("act", "ACTUELLE"), ("res", "RÉSULTAT")):
            col = BoxLayout(orientation="vertical", spacing=dp(4))
            col.add_widget(Texte(text=titre, bold=True, color=T.TIP, font_size="12sp", halign="center"))
            cadre = CadreImage()
            info = Texte(text="", font_size="11sp", halign="center")
            b_plein = BoutonPro(text="Plein écran / zoom", font_size="11sp", height=dp(38))
            b_plein.bind(on_press=lambda _b, k=("actuelle" if cle == "act" else "resultat"): self._ouvrir_visionneuse(k))
            col.add_widget(cadre)
            col.add_widget(info)
            col.add_widget(b_plein)
            duo.add_widget(col)
            setattr(self, f"cad_{cle}", cadre)
            setattr(self, f"lbl_info_{cle}", info)
        c_v.add_widget(duo)
        r_live, self.sw_live = ligne_switch("Aperçu du résultat en direct", True)
        self.sw_live.bind(active=lambda *_: self._planifier_apercu())
        c_v.add_widget(r_live)
        nav = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        b_p = BoutonPro(text="< Préc.", height=dp(42))
        b_p.bind(on_press=lambda *_: self._nav_apercu(-1))
        b_d = BoutonPro(text="Retirer", bg=T.WARN, height=dp(42))
        b_d.bind(on_press=self._supprimer_photo_courante)
        b_s = BoutonPro(text="Suiv. >", height=dp(42))
        b_s.bind(on_press=lambda *_: self._nav_apercu(1))
        for b in (b_p, b_d, b_s):
            nav.add_widget(b)
        c_v.add_widget(nav)
        box.add_widget(c_v)

        # --- format & taille
        c2 = CarteRepliable("Format et taille", ouverte=True)
        self.sp_fmt = liste(cfg["format_cible"], FORMATS_20)
        c2.add_widget(ligne("Format (20 choix)", self.sp_fmt))
        self.sp_size = liste(cfg["taille_preset"], TAILLES_PRESET)
        c2.add_widget(ligne("Taille", self.sp_size))
        self.ti_size_custom = champ(cfg["taille_custom"], "ex : 825x825")
        c2.add_widget(ligne("Taille perso (LxH)", self.ti_size_custom))
        r, self.sw_ratio = ligne_switch("Garder les proportions", cfg["garder_ratio"])
        c2.add_widget(r)
        self.lbl_qualite = Texte(text="", font_size="13sp")
        self.sl_qualite = Slider(min=10, max=100, step=1, value=int(cfg["qualite"]), size_hint_y=None, height=dp(34))
        self.sl_qualite.bind(value=lambda _w, v: (setattr(self.lbl_qualite, "text", f"Qualité JPG / WEBP : {int(v)} %"),
                                                  self._planifier_apercu()))
        self.lbl_qualite.text = f"Qualité JPG / WEBP : {int(self.sl_qualite.value)} %"
        c2.add_widget(self.lbl_qualite)
        c2.add_widget(self.sl_qualite)
        self.ti_cible_ko = champ(cfg["taille_cible_ko"], "vide = pas de limite", input_filter="int")
        c2.add_widget(ligne("Poids max (Ko)", self.ti_cible_ko))
        r, self.sw_modif = ligne_switch("Modifier l'original (sinon copie)", cfg["modifier_original"])
        c2.add_widget(r)
        box.add_widget(c2)

        # --- fond
        cf = CarteRepliable("Arrière-plan de la photo")
        self.sp_fond_mode = liste(cfg["fond_mode"], FONDS_MODES)
        cf.add_widget(ligne("Mode", self.sp_fond_mode))
        cf.add_widget(Texte(text="Supprimer le fond rend la photo transparente (PNG, WEBP). Fonctionne mieux sur un fond uni. "
                                 "Si le sujet est mordu, baissez la tolérance ; s'il reste du fond, augmentez-la.",
                            color=T.MUTED, font_size="11sp"))
        self.lbl_tol = Texte(text="", font_size="13sp")
        self.sl_tol = Slider(min=5, max=120, step=1, value=_f(cfg["fond_tolerance"], 40), size_hint_y=None, height=dp(34))
        self.sl_tol.bind(value=lambda _w, v: (setattr(self.lbl_tol, "text", f"Tolérance du fond : {int(v)}"),
                                              self._planifier_apercu()))
        self.lbl_tol.text = f"Tolérance du fond : {int(self.sl_tol.value)}"
        cf.add_widget(self.lbl_tol)
        cf.add_widget(self.sl_tol)
        self.ti_fond_couleur = champ(cfg["fond_couleur"], "#FFFFFF")
        cf.add_widget(ligne("Couleur du fond", self.ti_fond_couleur))
        grille = GridLayout(cols=8, spacing=dp(4), size_hint_y=None, height=dp(36))
        for nom, hexa in COULEURS_RAPIDES:
            r_, g_, b_ = hex_vers_rgb(hexa)
            bt = BoutonPro(text="", bg=(r_ / 255, g_ / 255, b_ / 255, 1), height=dp(36))
            bt.bind(on_press=lambda _b, h=hexa: setattr(self.ti_fond_couleur, "text", h))
            grille.add_widget(bt)
        cf.add_widget(grille)
        self.sp_fond = liste(cfg["fond_transparence"], ["RGBA", "Blanc", "Noir"])
        cf.add_widget(ligne("Format sans transparence", self.sp_fond))
        box.add_widget(cf)

        # --- retouche
        c3 = CarteRepliable("Retouche")
        self.sp_filtre = liste(cfg["filtre"], FILTRES)
        c3.add_widget(ligne("Filtre", self.sp_filtre))
        self.sp_rot = liste(cfg["rotation"], ["0", "90", "180", "270"])
        c3.add_widget(ligne("Rotation", self.sp_rot))
        c3.add_widget(Texte(text="Luminosité  /  Contraste  /  Netteté  (1.0 = normal)", color=T.MUTED, font_size="12sp"))
        g = GridLayout(cols=3, spacing=dp(6), size_hint_y=None, height=dp(44))
        self.ti_lum = champ(cfg["luminosite"], "Lum.", input_filter="float")
        self.ti_con = champ(cfg["contraste"], "Contr.", input_filter="float")
        self.ti_net = champ(cfg["nettete"], "Nett.", input_filter="float")
        for w in (self.ti_lum, self.ti_con, self.ti_net):
            g.add_widget(w)
        c3.add_widget(g)
        self.ti_bord = champ(cfg["bordure_px"], "0", input_filter="int")
        c3.add_widget(ligne("Bordure (px)", self.ti_bord))
        self.ti_filigrane = champ(cfg["filigrane"], "ex : © Mon nom")
        c3.add_widget(ligne("Filigrane", self.ti_filigrane))
        r, self.sw_rogner = ligne_switch("Rogner les marges automatiquement", cfg["auto_rogner"])
        c3.add_widget(r)
        self.sp_zone = liste(cfg["zone_mode"], ["Aucune", "Flou", "Pixeliser"])
        c3.add_widget(ligne("Masquer une zone", self.sp_zone))
        c3.add_widget(Texte(text="Zone masquée en % de l'image : X  /  Y  /  Largeur  /  Hauteur "
                                 "(visage, plaque, numéro de carte...)", color=T.MUTED, font_size="11sp"))
        g = GridLayout(cols=4, spacing=dp(6), size_hint_y=None, height=dp(44))
        self.ti_zx = champ(cfg["zone_x"], "X", input_filter="float")
        self.ti_zy = champ(cfg["zone_y"], "Y", input_filter="float")
        self.ti_zl = champ(cfg["zone_l"], "Larg.", input_filter="float")
        self.ti_zh = champ(cfg["zone_h"], "Haut.", input_filter="float")
        for w in (self.ti_zx, self.ti_zy, self.ti_zl, self.ti_zh):
            g.add_widget(w)
        c3.add_widget(g)
        r, self.sw_gris = ligne_switch("Niveaux de gris", cfg["niveau_gris"])
        c3.add_widget(r)
        r, self.sw_mh = ligne_switch("Miroir horizontal", cfg["miroir_h"])
        c3.add_widget(r)
        r, self.sw_mv = ligne_switch("Miroir vertical", cfg["miroir_v"])
        c3.add_widget(r)
        r, self.sw_exif = ligne_switch("Supprimer EXIF / GPS", cfg["supprimer_exif"])
        c3.add_widget(r)
        box.add_widget(c3)

        # --- recadrage
        c4 = CarteRepliable("Recadrage (% retiré de chaque bord)")
        g = GridLayout(cols=4, spacing=dp(6), size_hint_y=None, height=dp(44))
        self.ti_crop_l = champ(cfg["crop_gauche"], "Gauche", input_filter="float")
        self.ti_crop_t = champ(cfg["crop_haut"], "Haut", input_filter="float")
        self.ti_crop_r = champ(cfg["crop_droite"], "Droite", input_filter="float")
        self.ti_crop_b = champ(cfg["crop_bas"], "Bas", input_filter="float")
        for w in (self.ti_crop_l, self.ti_crop_t, self.ti_crop_r, self.ti_crop_b):
            g.add_widget(w)
        c4.add_widget(g)
        box.add_widget(c4)

        # --- actions : Convertir et Réparer sont deux boutons distincts
        c5 = Carte("Actions")
        c5.add_widget(Texte(text="Convertir : applique le format, la taille, le fond et les retouches choisis.",
                            color=T.MUTED, font_size="11sp"))
        b_go = BoutonPro(text="CONVERTIR", bg=T.OK)
        b_go.bind(on_press=self._convertir_photos)
        c5.add_widget(b_go)
        c5.add_widget(Texte(text="Réparer : corrige une photo abîmée ou une mauvaise extension, sans rien changer d'autre.",
                            color=T.MUTED, font_size="11sp"))
        b_rep = BoutonPro(text="RÉPARER", bg=(0.82, 0.48, 0.08, 0.96))
        b_rep.bind(on_press=self._reparer_photos)
        c5.add_widget(b_rep)
        b_pdf = BoutonPro(text="Assembler en un seul PDF")
        b_pdf.bind(on_press=self._photos_en_pdf)
        c5.add_widget(b_pdf)
        b_save = BoutonPro(text="Mémoriser ces réglages", height=dp(40))
        b_save.bind(on_press=lambda *_: self._sauver_cfg())
        c5.add_widget(b_save)
        self.pb_photo = ProgressBar(max=1, value=0, size_hint_y=None, height=dp(8))
        c5.add_widget(self.pb_photo)
        self.lbl_res_photo = Texte(text="", color=T.MUTED, font_size="12sp")
        c5.add_widget(self.lbl_res_photo)
        c5.add_widget(self._barre_partage())
        box.add_widget(c5)

        for w in (self.sp_fmt, self.sp_size, self.sp_filtre, self.sp_rot, self.sp_fond, self.sp_fond_mode, self.sp_zone):
            w.bind(text=lambda *_: self._planifier_apercu())
        for w in (self.ti_size_custom, self.ti_lum, self.ti_con, self.ti_net, self.ti_bord, self.ti_filigrane,
                  self.ti_crop_l, self.ti_crop_t, self.ti_crop_r, self.ti_crop_b, self.ti_fond_couleur, self.ti_cible_ko,
                  self.ti_zx, self.ti_zy, self.ti_zl, self.ti_zh):
            w.bind(text=lambda *_: self._planifier_apercu())
        for w in (self.sw_gris, self.sw_mh, self.sw_mv, self.sw_ratio, self.sw_rogner):
            w.bind(active=lambda *_: self._planifier_apercu())
        return sv

    def _pousser_cfg(self):
        """Recopie self.cfg dans les widgets (préréglages)."""
        c = self.cfg
        self.sp_fmt.text, self.sp_size.text = c["format_cible"], c["taille_preset"]
        self.ti_size_custom.text = c["taille_custom"]
        self.sw_ratio.active = bool(c["garder_ratio"])
        self.sl_qualite.value = int(c["qualite"])
        self.ti_cible_ko.text = str(c["taille_cible_ko"])
        self.sw_modif.active = bool(c["modifier_original"])
        self.sp_fond_mode.text, self.ti_fond_couleur.text = c["fond_mode"], c["fond_couleur"]
        self.sl_tol.value = _f(c["fond_tolerance"], 40)
        self.sp_filtre.text, self.sp_rot.text, self.sp_fond.text = c["filtre"], c["rotation"], c["fond_transparence"]
        self.ti_lum.text, self.ti_con.text, self.ti_net.text = c["luminosite"], c["contraste"], c["nettete"]
        self.ti_bord.text, self.ti_filigrane.text = c["bordure_px"], c["filigrane"]
        self.sw_gris.active, self.sw_mh.active, self.sw_mv.active = bool(c["niveau_gris"]), bool(c["miroir_h"]), bool(c["miroir_v"])
        self.sw_exif.active = bool(c["supprimer_exif"])
        self.sw_rogner.active, self.sp_zone.text = bool(c["auto_rogner"]), c["zone_mode"]
        self.ti_zx.text, self.ti_zy.text, self.ti_zl.text, self.ti_zh.text = c["zone_x"], c["zone_y"], c["zone_l"], c["zone_h"]
        self.ti_crop_l.text, self.ti_crop_t.text = c["crop_gauche"], c["crop_haut"]
        self.ti_crop_r.text, self.ti_crop_b.text = c["crop_droite"], c["crop_bas"]

    def _lire_cfg(self):
        self.cfg.update({
            "format_cible": self.sp_fmt.text, "taille_preset": self.sp_size.text,
            "taille_custom": self.ti_size_custom.text.strip() or "825x825",
            "garder_ratio": bool(self.sw_ratio.active), "qualite": int(self.sl_qualite.value),
            "taille_cible_ko": self.ti_cible_ko.text.strip(),
            "modifier_original": bool(self.sw_modif.active),
            "supprimer_exif": bool(self.sw_exif.active), "fond_transparence": self.sp_fond.text,
            "fond_mode": self.sp_fond_mode.text, "fond_couleur": self.ti_fond_couleur.text.strip() or "#FFFFFF",
            "fond_tolerance": int(self.sl_tol.value),
            "auto_rogner": bool(self.sw_rogner.active), "zone_mode": self.sp_zone.text,
            "zone_x": self.ti_zx.text.strip() or "30", "zone_y": self.ti_zy.text.strip() or "30",
            "zone_l": self.ti_zl.text.strip() or "40", "zone_h": self.ti_zh.text.strip() or "20",
            "rotation": self.sp_rot.text, "miroir_h": bool(self.sw_mh.active), "miroir_v": bool(self.sw_mv.active),
            "luminosite": self.ti_lum.text.strip() or "1.0", "contraste": self.ti_con.text.strip() or "1.0",
            "nettete": self.ti_net.text.strip() or "1.0", "niveau_gris": bool(self.sw_gris.active),
            "bordure_px": self.ti_bord.text.strip() or "0", "filtre": self.sp_filtre.text,
            "filigrane": self.ti_filigrane.text.strip(),
            "crop_gauche": self.ti_crop_l.text.strip() or "0", "crop_haut": self.ti_crop_t.text.strip() or "0",
            "crop_droite": self.ti_crop_r.text.strip() or "0", "crop_bas": self.ti_crop_b.text.strip() or "0",
            "format_audio_cible": self.sp_aud.text, "format_video_cible": self.sp_vid.text,
            "cut_debut": self.ti_cut_debut.text.strip(), "cut_fin": self.ti_cut_fin.text.strip(),
            "cut_precis": bool(self.sw_precis.active), "morceaux_ms": self.ti_morceaux.text.strip(),
            "frames_mode": self.sp_freq.text, "frames_valeur": self.ti_freq_val.text.strip() or "1",
            "frames_format": self.sp_frames_fmt.text, "frames_largeur": self.sp_frames_larg.text,
        })
        if hasattr(self, "sp_scan_mode"):
            self.cfg.update({
                "scan_mode": self.sp_scan_mode.text, "scan_sortie": self.sp_scan_sortie.text,
                "scan_page": self.sp_scan_page.text, "scan_police": self.sp_scan_police.text,
                "scan_poids": self.sp_scan_poids.text, "scan_perspective": bool(self.sw_scan_persp.active),
                "scan_redresser": bool(self.sw_scan_redresser.active), "scan_rogner": bool(self.sw_scan_rogner.active),
                "scan_ombres": bool(self.sw_scan_ombres.active), "scan_taches": bool(self.sw_scan_taches.active),
                "scan_maths": bool(self.sw_scan_maths.active), "scan_texte_cache": bool(self.sw_scan_cache.active),
            })
        return self.cfg

    def _sauver_cfg(self):
        sauvegarder_config(self._lire_cfg())
        self._message(self.lbl_res_photo, "Réglages mémorisés pour la prochaine fois.", T.MUTED)

    # --- import & liste
    def _ouvrir_import_photos(self, *_):
        SelecteurPopup("Choisir des photos", EXT_IMAGES, True, self._set_photos, self._dernier_dossier).open()

    def _set_photos(self, chemins, dossier=None):
        self._dernier_dossier = dossier or self._dernier_dossier
        deja = set(self.fichiers_photo)
        nouveaux = [c for c in chemins if c not in deja]
        self.fichiers_photo.extend(nouveaux)
        if nouveaux:
            self.index_apercu = len(self.fichiers_photo) - len(nouveaux)
        self.lbl_photos.text = f"{len(self.fichiers_photo)} photo(s) importée(s)."
        self._maj_infos_visu()

    def _vider_photos(self, *_):
        self.fichiers_photo.clear()
        self._miniatures.clear()
        self.index_apercu = 0
        self.lbl_photos.text = "Aucune photo importée."
        self._maj_infos_visu()

    def _supprimer_photo_courante(self, *_):
        if not self.fichiers_photo:
            return
        retiree = self.fichiers_photo.pop(self.index_apercu)
        self._miniatures.pop(retiree, None)
        self.index_apercu = self.index_apercu % len(self.fichiers_photo) if self.fichiers_photo else 0
        self.lbl_photos.text = (f"{len(self.fichiers_photo)} photo(s) restante(s)."
                                if self.fichiers_photo else "Aucune photo importée.")
        self._message(self.lbl_res_photo, f"Retirée de la liste : {Path(retiree).name}", T.MUTED)
        self._maj_infos_visu()

    def _nav_apercu(self, delta):
        if self.fichiers_photo:
            self.index_apercu = (self.index_apercu + delta) % len(self.fichiers_photo)
            self._maj_infos_visu()

    # --- aperçus (miniature en cache, rendu debouncé) + calcul exact du poids en arrière-plan
    def _miniature(self, chemin):
        if chemin not in self._miniatures:
            try:
                im, etat = charger_ou_reparer_image(chemin, self.params_app["reparation_auto_images"])
                taille = im.size
                im.thumbnail((720, 720))
                self._miniatures[chemin] = (im, etat, taille)
            except Exception as e:
                self._miniatures[chemin] = (None, str(e), (0, 0))
        return self._miniatures[chemin]

    def _infos(self, chemin):
        if chemin not in self._infos_cache:
            self._infos_cache[chemin] = infos_fichier(chemin)
        return self._infos_cache[chemin]

    def _cle_calcul(self, chemin, cfg):
        ignore = ("cut_", "frames_", "note_", "scan_", "format_audio", "format_video", "morceaux")
        return (chemin, repr(sorted((k, v) for k, v in cfg.items() if not k.startswith(ignore))))

    def _planifier_apercu(self):
        if self._ev_apercu is not None:
            self._ev_apercu.cancel()
        self._ev_apercu = Clock.schedule_once(lambda dt: self._maj_infos_visu(), 0.35)

    def _poids_txt(self, chemin, cfg):
        cle = self._cle_calcul(chemin, cfg)
        if cle in self._poids_cache:
            res = self._poids_cache[cle]
            return fmt_octets(res[0]) if isinstance(res[0], int) else "non calculable"
        self._planifier_calcul(chemin, cfg, cle)
        return "calcul en cours…"

    def _planifier_calcul(self, chemin, cfg, cle):
        if self._ev_calc is not None:
            self._ev_calc.cancel()
        self._ev_calc = Clock.schedule_once(lambda dt: self._lancer_calcul(chemin, dict(cfg), cle), 0.8)

    def _lancer_calcul(self, chemin, cfg, cle):
        if cle in self._calc_en_cours or cle in self._poids_cache:
            return
        self._calc_en_cours.add(cle)
        reparation = self.params_app["reparation_auto_images"]

        def tache():
            try:
                im, _ = charger_ou_reparer_image(chemin, reparation)
                if im.width * im.height > 40_000_000:
                    raise ValueError("trop grande")
                res, pil_fmt, _f = construire_resultat(im, cfg)
                octets, _s = encoder_image(res, pil_fmt, cfg, generer_signature("CONVERT"), None)
                out = (len(octets), res.size)
            except Exception as e:
                out = (str(e), None)
            Clock.schedule_once(lambda dt: self._fin_calcul(cle, out))

        threading.Thread(target=tache, daemon=True).start()

    def _fin_calcul(self, cle, out):
        self._calc_en_cours.discard(cle)
        self._poids_cache[cle] = out
        self._maj_infos_visu()

    def _maj_infos_visu(self):
        if not hasattr(self, "cad_act"):
            return
        if not self.fichiers_photo:
            self.cad_act.set_texture(None)
            self.cad_res.set_texture(None)
            self.lbl_banniere.text = "Importez une photo pour comparer l'actuelle et le résultat."
            self.lbl_info_act.text = self.lbl_info_res.text = ""
            return
        self.index_apercu %= len(self.fichiers_photo)
        chemin = self.fichiers_photo[self.index_apercu]
        im, etat, taille_mini = self._miniature(chemin)
        infos = self._infos(chemin)
        if im is None:
            self.cad_act.set_texture(None)
            self.cad_res.set_texture(None)
            self.lbl_banniere.text = f"{Path(chemin).name} : {etat}\nUtilisez le bouton RÉPARER."
            self.lbl_banniere.color = T.WARN
            return
        self.lbl_banniere.color = T.TEXT
        cfg = dict(self._lire_cfg())
        fmt_c = cfg["format_cible"].upper()
        orig_taille = infos["taille"] or taille_mini
        if cfg.get("auto_rogner"):
            en_cache = self._poids_cache.get(self._cle_calcul(chemin, cfg))
            dims = en_cache[1] if en_cache and en_cache[1] else None
        else:
            dims = dimensions_finales(orig_taille, cfg)
        try:
            self.cad_act.set_texture(self._tex(im))
            vue = im
            if self.sw_live.active:
                vue_cfg = dict(cfg)
                vue_cfg["taille_preset"] = "Original"
                vue = construire_resultat(im, vue_cfg)[0]
            self.cad_res.set_texture(self._tex(sur_damier(vue)))
        except Exception as e:
            self.lbl_banniere.text = f"Aperçu indisponible : {e}"
            return

        def ligne_info(fmt, taille, poids):
            dim = f"{taille[0]} x {taille[1]} px" if taille else "dimensions en calcul…"
            return f"{fmt}  •  {dim}  •  {poids}"

        act = ligne_info(infos["format"], infos["taille"], fmt_octets(infos["octets"]))
        suiv = ligne_info(fmt_c, dims, self._poids_txt(chemin, cfg))
        self.lbl_info_act.text = act.replace("  •  ", "\n")
        self.lbl_info_res.text = suiv.replace("  •  ", "\n")
        self.lbl_banniere.text = (f"[{self.index_apercu + 1}/{len(self.fichiers_photo)}] {Path(chemin).name}\n"
                                  f"ACTUEL : {act}\nSUIVANT : {suiv}")

    # --- plein écran
    def _ouvrir_visionneuse(self, quel):
        if not self.fichiers_photo:
            self._message(self.lbl_res_photo, "Importez d'abord une photo.", T.MUTED)
            return
        VisionneusePopup(self, quel).open()

    def _plein(self, quel):
        """Image en grand (rognée à 3500 px pour la mémoire) + texte descriptif."""
        chemin = self.fichiers_photo[self.index_apercu]
        im, _etat = charger_ou_reparer_image(chemin, self.params_app["reparation_auto_images"])
        infos = self._infos(chemin)
        if quel == "actuelle":
            vue = im
            texte = (f"ACTUELLE  •  {infos['format']}  •  {im.size[0]} x {im.size[1]} px  •  "
                     f"{fmt_octets(infos['octets'])}")
        else:
            cfg = dict(self._lire_cfg())
            vue, pil_fmt, fmt_c = construire_resultat(im, cfg)
            octets, _s = encoder_image(vue, pil_fmt, cfg, generer_signature("CONVERT"), None)
            texte = f"RÉSULTAT  •  {fmt_c}  •  {vue.size[0]} x {vue.size[1]} px  •  {fmt_octets(len(octets))}"
        vue = sur_damier(vue) if vue.mode in ("RGBA", "LA") else vue
        if max(vue.size) > 3500:
            vue = vue.copy()
            vue.thumbnail((3500, 3500))
        return self._tex(vue), texte

    def _verifier_extensions(self, *_):
        if not self.fichiers_photo:
            self._message(self.lbl_res_photo, "Importez d'abord une photo.", T.MUTED)
            return
        lignes = []
        for c in self.fichiers_photo[:30]:
            _im, etat, _t = self._miniature(c)
            sig = lire_signature(c)
            lignes.append(f"{Path(c).name} : {detecter_format_reel(c)} ({etat})"
                          + (f"  [KoraStudio {sig['id']}]" if sig else ""))
        if len(self.fichiers_photo) > 30:
            lignes.append(f"... et {len(self.fichiers_photo) - 30} autre(s)")
        self._message(self.lbl_res_photo, "\n".join(lignes), T.MUTED)

    # --- tâches en arrière-plan (l'interface ne gèle plus)
    def _lancer(self, travail, fin, barre):
        if self._occupe:
            return
        self._occupe = True
        barre.value = 0

        def tache():
            try:
                resultat = travail(lambda v: Clock.schedule_once(lambda dt: setattr(barre, "value", v)))
            except Exception as e:
                resultat = ("erreur", str(e))
            Clock.schedule_once(lambda dt: self._fin_tache(fin, resultat))

        threading.Thread(target=tache, daemon=True).start()

    def _fin_tache(self, fin, resultat):
        self._occupe = False
        fin(resultat)

    def _convertir_photos(self, *_):
        if not self.fichiers_photo:
            self._message(self.lbl_res_photo, "Aucune photo à convertir.", T.MUTED)
            return
        if self._occupe:
            self._message(self.lbl_res_photo, "Une opération est déjà en cours…", T.MUTED)
            return
        cfg = self._lire_cfg()
        ext = ".jpg" if cfg["format_cible"] == "JPG" else "." + cfg["format_cible"].lower()
        self._demander_nom("Nom du fichier converti", self._nom_defaut_photo(), ext,
                           len(self.fichiers_photo) > 1, self._lancer_conversion)

    def _lancer_conversion(self, nom):
        cfg = dict(self._lire_cfg())
        sauvegarder_config(self.cfg)
        params, fichiers = dict(self.params_app), list(self.fichiers_photo)
        self._message(self.lbl_res_photo, "Conversion en cours…", T.MUTED)

        def travail(progres):
            lignes, ok, sorties = [], 0, []
            for i, c in enumerate(fichiers):
                try:
                    info, out, sig = traiter_image(c, cfg, params, nom or None, i + 1 if nom else None,
                                                   len(fichiers) if nom else 1)
                    lignes.append(f"OK  {Path(out).name}\n      {info}\n      signature {self._id_sig(sig)}")
                    enregistrer_log(f"PHOTO {Path(c).name} [{info}] -> {out} | {sig}")
                    sorties.append(out)
                    ok += 1
                except Exception as e:
                    lignes.append(f"ECHEC  {Path(c).name} : {e}")
                    enregistrer_log(f"ECHEC PHOTO {Path(c).name} : {e}")
                progres((i + 1) / len(fichiers))
            self._exports = list(sorties)
            return ("ok", ok, lignes)

        def fin(res):
            if res[0] == "erreur":
                self._message(self.lbl_res_photo, f"Erreur : {res[1]}", T.WARN)
                return
            _, ok, lignes = res
            if len(lignes) > 8:
                lignes = lignes[:8] + [f"… et {len(lignes) - 8} autre(s)"]
            self._message(self.lbl_res_photo, f"{ok}/{len(fichiers)} photo(s) converties.\n" + "\n".join(lignes))
            if params.get("nettoyage_fichiers_temp"):
                self._miniatures.clear()
            if cfg.get("modifier_original"):
                self._vider_photos()

        self._lancer(travail, fin, self.pb_photo)

    def _reparer_photos(self, *_):
        if not self.fichiers_photo:
            self._message(self.lbl_res_photo, "Aucune photo à réparer.", T.MUTED)
            return
        if self._occupe:
            return
        self._demander_nom("Nom du fichier réparé", self._nom_defaut_photo(), ".jpg",
                           len(self.fichiers_photo) > 1, self._lancer_reparation)

    def _lancer_reparation(self, nom):
        params, fichiers = dict(self.params_app), list(self.fichiers_photo)
        self._message(self.lbl_res_photo, "Réparation en cours…", T.MUTED)

        def travail(progres):
            lignes, ok, sorties = [], 0, []
            for i, c in enumerate(fichiers):
                try:
                    msg, out, sig = reparer_image(c, params, nom or None, i + 1 if nom else None,
                                                  len(fichiers) if nom else 1)
                    lignes.append(f"OK  {Path(out).name}\n      {msg}\n      signature {self._id_sig(sig)}")
                    enregistrer_log(f"REPARATION {Path(c).name} [{msg}] -> {out} | {sig}")
                    sorties.append(out)
                    ok += 1
                except Exception as e:
                    lignes.append(f"ECHEC  {Path(c).name} : {e}")
                    enregistrer_log(f"ECHEC REPARATION {Path(c).name} : {e}")
                progres((i + 1) / len(fichiers))
            self._exports = list(sorties)
            return ("ok", ok, lignes)

        def fin(res):
            if res[0] == "erreur":
                self._message(self.lbl_res_photo, f"Erreur : {res[1]}", T.WARN)
                return
            _, ok, lignes = res
            if len(lignes) > 8:
                lignes = lignes[:8] + [f"… et {len(lignes) - 8} autre(s)"]
            self._message(self.lbl_res_photo, f"{ok}/{len(fichiers)} photo(s) réparées.\n" + "\n".join(lignes))
            self._miniatures.clear()
            self._infos_cache.clear()

        self._lancer(travail, fin, self.pb_photo)

    def _photos_en_pdf(self, *_):
        if not self.fichiers_photo:
            self._message(self.lbl_res_photo, "Importez des photos d'abord.", T.MUTED)
            return
        if self._occupe:
            return
        self._demander_nom("Nom du PDF", "photos", ".pdf", False, self._lancer_pdf_photos)

    def _lancer_pdf_photos(self, nom):
        cfg = dict(self._lire_cfg())
        if cfg["taille_preset"] == "Personnalisé":
            cfg["taille_preset"] = "Original"
        params, fichiers = dict(self.params_app), list(self.fichiers_photo)
        self._message(self.lbl_res_photo, "Création du PDF…", T.MUTED)

        def travail(progres):
            progres(0.4)
            out, sig = photos_vers_pdf(fichiers, cfg, params, nom or "photos")
            enregistrer_log(f"PHOTOS->PDF {len(fichiers)} page(s) -> {out} | {sig}")
            self._exports = [out]
            return ("ok", out, sig)

        def fin(res):
            if res[0] == "erreur":
                self._message(self.lbl_res_photo, f"Erreur PDF : {res[1]}", T.WARN)
            else:
                self.pb_photo.value = 1
                self._message(self.lbl_res_photo,
                              f"PDF enregistré ({len(fichiers)} page(s)) :\n{res[1]}\nsignature {self._id_sig(res[2])}")

        self._lancer(travail, fin, self.pb_photo)

    # ------------------------------------------------------------ écran Média
    def _ecran_media(self):
        sv, box = scroll_box()
        cfg = self.cfg
        c = Carte("Fichier audio / vidéo")
        self.lbl_media = Texte(text="Aucun fichier sélectionné.", color=T.MUTED, font_size="13sp")
        c.add_widget(self.lbl_media)
        self.lbl_duree = Texte(text="", bold=True, font_size="13sp")
        c.add_widget(self.lbl_duree)
        b_pick = BoutonPro(text="Choisir un fichier audio ou vidéo", bg=T.ACTIVE)
        b_pick.bind(on_press=lambda *_: SelecteurPopup(
            "Choisir audio ou vidéo", EXT_MEDIA, False,
            lambda s, d=None: self._set_media(s[0], d), self._dernier_dossier).open())
        c.add_widget(b_pick)
        box.add_widget(c)

        cc = Carte("Découpage précis (à la milliseconde)")
        cc.add_widget(Texte(text="Écrivez les temps comme 1:23.456  •  83,5  •  1500ms. Fin vide = jusqu'à la fin.",
                            color=T.MUTED, font_size="11sp"))
        self.ti_cut_debut = champ(cfg["cut_debut"], "00:00:00.000")
        cc.add_widget(ligne("Début", self.ti_cut_debut))
        self.ti_cut_fin = champ(cfg["cut_fin"], "00:00:05.250")
        cc.add_widget(ligne("Fin", self.ti_cut_fin))
        r, self.sw_precis = ligne_switch("Précis (ré-encode). Éteint : rapide, aux images clés", cfg["cut_precis"])
        cc.add_widget(r)
        b_cut = BoutonPro(text="Couper cette zone", bg=T.OK)
        b_cut.bind(on_press=self._couper)
        cc.add_widget(b_cut)
        self.ti_morceaux = champ(cfg["morceaux_ms"], "ex : 2500", input_filter="int")
        cc.add_widget(ligne("Morceaux de (ms)", self.ti_morceaux))
        b_morc = BoutonPro(text="Découper en morceaux égaux")
        b_morc.bind(on_press=self._morceaux)
        cc.add_widget(b_morc)
        self.lbl_res_cut = Texte(text="", color=T.MUTED, font_size="12sp")
        cc.add_widget(self.lbl_res_cut)
        box.add_widget(cc)

        cv = CarteRepliable("Vidéo vers images")
        cv.add_widget(Texte(text="Utilise le début et la fin ci-dessus. Idéal pour animer une application ou un jeu.",
                            color=T.MUTED, font_size="11sp"))
        self.sp_freq = liste(cfg["frames_mode"], FREQUENCES)
        cv.add_widget(ligne("Fréquence", self.sp_freq))
        self.ti_freq_val = champ(cfg["frames_valeur"], "valeur", input_filter="float")
        cv.add_widget(ligne("Valeur", self.ti_freq_val))
        self.sp_frames_fmt = liste(cfg["frames_format"], FORMATS_20)
        cv.add_widget(ligne("Format des images", self.sp_frames_fmt))
        self.sp_frames_larg = liste(cfg["frames_largeur"], ["Original", "256", "512", "640", "1024", "1280", "1920"])
        cv.add_widget(ligne("Largeur (px)", self.sp_frames_larg))
        b_fr = BoutonPro(text="Extraire les images", bg=T.OK)
        b_fr.bind(on_press=self._frames)
        cv.add_widget(b_fr)
        self.pb_media = ProgressBar(max=1, value=0, size_hint_y=None, height=dp(8))
        cv.add_widget(self.pb_media)
        self.lbl_res_frames = Texte(text="", color=T.MUTED, font_size="12sp")
        cv.add_widget(self.lbl_res_frames)
        box.add_widget(cv)

        c3 = Carte("Changer de format")
        self.sp_aud = liste(cfg["format_audio_cible"] or self.params_app["format_audio_defaut"], FORMATS_AUDIO)
        c3.add_widget(ligne("Format audio cible", self.sp_aud))
        self.sp_vid = liste(cfg["format_video_cible"] or self.params_app["format_video_defaut"], FORMATS_VIDEO)
        c3.add_widget(ligne("Format vidéo cible", self.sp_vid))
        b1 = BoutonPro(text="Vidéo vers audio", bg=T.OK)
        b1.bind(on_press=lambda *_: self._run_media("VIDEO_TO_AUDIO", self.sp_aud.text))
        b2 = BoutonPro(text="Vidéo vers autre vidéo")
        b2.bind(on_press=lambda *_: self._run_media("VIDEO_TO_VIDEO", self.sp_vid.text))
        b3 = BoutonPro(text="Audio vers autre audio")
        b3.bind(on_press=lambda *_: self._run_media("AUDIO_TO_AUDIO", self.sp_aud.text))
        for b in (b1, b2, b3):
            c3.add_widget(b)
        ff = ffmpeg_disponible()
        c3.add_widget(Texte(
            text=("FFmpeg détecté : tous les formats sont pris en charge." if ff else
                  "Sans FFmpeg, Android prend en charge : vidéo vers images, vidéo vers audio (M4A), "
                  "découpe MP4 / M4A / 3GP et WAV. MP3, MKV, AVI... demandent FFmpeg."),
            color=T.OK if ff else T.TIP, font_size="12sp"))
        self.lbl_res_media = Texte(text="", color=T.MUTED, font_size="12sp")
        c3.add_widget(self.lbl_res_media)
        box.add_widget(c3)
        return sv

    def _set_media(self, chemin, dossier=None):
        self._dernier_dossier = dossier or self._dernier_dossier
        self.fichier_media = chemin
        self.lbl_media.text = f"Fichier : {Path(chemin).name}"
        self.lbl_duree.text = "Durée : calcul…"

        def tache():
            d = duree_media(chemin)
            Clock.schedule_once(lambda dt: setattr(
                self.lbl_duree, "text", f"Durée : {fmt_temps(d)}" if d is not None else "Durée : inconnue"))

        threading.Thread(target=tache, daemon=True).start()

    def _temps_saisis(self, label):
        if not self.fichier_media:
            self._message(label, "Choisissez d'abord un fichier audio ou vidéo.", T.MUTED)
            return None
        try:
            return (parse_temps(self.ti_cut_debut.text), parse_temps(self.ti_cut_fin.text))
        except ValueError as e:
            self._message(label, str(e), T.WARN)
            return None

    def _couper(self, *_):
        t = self._temps_saisis(self.lbl_res_cut)
        if t is None or self._occupe:
            return
        fichier, params, precis = self.fichier_media, dict(self.params_app), bool(self.sw_precis.active)
        ext = Path(fichier).suffix or ".mp4"

        def suite(nom):
            self._message(self.lbl_res_cut, "Découpe en cours…", T.MUTED)

            def travail(_p):
                ok, msg, out = couper_media(fichier, t[0], t[1], params, nom or None, precis)
                enregistrer_log(f"COUPE {Path(fichier).name} {fmt_temps(t[0] or 0)}->{fmt_temps(t[1])} : {msg}")
                return ("ok", ok, msg)

            self._lancer(travail, lambda r: self._message(
                self.lbl_res_cut, f"Erreur : {r[1]}" if r[0] == "erreur" else r[2],
                T.WARN if r[0] == "erreur" or not r[1] else T.OK), self.pb_media)

        self._demander_nom("Nom du fichier découpé", Path(fichier).stem, ext, False, suite)

    def _morceaux(self, *_):
        t = self._temps_saisis(self.lbl_res_cut)
        if t is None or self._occupe:
            return
        try:
            ms = int(self.ti_morceaux.text)
        except ValueError:
            self._message(self.lbl_res_cut, "Indiquez la durée d'un morceau en millisecondes.", T.WARN)
            return
        fichier, params, precis = self.fichier_media, dict(self.params_app), bool(self.sw_precis.active)

        def suite(nom):
            self._message(self.lbl_res_cut, "Découpe en morceaux…", T.MUTED)

            def travail(progres):
                ok, msg, _d = decouper_en_morceaux(fichier, ms, t[0], t[1], params, nom or None, precis, progres)
                enregistrer_log(f"MORCEAUX {Path(fichier).name} {ms} ms : {msg}")
                return ("ok", ok, msg)

            self._lancer(travail, lambda r: self._message(
                self.lbl_res_cut, f"Erreur : {r[1]}" if r[0] == "erreur" else r[2],
                T.WARN if r[0] == "erreur" or not r[1] else T.OK), self.pb_media)

        self._demander_nom("Nom du dossier des morceaux", Path(fichier).stem, "", True, suite)

    def _frames(self, *_):
        t = self._temps_saisis(self.lbl_res_frames)
        if t is None or self._occupe:
            return
        mode, valeur = self.sp_freq.text, self.ti_freq_val.text
        fmt, larg = self.sp_frames_fmt.text, self.sp_frames_larg.text
        largeur = 0 if larg == "Original" else int(larg)
        fichier, params = self.fichier_media, dict(self.params_app)
        qualite = int(self.sl_qualite.value)
        ext = ".jpg" if fmt == "JPG" else "." + fmt.lower()

        def suite(nom):
            self._message(self.lbl_res_frames, "Extraction des images…", T.MUTED)

            def travail(progres):
                ok, msg, _d = extraire_images_video(fichier, mode, valeur, t[0], t[1], fmt, largeur, qualite,
                                                    params, nom or None, progres)
                enregistrer_log(f"FRAMES {Path(fichier).name} : {msg}")
                return ("ok", ok, msg)

            self._lancer(travail, lambda r: self._message(
                self.lbl_res_frames, f"Erreur : {r[1]}" if r[0] == "erreur" else r[2],
                T.WARN if r[0] == "erreur" or not r[1] else T.OK), self.pb_media)

        self._demander_nom("Nom des images (numérotées)", Path(fichier).stem, ext, True, suite)

    def _run_media(self, mode, fmt):
        if not self.fichier_media:
            self._message(self.lbl_res_media, "Choisissez d'abord un fichier audio ou vidéo.", T.MUTED)
            return
        if self._occupe:
            return
        fichier, params = self.fichier_media, dict(self.params_app)

        def suite(nom):
            self._message(self.lbl_res_media, "Conversion en cours…", T.MUTED)

            def travail(_p):
                ok, msg = convertir_media_hors_ligne(fichier, mode, fmt, params, nom or None)
                enregistrer_log(msg)
                return ("ok", ok, msg)

            self._lancer(travail, lambda r: self._message(
                self.lbl_res_media, f"Erreur : {r[1]}" if r[0] == "erreur" else r[2],
                T.WARN if r[0] == "erreur" or not r[1] else T.OK), self.pb_media)

        self._demander_nom("Nom du fichier converti", Path(fichier).stem, "." + fmt.lower(), False, suite)

    # ------------------------------------------------------ écran Scanner
    def _ecran_scanner(self):
        sv, box = scroll_box()
        cfg = self.cfg

        cs = Carte("Scanner de documents")
        cs.add_widget(Texte(
            text="Photographiez un sujet, un TD ou une feuille : KoraStudio redresse la page, efface ombres et "
                 "taches, et recrée une copie propre, prête à imprimer.", color=T.MUTED, font_size="12sp"))
        self.lbl_scan_nb = Texte(text="Aucune page ajoutée.", color=T.MUTED, font_size="13sp")
        cs.add_widget(self.lbl_scan_nb)
        rang = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        b_cam = BoutonPro(text="Caméra", bg=T.ACTIVE)
        b_cam.bind(on_press=self._prendre_photo_scan)
        b_gal = BoutonPro(text="Galerie")
        b_gal.bind(on_press=self._importer_scan_galerie)
        b_vid = BoutonPro(text="Vider", bg=T.WARN, size_hint_x=0.5)
        b_vid.bind(on_press=lambda *_: self._vider_scan())
        for b in (b_cam, b_gal, b_vid):
            rang.add_widget(b)
        cs.add_widget(rang)
        sv_liste = ScrollView(size_hint_y=None, height=dp(130), do_scroll_x=False, bar_width=dp(3))
        self.liste_scan = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
        self.liste_scan.bind(minimum_height=self.liste_scan.setter("height"))
        sv_liste.add_widget(self.liste_scan)
        cs.add_widget(sv_liste)
        box.add_widget(cs)

        cm = Carte("Résultat voulu")
        mode0 = cfg.get("scan_mode") if cfg.get("scan_mode") in MODES_SCAN else MODES_SCAN[0]
        self.sp_scan_mode = liste(mode0, MODES_SCAN)
        cm.add_widget(ligne("Mode", self.sp_scan_mode))
        self.lbl_scan_mode = Texte(text=DESCRIPTIONS_MODES.get(mode0, ""), color=T.MUTED, font_size="11sp")
        cm.add_widget(self.lbl_scan_mode)
        self.sp_scan_mode.bind(text=lambda _w, v: setattr(self.lbl_scan_mode, "text", DESCRIPTIONS_MODES.get(v, "")))
        s0 = cfg.get("scan_sortie") if cfg.get("scan_sortie") in SORTIES_SCAN else SORTIES_SCAN[0]
        self.sp_scan_sortie = liste(s0, SORTIES_SCAN)
        cm.add_widget(ligne("Fichier créé", self.sp_scan_sortie))
        p0 = cfg.get("scan_page") if cfg.get("scan_page") in PAGES_SCAN else PAGES_SCAN[0]
        self.sp_scan_page = liste(p0, PAGES_SCAN)
        cm.add_widget(ligne("Format de page", self.sp_scan_page))
        w0 = cfg.get("scan_poids") if cfg.get("scan_poids") in POIDS_SCAN else POIDS_SCAN[1]
        self.sp_scan_poids = liste(w0, POIDS_SCAN)
        cm.add_widget(ligne("Poids du PDF", self.sp_scan_poids))
        try:
            moteur = ocr_disponible()
        except Exception:
            moteur = None
        cm.add_widget(Texte(
            text=(f"Lecture du texte hors ligne : {moteur}." if moteur else
                  "Lecture du texte indisponible sur cet appareil : « Texte retapé » et l'export texte "
                  "demandent ML Kit (Android) ou Tesseract. La copie fidèle fonctionne partout."),
            color=T.OK if moteur else T.TIP, font_size="11sp"))
        box.add_widget(cm)

        ca = CarteRepliable("Options avancées")
        f0 = cfg.get("scan_police") if cfg.get("scan_police") in POLICES_SCAN else POLICES_SCAN[0]
        self.sp_scan_police = liste(f0, POLICES_SCAN)
        ca.add_widget(ligne("Police du texte retapé", self.sp_scan_police))
        r, self.sw_scan_redresser = ligne_switch("Redresser la page automatiquement", cfg.get("scan_redresser", True))
        ca.add_widget(r)
        r, self.sw_scan_rogner = ligne_switch("Rogner autour de la feuille", cfg.get("scan_rogner", True))
        ca.add_widget(r)
        r, self.sw_scan_persp = ligne_switch("Remettre à plat les photos prises de biais", cfg.get("scan_perspective", False))
        ca.add_widget(r)
        r, self.sw_scan_ombres = ligne_switch("Supprimer les ombres", cfg.get("scan_ombres", True))
        ca.add_widget(r)
        r, self.sw_scan_taches = ligne_switch("Effacer les taches claires", cfg.get("scan_taches", True))
        ca.add_widget(r)
        r, self.sw_scan_maths = ligne_switch("Maths en symboles, écriture manuscrite", cfg.get("scan_maths", True))
        ca.add_widget(r)
        ca.add_widget(Texte(text="Pour l'écriture à la main, déposez une police libre (Caveat, Kalam...) dans "
                                 "assets/fonts. Sans elle, les maths sont écrites avec la police du document.",
                            color=T.MUTED, font_size="11sp"))
        r, self.sw_scan_cache = ligne_switch("PDF consultable (texte invisible sous l'image)", cfg.get("scan_texte_cache", True))
        ca.add_widget(r)
        box.add_widget(ca)

        cg = Carte("")
        b_ap = BoutonPro(text="Aperçu de la page 1")
        b_ap.bind(on_press=self._apercu_scan)
        cg.add_widget(b_ap)
        b_go = BoutonPro(text="CRÉER LE DOCUMENT PROPRE ET SIGNÉ", bg=T.OK)
        b_go.bind(on_press=self._exporter_scan_pdf)
        cg.add_widget(b_go)
        self.pb_scan = ProgressBar(max=1, value=0, size_hint_y=None, height=dp(8))
        cg.add_widget(self.pb_scan)
        self.lbl_res_scan = Texte(text="", color=T.MUTED, font_size="12sp")
        cg.add_widget(self.lbl_res_scan)
        cg.add_widget(self._barre_partage())
        box.add_widget(cg)

        self._maj_liste_scan()
        return sv

    # ------------------------------------------------------ écran PDF
    def _ecran_pdf(self):
        sv, box = scroll_box()

    # ===== Ancienne section : Notes et formules en PDF (inchangée) =====
        c = Carte("Notes et formules en PDF")
        self.ti_pdf_nom = champ(self.cfg["note_pdf_nom"], "Nom du fichier")
        c.add_widget(ligne("Nom du PDF", self.ti_pdf_nom))
        self.ti_pdf_titre = champ(self.cfg["note_pdf_titre"], "Titre (facultatif)")
        c.add_widget(ligne("Titre", self.ti_pdf_titre))
        self.sp_pdf_taille = liste(self.cfg["note_pdf_taille"], ["9", "10", "11", "12", "14", "16"])
        c.add_widget(ligne("Taille du texte", self.sp_pdf_taille))
        self.sp_modele = liste("Choisir un modèle…", ["Choisir un modèle…"] + list(MODELES_PDF))
        self.sp_modele.bind(text=self._appliquer_modele)
        c.add_widget(ligne("Modèle", self.sp_modele))

        c.add_widget(Texte(text="Symboles mathématiques (Manuscrits)", color=T.MUTED, font_size="12sp"))
        grille = GridLayout(cols=8, spacing=dp(4), size_hint_y=None, height=dp(40) * 3 + dp(8))
        for s in SYMBOLES_MATHS:
            b = BoutonPro(text=s, height=dp(40), font_size="16sp")
            b.bind(on_press=lambda _b, sym=s: self.ti_pdf_texte.insert_text(sym))
            grille.add_widget(b)
        c.add_widget(grille)

        r, self.sw_pdf_maths = ligne_switch("Maths manuscrites (x^2 devient x²)", True)
        c.add_widget(r)
        self.ti_pdf_texte = champ(self.cfg["note_pdf_texte"], "Écrivez vos notes ici…", multiline=True, size_hint_y=None, height=dp(200))
        self.lbl_compteur = Texte(text="", color=T.MUTED, font_size="12sp")
        self.ti_pdf_texte.bind(text=self._maj_compteur)
        c.add_widget(self.ti_pdf_texte)
        c.add_widget(self.lbl_compteur)
        self._maj_compteur()

        b_pdf = BoutonPro(text="Exporter les notes", bg=(0.4, 0.4, 0.6, 1))
        b_pdf.bind(on_press=self._exporter_pdf)
        b_clr = BoutonPro(text="Effacer le texte", bg=T.WARN, height=dp(40))
        b_clr.bind(on_press=lambda *_: setattr(self.ti_pdf_texte, "text", ""))
        c.add_widget(b_pdf)
        c.add_widget(b_clr)
        self.lbl_res_pdf = Texte(text="", color=T.MUTED, font_size="12sp")
        c.add_widget(self.lbl_res_pdf)
        c.add_widget(self._barre_partage())
        box.add_widget(c)
        return sv
    def _appliquer_modele(self, _sp, valeur):
        if valeur in MODELES_PDF:
            actuel = self.ti_pdf_texte.text
            self.ti_pdf_texte.text = (actuel + "\n\n" if actuel.strip() else "") + MODELES_PDF[valeur]
            Clock.schedule_once(lambda dt: setattr(self.sp_modele, "text", "Choisir un modèle…"), 0)

    def _maj_compteur(self, *_):
        t = self.ti_pdf_texte.text
        self.lbl_compteur.text = f"{len(t.split())} mot(s)  •  {len(t)} caractère(s)"

    def _exporter_pdf(self, *_):
        self._demander_nom("Nom du PDF", self.ti_pdf_nom.text.strip() or "notes", ".pdf", False, self._faire_pdf)

    def _faire_pdf(self, nom):
        police = trouver_police("sans") or resource_find("data/fonts/Roboto-Regular.ttf")
        try:
            out, sig = exporter_pdf_notes(
                self.ti_pdf_titre.text, self.ti_pdf_texte.text, nom or self.ti_pdf_nom.text,
                self.sp_pdf_taille.text, self.params_app, police,
                maths=bool(self.sw_pdf_maths.active), police_manuscrit=trouver_police("manuscrit"))
        except ImportError:
            self._message(self.lbl_res_pdf, "Module fpdf2 manquant : ajoutez « fpdf2 » aux requirements.", T.WARN)
            return
        except Exception as e:
            self._message(self.lbl_res_pdf, f"Erreur PDF : {e}", T.WARN)
            return
        self.cfg.update(note_pdf_nom=nom or self.ti_pdf_nom.text, note_pdf_titre=self.ti_pdf_titre.text,
                        note_pdf_taille=self.sp_pdf_taille.text, note_pdf_texte=self.ti_pdf_texte.text)
        sauvegarder_config(self.cfg)
        self._message(self.lbl_res_pdf, f"PDF enregistré :\n{out}\nsignature {self._id_sig(sig)}", T.OK)
        enregistrer_log(f"PDF -> {out} | {sig}")
        self._exports = [out]
        
    # --- Méthodes du Scanner Pro ---

    def _prendre_photo_scan(self, *_):
        try:  # appareil photo natif via MediaStore (sans FileProvider) ; sinon repli sur plyer
            from partage_android import prendre_photo
            prendre_photo(lambda ch: Clock.schedule_once(lambda dt: self._photo_scan_prise(ch), 0), dossier_temp())
            return
        except Exception:
            pass
        try:
            from plyer import camera
            chemin = str(dossier_temp() / f"scan_{random.randint(100000, 999999)}.jpg")
            camera.take_picture(filename=chemin, on_complete=self._photo_scan_prise)
        except ImportError:
            self._message(self.lbl_res_scan, 
                      "Pour utiliser la caméra, ajoutez 'plyer' à votre projet.\n"
                      "En attendant, utilisez le bouton Galerie.", T.WARN)
        except Exception as e:
            self._message(self.lbl_res_scan, f"Caméra indisponible : {e}", T.WARN)

    def _photo_scan_prise(self, chemin):
        if chemin and os.path.isfile(chemin):
            self.photos_scan.append(chemin)
            self._maj_liste_scan()
            self._message(self.lbl_res_scan, f"Photo capturée : {Path(chemin).name}", T.OK)

    def _importer_scan_galerie(self, *_):
    # EXT_IMAGES gère déjà .heic, .jpg, .jpeg, .png
        SelecteurPopup("Choisir des photos", EXT_IMAGES, True, self._set_scan_photos, self._dernier_dossier).open()

    def _set_scan_photos(self, chemins, dossier=None):
        self._dernier_dossier = dossier or self._dernier_dossier
        nouveaux = [c for c in chemins if c not in self.photos_scan]
        self.photos_scan.extend(nouveaux)
        self._maj_liste_scan()
        if nouveaux:
            self._message(self.lbl_res_scan, f"{len(nouveaux)} photo(s) ajoutée(s) à la file d'attente.", T.OK)

    def _cadrer_page(self, chemin):
        """Écran de cadrage : quatre poignées à glisser sur les coins de la feuille."""
        try:
            im, _ = charger_ou_reparer_image(chemin, True)
            im = tourner_page(im, {"rotations": self.rot_scan}, chemin).copy()  # rotation seule
            im.thumbnail((1400, 1400))
        except Exception as e:
            self._message(self.lbl_res_scan, f"Cadrage impossible : {e}", T.WARN)
            return
        par_defaut = [(0.06, 0.06), (0.94, 0.06), (0.94, 0.94), (0.06, 0.94)]
        coins = self.coins_scan.get(str(chemin)) or trouver_coins(im) or par_defaut
        cadre = CadrageCoins(self._tex(im), coins)
        box = BoxLayout(orientation="vertical", padding=dp(6), spacing=dp(6))
        box.add_widget(Texte(text="Glissez les 4 ronds sur les coins de la feuille. La page sera remise à plat.",
                             font_size="12sp", color=(0.95, 0.95, 0.98, 1)))
        box.add_widget(cadre)
        rang = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        b_auto = BoutonPro(text="Détecter", font_size="12sp")
        b_aucun = BoutonPro(text="Sans cadrage", font_size="12sp", bg=T.WARN)
        b_ok = BoutonPro(text="Valider", bg=T.OK, font_size="12sp")
        for b in (b_auto, b_aucun, b_ok):
            rang.add_widget(b)
        box.add_widget(rang)
        pop = Popup(title="Cadrer la page", content=box, size_hint=(0.97, 0.94),
                    background_color=(0.06, 0.05, 0.10, 1), auto_dismiss=False)

        def detecter(*_):
            cadre.coins = [list(c) for c in (trouver_coins(im) or par_defaut)]
            cadre._dessiner()

        def sans(*_):
            self.coins_scan.pop(str(chemin), None)
            pop.dismiss()
            self._maj_liste_scan()

        def valider(*_):
            self.coins_scan[str(chemin)] = [tuple(c) for c in cadre.coins]
            pop.dismiss()
            self._maj_liste_scan()

        b_auto.bind(on_press=detecter)
        b_aucun.bind(on_press=sans)
        b_ok.bind(on_press=valider)
        pop.open()

    def _tourner_scan(self, chemin):
        self.rot_scan[str(chemin)] = (int(self.rot_scan.get(str(chemin), 0)) + 90) % 360
        self._maj_liste_scan()

    def _retirer_scan(self, index):
        if 0 <= index < len(self.photos_scan):
            self.photos_scan.pop(index)
            self._maj_liste_scan()

    def _monter_scan(self, index):
        if 0 < index < len(self.photos_scan):
            self.photos_scan[index - 1], self.photos_scan[index] = self.photos_scan[index], self.photos_scan[index - 1]
            self._maj_liste_scan()

    def _vider_scan(self):
        self.photos_scan.clear()
        self.coins_scan.clear()
        self.rot_scan.clear()
        self._maj_liste_scan()
        self._message(self.lbl_res_scan, "File d'attente vidée.", T.MUTED)

    def _maj_liste_scan(self):
        if not hasattr(self, "liste_scan"):
            return
        self.liste_scan.clear_widgets()
        if not self.photos_scan:
            self.lbl_scan_nb.text = "Aucune page ajoutée."
            return
        self.lbl_scan_nb.text = f"{len(self.photos_scan)} page(s) prête(s) à être scannée(s)."
        for i, chemin in enumerate(self.photos_scan):
            row = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(4))
            rot = int(self.rot_scan.get(str(chemin), 0)) % 360
            lbl = Label(text=f"{i+1}. {Path(chemin).name}" + (f"  ({rot}°)" if rot else ""), size_hint_x=0.38,
                        color=T.TEXT, halign="left", valign="middle", font_size="12sp")
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            b_cad = BoutonPro(text="Cadre", size_hint_x=0.17, height=dp(38), font_size="11sp",
                              bg=T.ACTIVE if str(chemin) in self.coins_scan else None)
            b_cad.bind(on_press=lambda _b, ch=chemin: self._cadrer_page(ch))
            b_rot = BoutonPro(text="90°", size_hint_x=0.14, height=dp(38), font_size="12sp")
            b_rot.bind(on_press=lambda _b, ch=chemin: self._tourner_scan(ch))
            b_up = BoutonPro(text="↑", size_hint_x=0.14, height=dp(38), font_size="14sp")
            b_up.bind(on_press=lambda _b, idx=i: self._monter_scan(idx))
            b_x = BoutonPro(text="✕", bg=T.WARN, size_hint_x=0.14, height=dp(38), font_size="14sp")
            b_x.bind(on_press=lambda _b, idx=i: self._retirer_scan(idx))
            row.add_widget(lbl)
            row.add_widget(b_cad)
            row.add_widget(b_rot)
            row.add_widget(b_up)
            row.add_widget(b_x)
            self.liste_scan.add_widget(row)

    def _options_scan(self):
        return {
            "mode": self.sp_scan_mode.text, "sortie": self.sp_scan_sortie.text, "page": self.sp_scan_page.text,
            "police": self.sp_scan_police.text, "redresser": bool(self.sw_scan_redresser.active),
            "rogner": bool(self.sw_scan_rogner.active), "ombres": bool(self.sw_scan_ombres.active),
            "taches": bool(self.sw_scan_taches.active), "maths": bool(self.sw_scan_maths.active),
            "texte_cache": bool(self.sw_scan_cache.active), "poids": self.sp_scan_poids.text,
            "rotations": dict(self.rot_scan), "coins": dict(self.coins_scan),
            "perspective": bool(self.sw_scan_persp.active),
        }

    def _apercu_scan(self, *_):
        if not self.photos_scan:
            self._message(self.lbl_res_scan, "Ajoutez au moins une photo.", T.WARN)
            return
        if self._occupe:
            self._message(self.lbl_res_scan, "Une opération est déjà en cours…", T.MUTED)
            return
        opts, params, chemin = self._options_scan(), dict(self.params_app), self.photos_scan[0]
        self._message(self.lbl_res_scan, "Calcul de l'aperçu (page 1)…", T.MUTED)

        def travail(progres):
            progres(0.2)
            im = apercu_scan(chemin, opts, params)
            progres(0.9)
            return ("ok", im)

        def fin(r):
            if r[0] == "erreur":
                self._message(self.lbl_res_scan, f"Aperçu impossible : {r[1]}", T.WARN)
                return
            self.pb_scan.value = 1
            self._message(self.lbl_res_scan, "Aperçu de la page 1. Si le résultat vous plaît, créez le document.", T.MUTED)
            box = BoxLayout(orientation="vertical", padding=dp(6), spacing=dp(6))
            cadre = CadreImage()
            cadre.set_texture(self._tex(r[1]))
            box.add_widget(cadre)
            b = BoutonPro(text="Fermer", bg=T.BTN)
            box.add_widget(b)
            pop = Popup(title="Aperçu du scanner", content=box, size_hint=(0.96, 0.92),
                        background_color=(0.06, 0.05, 0.10, 1))
            b.bind(on_press=lambda *_: pop.dismiss())
            pop.open()

        self._lancer(travail, fin, self.pb_scan)

    def _exporter_scan_pdf(self, *_):
        if not self.photos_scan:
            self._message(self.lbl_res_scan, "Ajoutez au moins une photo.", T.WARN)
            return
        if self._occupe:
            self._message(self.lbl_res_scan, "Une opération est déjà en cours…", T.MUTED)
            return
        sortie = self.sp_scan_sortie.text
        ext = ".pdf" if sortie == "PDF" else (".txt" if sortie.startswith("Texte") else ".png")
        self._demander_nom("Nom du document scanné", "document_scanne", ext,
                           sortie.startswith("Images"), self._faire_scan_pdf)

    def _faire_scan_pdf(self, nom):
        if self._occupe:
            self._message(self.lbl_res_scan, "Une opération est déjà en cours…", T.MUTED)
            return
        opts, params, fichiers = self._options_scan(), dict(self.params_app), list(self.photos_scan)
        self._lire_cfg()
        sauvegarder_config(self.cfg)
        self._message(self.lbl_res_scan, "Nettoyage des pages en cours…", T.MUTED)

        def travail(progres):
            chemins, sig, resume = scanner_document(fichiers, opts, params, nom or "document_scanne", progres)
            return ("ok", chemins, sig, resume)

        def fin(r):
            if r[0] == "erreur":
                self._message(self.lbl_res_scan, f"Erreur : {r[1]}", T.WARN)
                return
            _, chemins, sig, resume = r
            self._exports = list(chemins)
            self.pb_scan.value = 1
            liste_f = "\n".join(chemins[:3]) + (f"\n… et {len(chemins) - 3} autre(s)" if len(chemins) > 3 else "")
            self._message(self.lbl_res_scan,
                          f"{resume}\n{liste_f}\nSignature KoraStudio : {self._id_sig(sig)}\n"
                          "Les pages restent dans la liste : changez de mode pour comparer.", T.OK)

        self._lancer(travail, fin, self.pb_scan)

    # ------------------------------------------------------------ écran Outils
    def _ecran_outils(self):
        sv, box = scroll_box()
        c_app = Carte("Application")
        b_reg = BoutonPro(text="Réglages : apparence, dossier d'export, valeurs par défaut")
        b_reg.bind(on_press=lambda *_: self._changer_onglet("reglages"))
        c_app.add_widget(b_reg)
        box.add_widget(c_app)

        c = Carte("Préréglages en un geste")
        c.add_widget(Texte(text="Configure format, taille et qualité sur l'onglet Photos.", color=T.MUTED, font_size="12sp"))
        for nom in PRESETS:
            b = BoutonPro(text=nom, height=dp(42))
            b.bind(on_press=lambda _b, n=nom: self._appliquer_preset(n))
            c.add_widget(b)
        box.add_widget(c)

        c_ic = CarteRepliable("Créateur d'icônes Android / Play Store")
        c_ic.add_widget(Texte(text="À partir de la photo affichée dans l'onglet Photos : icônes mdpi à xxxhdpi "
                                   "(carrées et rondes), Play Store 512, visuel 1024x500 et App Store 1024. "
                                   "Les fichiers mipmap gardent les noms exigés par Android.",
                              color=T.MUTED, font_size="11sp"))
        b_ic = BoutonPro(text="Générer le pack d'icônes", bg=T.OK)
        b_ic.bind(on_press=self._pack_icones)
        c_ic.add_widget(b_ic)
        box.add_widget(c_ic)

        c_an = CarteRepliable("GIF ou WEBP animé")
        c_an.add_widget(Texte(text="Assemble les photos importées (2 minimum) en animation. "
                                   "Parfait avec les images extraites d'une vidéo.", color=T.MUTED, font_size="11sp"))
        self.sp_anim_fmt = liste("GIF", ["GIF", "WEBP"])
        c_an.add_widget(ligne("Format", self.sp_anim_fmt))
        self.ti_anim_ms = champ("200", "ms par image", input_filter="int")
        c_an.add_widget(ligne("Durée d'une image (ms)", self.ti_anim_ms))
        self.ti_anim_larg = champ("480", "px", input_filter="int")
        c_an.add_widget(ligne("Largeur (px)", self.ti_anim_larg))
        b_an = BoutonPro(text="Créer l'animation")
        b_an.bind(on_press=self._animer)
        c_an.add_widget(b_an)
        box.add_widget(c_an)

        c_co = CarteRepliable("Collage de photos")
        c_co.add_widget(Texte(text="Grille de toutes les photos importées (36 maximum).", color=T.MUTED, font_size="11sp"))
        self.ti_col_cols = champ("2", "colonnes", input_filter="int")
        c_co.add_widget(ligne("Colonnes", self.ti_col_cols))
        self.ti_col_cell = champ("600", "px", input_filter="int")
        c_co.add_widget(ligne("Taille d'une case (px)", self.ti_col_cell))
        self.ti_col_esp = champ("8", "px", input_filter="int")
        c_co.add_widget(ligne("Espace (px)", self.ti_col_esp))
        self.ti_col_fond = champ("#FFFFFF", "#FFFFFF")
        c_co.add_widget(ligne("Couleur de fond", self.ti_col_fond))
        self.sp_col_fmt = liste("JPG", ["JPG", "PNG", "WEBP"])
        c_co.add_widget(ligne("Format", self.sp_col_fmt))
        b_co = BoutonPro(text="Créer le collage")
        b_co.bind(on_press=self._collage)
        c_co.add_widget(b_co)
        self.pb_outils = ProgressBar(max=1, value=0, size_hint_y=None, height=dp(8))
        c_co.add_widget(self.pb_outils)
        self.lbl_res_outils = Texte(text="", color=T.MUTED, font_size="12sp")
        c_co.add_widget(self.lbl_res_outils)
        c_co.add_widget(self._barre_partage())
        box.add_widget(c_co)

        c_sig = CarteRepliable("Signature KoraStudio")
        c_sig.add_widget(Texte(text="Chaque fichier créé par KoraStudio contient une signature interne. "
                                    "Choisissez un fichier pour vérifier qu'il vient bien de l'application.",
                               color=T.MUTED, font_size="12sp"))
        b_sig = BoutonPro(text="Vérifier un fichier")
        b_sig.bind(on_press=lambda *_: SelecteurPopup("Choisir un fichier", ["*"], False,
                                                      lambda s_, d=None: self._verifier_signature(s_[0])).open())
        c_sig.add_widget(b_sig)
        box.add_widget(c_sig)

        c2 = Carte("Historique")
        b_h = BoutonPro(text="Voir l'historique des conversions")
        b_h.bind(on_press=lambda *_: popup_texte(
            "Historique", "\n".join(lire_log(60)) or "Aucune conversion pour le moment."))
        b_hv = BoutonPro(text="Vider l'historique", bg=T.WARN, height=dp(40))
        b_hv.bind(on_press=lambda *_: popup_texte("Historique", "Historique vidé." if vider_log() else "Impossible de vider l'historique."))
        c2.add_widget(b_h)
        c2.add_widget(b_hv)
        box.add_widget(c2)

        c3 = CarteRepliable("Guide d'astuces")
        for cle, titre in (("photo", "Photos"), ("media", "Média"), ("pdf", "PDF"), ("reglages", "Réglages")):
            c3.add_widget(Texte(text=titre, bold=True, color=T.TIP, font_size="13sp"))
            for a in ASTUCES[cle]:
                c3.add_widget(Texte(text="- " + a, font_size="12sp"))
        box.add_widget(c3)
        return sv

    def _images_outils(self, minimum):
        if len(self.fichiers_photo) < minimum:
            self._message(self.lbl_res_outils,
                          f"Importez au moins {minimum} photo(s) dans l'onglet Photos d'abord.", T.TIP)
            return None
        return list(self.fichiers_photo)

    def _tache_outil(self, fonction, texte):
        """Exécute fonction() -> (ok, message, sortie) en arrière-plan."""
        self._message(self.lbl_res_outils, texte, T.MUTED)

        def travail(progres):
            progres(0.3)
            ok, msg, out = fonction()
            enregistrer_log(f"OUTIL {msg}")
            if ok and out and os.path.isfile(str(out)):
                self._exports = [str(out)]
            return ("ok", ok, msg)

        def fin(r):
            if r[0] == "erreur":
                self._message(self.lbl_res_outils, f"Erreur : {r[1]}", T.WARN)
            else:
                self.pb_outils.value = 1
                self._message(self.lbl_res_outils, r[2], T.OK if r[1] else T.WARN)

        self._lancer(travail, fin, self.pb_outils)

    def _pack_icones(self, *_):
        images = self._images_outils(1)
        if not images:
            return
        source, params = images[self.index_apercu % len(images)], dict(self.params_app)
        self._demander_nom("Nom du dossier d'icônes", Path(source).stem, "", False, lambda nom: self._tache_outil(
            lambda: generer_pack_icones(source, params, nom or None), "Création des icônes…"))

    def _animer(self, *_):
        images = self._images_outils(2)
        if not images:
            return
        fmt, params = self.sp_anim_fmt.text, dict(self.params_app)
        ms, larg = self.ti_anim_ms.text, self.ti_anim_larg.text
        self._demander_nom("Nom de l'animation", "animation", "." + fmt.lower(), False, lambda nom: self._tache_outil(
            lambda: images_vers_anime(images, ms, fmt, larg, 0, params, nom or None), "Création de l'animation…"))

    def _collage(self, *_):
        images = self._images_outils(2)
        if not images:
            return
        params, fmt = dict(self.params_app), self.sp_col_fmt.text
        cols, cell, esp, fond = (self.ti_col_cols.text, self.ti_col_cell.text, self.ti_col_esp.text,
                                 self.ti_col_fond.text)
        qualite = int(self.sl_qualite.value)
        ext = ".jpg" if fmt == "JPG" else "." + fmt.lower()
        self._demander_nom("Nom du collage", "collage", ext, False, lambda nom: self._tache_outil(
            lambda: creer_collage(images, cols, esp, fond, cell, fmt, qualite, params, nom or None),
            "Création du collage…"))

    def _verifier_signature(self, chemin):
        sig = lire_signature(chemin)
        if not sig:
            texte = (f"{Path(chemin).name}\n\nAucune signature KoraStudio trouvée.\n"
                     "Le fichier n'a pas été créé par KoraStudio, ou son format ne stocke pas de métadonnées "
                     "(BMP, PPM, TGA...). Dans ce cas la signature figure dans l'historique.")
        else:
            texte = (f"{Path(chemin).name}\n\nSignature {'VALIDE' if sig['valide'] else 'ALTÉRÉE'}\n"
                     f"Opération : {sig['operation']}\nIdentifiant : {sig['id']}\nDate : {sig['date']}\n\n{sig['signature']}")
        popup_texte("Signature KoraStudio", texte)

    def _appliquer_preset(self, nom):
        base = {k: DEFAULT_CONFIG[k] for k in ("filtre", "taille_cible_ko", "garder_ratio", "fond_transparence", "fond_mode")}
        base.update(PRESETS[nom])
        self._lire_cfg()
        self.cfg.update(base)
        self._pousser_cfg()
        self._changer_onglet("photo")
        self._message(self.lbl_res_photo, f"Préréglage « {nom} » appliqué. Importez vos photos puis convertissez.", T.OK)

    # ------------------------------------------------------------ écran Réglages
    def _ecran_reglages(self):
        sv, box = scroll_box()
        p = self.params_app

        b_ret = BoutonPro(text="< Retour", height=dp(40))
        b_ret.bind(on_press=lambda *_: self._changer_onglet("outils"))
        box.add_widget(b_ret)

        c_id = CarteRepliable("Identité OmniMath")
        c_id.add_widget(Texte(text=(
            f"{OMNIMATH_META['app_name']} v{OMNIMATH_META['version']}\n"
            f"Éditeur : {OMNIMATH_META['suite_name']} ({OMNIMATH_META['developer_account']})\n"
            f"Développeur : {OMNIMATH_META['developer_name']}\n"
            f"Domaine : {OMNIMATH_META['domain']}\n"
            f"Projet lié : {OMNIMATH_META['sibling_app']}\n"
            f"Architecture : {p['architecture_cible']}  •  100 % hors ligne\n"
            f"Pillow {PIL.__version__}"), font_size="12sp"))
        box.add_widget(c_id)

        c_ui = Carte("Apparence")
        r, sw = ligne_switch("Thème sombre", p["theme_sombre"])
        sw.bind(active=lambda _w, v: self._changer_param("theme_sombre", v, reconstruire=True))
        c_ui.add_widget(r)
        r, sw = ligne_switch("Afficher l'image de fond", p["afficher_art_fond"])
        sw.bind(active=lambda _w, v: self._changer_param("afficher_art_fond", v, fond=True))
        c_ui.add_widget(r)
        self.lbl_opacite = Texte(text=f"Visibilité du fond : {int(p['opacite_art_fond'] * 100)} %", font_size="13sp")
        sl = Slider(min=0.1, max=1.0, step=0.05, value=p["opacite_art_fond"], size_hint_y=None, height=dp(34))
        sl.bind(value=self._changer_opacite)
        c_ui.add_widget(self.lbl_opacite)
        c_ui.add_widget(sl)
        sp_style = liste("Image" if p.get("fond_app_mode") != "couleur" else "Couleur unie", ["Image", "Couleur unie"])
        sp_style.bind(text=lambda _w, v: self._changer_style_fond(v))
        c_ui.add_widget(ligne("Style du fond", sp_style))
        self.ti_fond_app = champ(p.get("fond_app_couleur", "#2A1450"), "#2A1450")
        self.ti_fond_app.bind(text=lambda _w, v: self._changer_couleur_fond_app(v))
        c_ui.add_widget(ligne("Couleur unie", self.ti_fond_app))
        self.lbl_diag_fond = Texte(text=diagnostic_fond(), color=T.MUTED, font_size="11sp")
        c_ui.add_widget(self.lbl_diag_fond)
        b_bg = BoutonPro(text="Choisir une image de fond", height=dp(42))
        b_bg.bind(on_press=lambda *_: SelecteurPopup("Choisir l'image de fond", EXT_IMAGES, False,
                                                     lambda s_, d=None: self._choisir_fond(s_[0])).open())
        c_ui.add_widget(b_bg)
        b_bg0 = BoutonPro(text="Revenir à l'image d'origine", height=dp(38))
        b_bg0.bind(on_press=lambda *_: (retirer_fond_utilisateur(), self._recharger_fond()))
        c_ui.add_widget(b_bg0)
        r, sw = ligne_switch("Afficher le logo", p["afficher_logo"])
        sw.bind(active=lambda _w, v: self._changer_param("afficher_logo", v, reconstruire=True))
        c_ui.add_widget(r)
        r, sw = ligne_switch("Afficher les astuces", p["afficher_astuces"])
        sw.bind(active=lambda _w, v: (self._changer_param("afficher_astuces", v), self._astuce_suivante()))
        c_ui.add_widget(r)
        box.add_widget(c_ui)

        c_d = CarteRepliable("Valeurs par défaut")
        sp = liste(p["format_image_defaut"], FORMATS_20)
        sp.bind(text=lambda _w, v: self._defaut_format("format_image_defaut", v, self.sp_fmt))
        c_d.add_widget(ligne("Format photo", sp))
        sp = liste(p["format_audio_defaut"], FORMATS_AUDIO)
        sp.bind(text=lambda _w, v: self._defaut_format("format_audio_defaut", v, self.sp_aud))
        c_d.add_widget(ligne("Format audio", sp))
        sp = liste(p["format_video_defaut"], FORMATS_VIDEO)
        sp.bind(text=lambda _w, v: self._defaut_format("format_video_defaut", v, self.sp_vid))
        c_d.add_widget(ligne("Format vidéo", sp))
        self.lbl_q_def = Texte(text=f"Qualité par défaut : {p['qualite_defaut']} %", font_size="13sp")
        slq = Slider(min=10, max=100, step=1, value=p["qualite_defaut"], size_hint_y=None, height=dp(34))
        slq.bind(value=self._changer_qualite_defaut)
        c_d.add_widget(self.lbl_q_def)
        c_d.add_widget(slq)
        r, sw = ligne_switch("Modifier l'original par défaut", p["ecraser_original_par_defaut"])
        sw.bind(active=self._defaut_ecraser)
        c_d.add_widget(r)
        r, sw = ligne_switch("Réparation auto des images", p["reparation_auto_images"])
        sw.bind(active=lambda _w, v: self._changer_param("reparation_auto_images", v))
        c_d.add_widget(r)
        box.add_widget(c_d)

        c_s = CarteRepliable("Stockage")
        self.ti_set_dossier = champ(p["dossier_export"], "/storage/emulated/0/Download")
        self.ti_set_dossier.bind(focus=lambda _w, f: None if f else self._valider_dossier())
        c_s.add_widget(Texte(text="Dossier d'export (photos, audio, vidéo, PDF)", color=T.MUTED, font_size="12sp"))
        c_s.add_widget(self.ti_set_dossier)
        r, sw = ligne_switch("Nettoyer les fichiers temporaires", p["nettoyage_fichiers_temp"])
        sw.bind(active=lambda _w, v: self._changer_param("nettoyage_fichiers_temp", v))
        c_s.add_widget(r)
        b_cache = BoutonPro(text="Vider le cache maintenant", height=dp(42))
        b_cache.bind(on_press=self._vider_cache)
        c_s.add_widget(b_cache)
        self.lbl_res_settings = Texte(text="", color=T.MUTED, font_size="12sp")
        c_s.add_widget(self.lbl_res_settings)
        box.add_widget(c_s)

        b_reset = BoutonPro(text="Réinitialiser tous les paramètres", bg=T.WARN)
        b_reset.bind(on_press=self._reset_parametres)
        box.add_widget(b_reset)
        return sv

    # --- application immédiate des paramètres
    def _changer_param(self, cle, valeur, reconstruire=False, fond=False):
        self.params_app[cle] = valeur
        self._sauver_params_differe()
        if fond:
            self._col_art.rgba = (1, 1, 1, self._opacite_fond())
            self._col_base.rgba = self._couleur_base()
        if reconstruire:
            self.onglet = "reglages"
            Clock.schedule_once(lambda dt: self._reconstruire(), 0)

    def _changer_style_fond(self, v):
        self.params_app["fond_app_mode"] = "couleur" if v == "Couleur unie" else "image"
        self._sauver_params_differe()
        self._recharger_fond()

    def _changer_couleur_fond_app(self, v):
        self.params_app["fond_app_couleur"] = v.strip() or "#2A1450"
        self._sauver_params_differe()
        self._recharger_fond()

    def _choisir_fond(self, chemin):
        ok = definir_fond_utilisateur(chemin)
        self._recharger_fond()
        if not ok:
            self.lbl_diag_fond.text = "Image illisible : choisissez un autre fichier."

    def _changer_opacite(self, _w, v):
        self.params_app["opacite_art_fond"] = round(float(v), 2)
        self.lbl_opacite.text = f"Visibilité du fond : {int(v * 100)} %"
        self._col_art.rgba = (1, 1, 1, self._opacite_fond())
        self._sauver_params_differe()

    def _changer_qualite_defaut(self, _w, v):
        self.params_app["qualite_defaut"] = int(v)
        self.lbl_q_def.text = f"Qualité par défaut : {int(v)} %"
        self.sl_qualite.value = int(v)
        self._sauver_params_differe()

    def _defaut_format(self, cle, valeur, widget_cible):
        self.params_app[cle] = valeur
        widget_cible.text = valeur
        self._sauver_params_differe()

    def _defaut_ecraser(self, _w, v):
        self.params_app["ecraser_original_par_defaut"] = bool(v)
        self.sw_modif.active = bool(v)
        self._sauver_params_differe()

    def _valider_dossier(self):
        d = self.ti_set_dossier.text.strip() or PARAMETRES_DEFAUT["dossier_export"]
        if os.path.isdir(d) and os.access(d, os.W_OK):
            self.params_app["dossier_export"] = d
            self._message(self.lbl_res_settings, "Dossier d'export enregistré.", T.OK)
        else:
            self.params_app["dossier_export"] = d
            self._message(self.lbl_res_settings,
                          "Dossier introuvable ou non inscriptible : les fichiers seront créés à côté de l'original.", T.TIP)
        self._sauver_params_differe()

    def _sauver_params_differe(self):
        if self._ev_sauve is not None:
            self._ev_sauve.cancel()
        self._ev_sauve = Clock.schedule_once(lambda dt: sauvegarder_parametres_app(self.params_app), 0.5)

    def _vider_cache(self, *_):
        n = nettoyer_temp()
        self._miniatures.clear()
        self._message(self.lbl_res_settings, f"Cache vidé ({n} fichier(s) supprimé(s)).", T.OK)

    def _reset_parametres(self, *_):
        self.params_app = PARAMETRES_DEFAUT.copy()
        sauvegarder_parametres_app(self.params_app)
        self.onglet = "reglages"
        self._reconstruire()


if __name__ == "__main__":
    KoraStudioApp().run()
