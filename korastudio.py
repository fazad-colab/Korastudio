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
from PIL import Image, ImageOps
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
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image as KivyImage
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.widget import Widget
from kivy.uix.scatter import Scatter
from kivy.uix.scrollview import ScrollView
from kivy.uix.stencilview import StencilView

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
import classeur_documents
import fiche_revision
import identite_admin
import invitation
import lecture_voix
import mise_a_jour
from parametres_omnimath import (
    OMNIMATH_META, PARAMETRES_DEFAUT, charger_parametres_app, sauvegarder_parametres_app,
    dossier_donnees,
)

from ui_pro import (T, appliquer_theme, police_pour, Popup, Texte, Carte, CarteRepliable, BoutonPro, BoutonIcone,
                    Tuile, LigneMenu, OngletNav, Icone, Barre, champ, liste, ligne, ligne_switch, curseur_reglable,
                    surface, icone)
from ui_selecteur import SelecteurPopup
import accords_korastudio
import formats_fichiers as FF
from lecteur_client import LECTEUR
from ui_accords import EcranAccords
from ui_apercu import LecteurAudio, MiniLecteur, ouvrir_apercu
from ui_bibliotheque import EcranBibliotheque
from ui_texture import texture_pil
from ui_vignettes import BandeVignettes

# Formats proposés à l'import : tout ce que l'application sait ouvrir (plus de 60 formats d'image, 120 d'audio/vidéo).
EXT_IMAGES = sorted(set(EXT_IMAGES) | {f"*.{e}" for e in FF.IMAGES if FF.affichable_par_pil(f"x.{e}")})
EXT_MEDIA = FF.motifs("audio") + FF.motifs("video")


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
        "Mode « Économie d'encre » : gris clair et fonds effacés, idéal avant d'imprimer.",
        "« Ultra léger » réduit le PDF au minimum pour économiser vos données mobiles.",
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
    "classeur": [
        "Tapez un mot du cours (« limites », « Pythagore ») : la recherche lit le texte de tous vos scans.",
        "« Lire » fait lire le document à voix haute : pratique pour réviser en écoutant.",
        "« Fiche » repère définitions, propriétés et formules pour en faire une fiche de révision.",
    ],
    "admin": [
        "Recto-verso : photographiez chaque face de la carte, KoraStudio les place sur une seule page A4.",
        "Photo d'identité : prenez-vous devant un mur clair et uni pour un fond blanc réussi.",
        "Votre signature est gardée sur le téléphone : dessinez-la une fois, réutilisez-la partout.",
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

def scroll_box():
    sv = ScrollView(do_scroll_x=False, bar_width=dp(2), bar_color=(1, 1, 1, 0.25),
                    bar_inactive_color=(1, 1, 1, 0))
    box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(12),
                    padding=(dp(14), dp(12), dp(14), dp(24)))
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


class FeuilleInfo(ModalView):
    """Message simple et lisible : carte sombre arrondie, texte, bouton OK. Remplace l'ancienne fenêtre noire."""

    def __init__(self, titre, texte, **kw):
        super().__init__(size_hint=(0.92, None), background="", background_color=(0, 0, 0, 0.55),
                         auto_dismiss=True, **kw)
        cadre = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        surface(cadre, T.BARRE[:3] + (1,), rayon=22)
        cadre.add_widget(Texte(text=titre, bold=True, font_size="16sp"))
        self._corps = Texte(text=texte, font_size="13sp")
        self._defil = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self._defil.add_widget(self._corps)
        cadre.add_widget(self._defil)
        b = BoutonPro(text="OK", variante="primaire", height=dp(46))
        b.bind(on_press=lambda *_: self.dismiss())
        cadre.add_widget(b)
        self.add_widget(cadre)
        self._cadre = cadre
        self._corps.bind(height=self._ajuster)
        Window.bind(height=self._ajuster)
        self._ajuster()

    def _ajuster(self, *_):
        voulu = self._corps.height + dp(14 * 2 + 22 + 44 + 20)
        self.height = max(dp(160), min(voulu, Window.height * 0.82))

    def on_dismiss(self, *a):
        try:
            Window.unbind(height=self._ajuster)
        except Exception:
            pass


def popup_texte(titre, texte):
    v = FeuilleInfo(titre, texte)
    v.open()
    return v


# --------------------------------------------------------------------------- application

class CadreImage(BoxLayout):
    """Cadre sombre contenant une image ; vide = rien d'affiché (plus de grand rectangle blanc)."""

    def __init__(self, **kw):
        super().__init__(**kw)
        with self.canvas.before:
            Color(0.02, 0.015, 0.045, 0.92)
            self._r = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(10)])
        self.bind(pos=self._maj, size=self._maj)
        with self.canvas.before:
            self._c_vide = Color(1, 1, 1, 0.16)
            self._vide = Rectangle(texture=icone("image"), size=(dp(36), dp(36)))
        self.img = image_contenue()
        self.img.opacity = 0
        self.add_widget(self.img)

    def _maj(self, *_):
        self._r.pos, self._r.size = self.pos, self.size
        cote = min(dp(36), self.height)
        self._vide.size = (cote, cote)
        self._vide.pos = (self.center_x - cote / 2, self.center_y - cote / 2)

    def set_texture(self, tex):
        self.img.texture = tex
        self.img.opacity = 1 if tex is not None else 0
        self._c_vide.a = 0 if tex is not None else 0.16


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


class ZoneSignature(Widget):
    """Zone blanche où l'on dessine sa signature au doigt."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.traits = []
        with self.canvas.before:
            Color(1, 1, 1, 1)
            self._fond = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(10)])
        self.bind(pos=self._maj, size=self._maj)

    def _maj(self, *_):
        self._fond.pos, self._fond.size = self.pos, self.size

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False
        touch.grab(self)
        with self.canvas:
            Color(0.06, 0.10, 0.38, 1)
            touch.ud["ligne"] = Line(points=[touch.x, touch.y], width=dp(2.2))
        self.traits.append([(touch.x, touch.y)])
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is self and "ligne" in touch.ud:
            touch.ud["ligne"].points += [touch.x, touch.y]
            self.traits[-1].append((touch.x, touch.y))
            return True
        return False

    def on_touch_up(self, touch):
        if touch.grab_current is self:
            touch.ungrab(self)
            return True
        return False

    def effacer(self):
        self.canvas.clear()
        self.traits = []

    def traits_normalises(self):
        w, h = max(1, self.width), max(1, self.height)
        return [[((x - self.x) / w, (y - self.y) / h) for x, y in t] for t in self.traits]


class NomPopup(Popup):
    """Demande le nom du fichier ; « _korastudio » est toujours ajouté."""

    def __init__(self, titre, defaut, ext, multi, callback, **kw):
        super().__init__(title=titre, size_hint=(0.92, None), height=dp(340), auto_dismiss=False, **kw)
        self.callback, self.defaut, self.ext, self.multi = callback, defaut or "", ext, multi
        clair = T.MUTED
        box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        box.add_widget(Texte(text="Choisissez le nom du fichier. Le suffixe « _korastudio » est toujours ajouté.",
                             font_size="12sp", color=clair))
        self.ti = champ(self.defaut, "Nom du fichier", size_hint_y=None, height=dp(46))
        self.ti.bind(text=self._maj)
        box.add_widget(self.ti)
        if multi:
            box.add_widget(Texte(text="Plusieurs fichiers : ils seront numérotés. Laissez vide pour garder leurs noms d'origine.",
                                 font_size="11sp", color=T.MUTED))
        self.lbl = Texte(text="", font_size="13sp", bold=True, color=T.ACCENT)
        box.add_widget(self.lbl)
        bar = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        b1 = BoutonPro(text="Annuler")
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
        try:  # ML Kit & co doivent être chargés depuis CE thread, sinon « ClassNotFoundException » plus tard
            import compat_android
            compat_android.precharger_classes_java()
        except Exception:
            pass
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
        self._lbls_partage = []  # messages de partage affichés dans la page (plus de fenêtre d'erreur)
        self._dernier_doc_id = None   # dernier scan classé dans « Mes documents »
        self._info_maj = None         # mise à jour disponible (dict) ou None
        self._qr_texture = None
        self._dossier_admin = None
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
        """Rien ne démarre (permissions, mises à jour, serveur) avant que les accords soient acceptés."""
        if accords_korastudio.accords_valides(str(dossier_donnees())):
            self._demarrer_services()
        else:
            Clock.schedule_once(lambda dt: self._afficher_accords(), 0)

    def _afficher_accords(self):
        EcranAccords(str(dossier_donnees()), OMNIMATH_META["version"], suite=self._demarrer_services).open()

    def _ouvrir_accords(self, *_):
        EcranAccords(str(dossier_donnees()), OMNIMATH_META["version"], consultation=True).open()

    def _demarrer_services(self):
        if self.params_app.get("nettoyage_fichiers_temp"):
            nettoyer_temp()
        self._demander_permissions()
        Clock.schedule_once(lambda dt: LECTEUR.demarrer(), 1.0)   # retrouve une musique déjà en cours dans le service
        self._ev_astuce = Clock.schedule_interval(lambda dt: self._astuce_suivante(), 14)
        if self.params_app.get("mise_a_jour_auto", True):
            self._verifier_maj(forcer=False)
        try:                                   # envoie les signatures en attente si un compte est connecté
            from ecran_compte import client as _cl, en_arriere_plan as _bg
            _c = _cl(str(dossier_donnees()))
            if _c.connecte:
                _bg(_c.envoyer_file, lambda _r: None, lambda _e: None)
        except Exception:
            pass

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
            demandes = [getattr(Permission, n) for n in noms if hasattr(Permission, n)]
            demandes.append("android.permission.POST_NOTIFICATIONS")   # notification de lecture (Android 13+)
            request_permissions(demandes)
        except Exception:
            pass  # hors Android

    def _touche(self, _win, key, *_):
        if key == 27:  # bouton retour Android
            ouverts = [w for w in Window.children if isinstance(w, ModalView)]
            if ouverts:  # une fenêtre (aperçu, sélecteur, menu) est ouverte : on ferme d'abord celle-là
                haut = ouverts[0]
                getattr(haut, "fermer", haut.dismiss)()
                return True
            if self.onglet == "biblio" and self.ecran_biblio.retour():   # revient d'un écran dans « Fichiers »
                return True
            if self.onglet in ("reglages", "admin"):
                self._changer_onglet("outils")
                return True
            if self.onglet == "classeur":
                lecture_voix.arreter()
                self._changer_onglet("scanner")
                return True
            if self.onglet != "scanner":
                self._changer_onglet("scanner")
                return True
        return False

    def _construire_racine(self):
        self._lbls_partage = []
        racine = BoxLayout(orientation="vertical")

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

        # ---- barre d'application
        header = BoxLayout(size_hint_y=None, height=dp(64), padding=[dp(16), dp(10), dp(14), dp(10)], spacing=dp(12))
        with header.canvas.before:
            Color(*T.BARRE)
            fond_haut = Rectangle()
            Color(*T.CONTOUR)
            trait_haut = Rectangle()

        def maj_haut(w, *_):
            fond_haut.pos, fond_haut.size = w.pos, w.size
            trait_haut.pos, trait_haut.size = w.pos, (w.width, dp(1))
        header.bind(pos=maj_haut, size=maj_haut)
        if self.params_app["afficher_logo"] and self.logo_path:
            logo = BoxLayout(size_hint=(None, None), size=(dp(44), dp(44)))
            with logo.canvas.before:
                Color(1, 1, 1, 1)
                carre = RoundedRectangle(source=self.logo_path, pos=logo.pos, size=logo.size, radius=[dp(12)])
            logo.bind(pos=lambda w, v: setattr(carre, "pos", v), size=lambda w, v: setattr(carre, "size", v))
            header.add_widget(logo)
        bloc = BoxLayout(orientation="vertical")
        for texte, taille, couleur, gras, valign in (("KoraStudio", "18sp", T.TEXT, True, "bottom"),
                                                     ("par OmniMath  •  hors ligne", "11sp", T.MUTED, False, "top")):
            lbl = Label(text=texte, font_size=taille, color=couleur, bold=gras, halign="left", valign=valign,
                        shorten=True)
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            bloc.add_widget(lbl)
        header.add_widget(bloc)
        header.add_widget(BoutonIcone("reglages", lambda *_: self._changer_onglet("reglages"),
                                      pos_hint={"center_y": 0.5}))
        racine.add_widget(header)

        # ---- bannière « nouvelle version » (cachée tant qu'il n'y a rien à annoncer)
        self.btn_maj = BoutonPro(text="", variante="primaire", height=0, font_size="12sp")
        self.btn_maj.opacity, self.btn_maj.disabled = 0, True
        self.btn_maj.halign = "left"
        self.btn_maj.bind(size=lambda w, sz: setattr(w, "text_size", (sz[0] - dp(16), None)))
        self.btn_maj.bind(on_press=self._ouvrir_telechargement)
        racine.add_widget(self.btn_maj)

        # ---- écrans
        self.zone_ecran = BoxLayout()
        self.ecran_photo = self._ecran_photo()
        self.ecran_media = self._ecran_media()
        self.ecran_scanner = self._ecran_scanner()
        self.ecran_pdf = self._ecran_pdf()
        self.ecran_outils = self._ecran_outils()
        self.ecran_reglages = self._ecran_reglages()
        self.ecran_classeur = self._ecran_classeur()
        self.ecran_admin = self._ecran_admin()
        self.ecran_biblio = EcranBibliotheque(self)
        racine.add_widget(self.zone_ecran)

        # ---- astuce discrète
        self.zone_astuce = BoxLayout(size_hint_y=None, height=dp(48), padding=[dp(14), dp(2), dp(14), dp(4)])
        self.bandeau = BoutonPro(text="", variante="discret", height=dp(42), font_size="11sp", bold=False)
        self.bandeau.halign, self.bandeau.valign = "left", "middle"
        self.bandeau.bind(size=lambda w, s: setattr(w, "text_size", (s[0] - dp(24), s[1])))
        self.bandeau.bind(on_release=lambda *_: popup_texte("Astuce", self.bandeau.text))
        self.zone_astuce.add_widget(self.bandeau)
        racine.add_widget(self.zone_astuce)

        # ---- navigation du bas
        nav = BoxLayout(size_hint_y=None, height=dp(62), padding=[dp(4), 0])
        with nav.canvas.before:
            Color(*T.BARRE)
            fond_nav = Rectangle()
            Color(*T.CONTOUR)
            trait_nav = Rectangle()

        def maj_nav(w, *_):
            fond_nav.pos, fond_nav.size = w.pos, w.size
            trait_nav.pos, trait_nav.size = (w.x, w.top - dp(1)), (w.width, dp(1))
        nav.bind(pos=maj_nav, size=maj_nav)
        self.nav_btns = {}
        for cle, txt, ic in (("scanner", "Scanner", "scan"), ("photo", "Photos", "image"),
                             ("media", "Média", "media"), ("biblio", "Fichiers", "dossier"),
                             ("pdf", "Notes", "note"), ("outils", "Plus", "grille")):
            b = OngletNav(txt, ic)
            b.bind(on_release=lambda _b, k=cle: self._changer_onglet(k))
            self.nav_btns[cle] = b
            nav.add_widget(b)
        self.mini_lecteur = MiniLecteur()
        racine.add_widget(self.mini_lecteur)
        racine.add_widget(nav)

        self._changer_onglet(self.onglet)
        self._maj_infos_visu()
        self._sync_photos()
        self._maj_liste_scan()
        self._afficher_maj()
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
        actif = {"reglages": "outils", "admin": "outils", "classeur": "scanner"}.get(nom, nom)
        for k, b in self.nav_btns.items():
            b.activer(k == actif)
        self.zone_ecran.add_widget({
            "scanner": self.ecran_scanner, "photo": self.ecran_photo, "media": self.ecran_media,
            "pdf": self.ecran_pdf, "outils": self.ecran_outils, "reglages": self.ecran_reglages,
            "classeur": self.ecran_classeur, "admin": self.ecran_admin, "biblio": self.ecran_biblio}[nom])
        if nom == "classeur":
            self._maj_classeur()
        if nom == "biblio":
            self.ecran_biblio.a_l_ouverture()
        self._astuce_suivante()

    def _astuce_suivante(self):
        visible = bool(self.params_app.get("afficher_astuces", True))
        self.zone_astuce.height = dp(48) if visible else 0
        self.zone_astuce.opacity = 1 if visible else 0
        self.zone_astuce.disabled = not visible
        self.bandeau.text = random.choice(ASTUCES.get(self.onglet, ASTUCES["photo"])) if visible else ""

    # ------------------------------------------------------------ partage
    def _barre_partage(self):
        """Boutons WhatsApp / WhatsApp Business / autres applications / Téléchargements + message en clair."""
        zone = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        zone.bind(minimum_height=zone.setter("height"))
        zone.add_widget(Texte(text="Envoyer le dernier fichier créé", color=T.MUTED, font_size="12sp"))
        rang = BoxLayout(size_hint_y=None, height=dp(72), spacing=dp(6))
        for txt, ic, fn in (("WhatsApp", "bulle", lambda *_: self._partager("whatsapp")),
                            ("Business", "bulle", lambda *_: self._partager("business")),
                            ("Autres", "partage", lambda *_: self._partager(None)),
                            ("Enregistrer", "telecharger", lambda *_: self._enregistrer_telechargements())):
            rang.add_widget(Tuile(txt, ic, fn, height=dp(72)))
        zone.add_widget(rang)
        lbl = Texte(text="", color=T.MUTED, font_size="12sp")
        self._lbls_partage.append(lbl)
        zone.add_widget(lbl)
        return zone

    def _info_partage(self, texte, couleur=None):
        """Affiche le résultat du partage sous les boutons (sans fenêtre)."""
        for lbl in self._lbls_partage:
            self._message(lbl, texte, couleur or T.MUTED)

    def _lancer_partage(self, fonction):
        if not self._exports:
            self._info_partage("Créez d'abord un fichier : le partage envoie le dernier résultat.", T.TIP)
            return
        fichiers = list(self._exports)

        def tache():
            try:
                ok, msg = fonction(fichiers)
            except Exception as e:
                ok, msg = False, str(e)
            Clock.schedule_once(lambda dt: self._info_partage(msg, T.OK if ok else T.WARN))

        threading.Thread(target=tache, daemon=True).start()

    def _module_partage(self):
        """Charge partage_android ; sinon explique quoi faire au lieu de planter."""
        try:
            import partage_android
            return partage_android
        except ImportError:
            self._info_partage("Le fichier partage_android.py est introuvable : ajoutez-le au dépôt GitHub, "
                               "à côté de korastudio.py, puis recompilez l'application.", T.WARN)
            return None

    def _partager(self, cle=None):
        pa = self._module_partage()
        if pa is not None:
            self._lancer_partage(lambda f: pa.partager(f, cle))

    def _enregistrer_telechargements(self):
        pa = self._module_partage()
        if pa is not None:
            self._lancer_partage(pa.publier_telechargements)

    def _message(self, label, texte, couleur=None):
        label.text = texte
        label.color = couleur or T.TEXT

    # ------------------------------------------------------------ utilitaires communs
    @staticmethod
    def _id_sig(sig):
        parts = str(sig).split("|")
        return f"{parts[5]}" if len(parts) > 5 else "historique"

    def _tex(self, im):
        return texture_pil(im)

    def _demander_nom(self, titre, defaut, ext, multi, suite):
        NomPopup(titre, defaut, ext, multi, suite).open()

    def _nom_defaut_photo(self):
        return Path(self.fichiers_photo[self.index_apercu]).stem if len(self.fichiers_photo) == 1 else ""

    # ------------------------------------------------------------ écran Photos
    def _ecran_photo(self):
        sv, box = scroll_box()
        cfg = self.cfg

        # --- import
        c1 = Carte("Mes photos", icone_nom="image")
        self.lbl_photos = Texte(text="Aucune photo importée.", color=T.MUTED, font_size="13sp")
        c1.add_widget(self.lbl_photos)
        self.bande_photos = BandeVignettes(on_ordre=self._ordre_photos, on_ouvrir=self._ouvrir_photo_grand,
                                           on_retirer=self._retirer_photo)
        c1.add_widget(self.bande_photos)
        rang = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        b_imp = BoutonPro(text="Importer", variante="primaire", icone_nom="plus")
        b_imp.bind(on_press=self._ouvrir_import_photos)
        b_diag = BoutonPro(text="Vérifier", size_hint_x=0.6)
        b_diag.bind(on_press=self._verifier_extensions)
        b_vide = BoutonPro(text="Vider", variante="texte", size_hint_x=0.45)
        b_vide.bind(on_press=self._vider_photos)
        for b in (b_imp, b_diag, b_vide):
            rang.add_widget(b)
        c1.add_widget(rang)
        box.add_widget(c1)

        # --- comparaison actuelle / résultat
        c_v = Carte("Aperçu avant / après", icone_nom="oeil")
        self.lbl_banniere = Texte(text="", bold=True, font_size="13sp")
        c_v.add_widget(self.lbl_banniere)
        duo = BoxLayout(size_hint_y=None, height=dp(310), spacing=dp(8))
        for cle, titre in (("act", "Original"), ("res", "Résultat")):
            col = BoxLayout(orientation="vertical", spacing=dp(4))
            col.add_widget(Texte(text=titre, bold=True, color=T.MUTED, font_size="12sp", halign="center"))
            cadre = CadreImage()
            info = Texte(text="", font_size="11sp", halign="center")
            b_plein = BoutonPro(text="Agrandir", icone_nom="recherche", font_size="12sp", height=dp(38))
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
        b_p = BoutonPro(text="Précédent", height=dp(42), font_size="12sp")
        b_p.bind(on_press=lambda *_: self._nav_apercu(-1))
        b_d = BoutonPro(text="Retirer", bg=T.WARN, height=dp(42), font_size="12sp")
        b_d.bind(on_press=self._supprimer_photo_courante)
        b_s = BoutonPro(text="Suivant", height=dp(42), font_size="12sp")
        b_s.bind(on_press=lambda *_: self._nav_apercu(1))
        for b in (b_p, b_d, b_s):
            nav.add_widget(b)
        c_v.add_widget(nav)
        box.add_widget(c_v)

        # --- format & taille
        c2 = CarteRepliable("Format et taille", ouverte=True, icone_nom="reglages")
        self.sp_fmt = liste(cfg["format_cible"], FORMATS_20)
        c2.add_widget(ligne("Format (20 choix)", self.sp_fmt))
        self.sp_size = liste(cfg["taille_preset"], TAILLES_PRESET)
        c2.add_widget(ligne("Taille", self.sp_size))
        self.ti_size_custom = champ(cfg["taille_custom"], "ex : 825x825")
        c2.add_widget(ligne("Taille perso (LxH)", self.ti_size_custom))
        r, self.sw_ratio = ligne_switch("Garder les proportions", cfg["garder_ratio"])
        c2.add_widget(r)
        self.lbl_qualite = Texte(text="", font_size="13sp")
        self.sl_qualite = curseur_reglable(min=10, max=100, step=1, value=int(cfg["qualite"]))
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
        cf = CarteRepliable("Arrière-plan de la photo", icone_nom="image")
        self.sp_fond_mode = liste(cfg["fond_mode"], FONDS_MODES)
        cf.add_widget(ligne("Mode", self.sp_fond_mode))
        cf.add_widget(Texte(text="Supprimer le fond rend la photo transparente (PNG, WEBP). Fonctionne mieux sur un fond uni. "
                                 "Si le sujet est mordu, baissez la tolérance ; s'il reste du fond, augmentez-la.",
                            color=T.MUTED, font_size="11sp"))
        self.lbl_tol = Texte(text="", font_size="13sp")
        self.sl_tol = curseur_reglable(min=5, max=120, step=1, value=_f(cfg["fond_tolerance"], 40))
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
        c3 = CarteRepliable("Retouche", icone_nom="etoile")
        self.sp_filtre = liste(cfg["filtre"], FILTRES)
        c3.add_widget(ligne("Filtre", self.sp_filtre))
        self.sp_rot = liste(cfg["rotation"], ["0", "90", "180", "270"])
        c3.add_widget(ligne("Rotation", self.sp_rot))
        c3.add_widget(Texte(text="Luminosité  /  Contraste  /  Netteté  (1.0 = normal)", color=T.MUTED, font_size="12sp"))
        g = GridLayout(cols=3, spacing=dp(6), size_hint_y=None, height=dp(46))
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
        g = GridLayout(cols=4, spacing=dp(6), size_hint_y=None, height=dp(46))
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
        c4 = CarteRepliable("Recadrage (% par bord)", icone_nom="cadrer")
        g = GridLayout(cols=4, spacing=dp(6), size_hint_y=None, height=dp(46))
        self.ti_crop_l = champ(cfg["crop_gauche"], "Gauche", input_filter="float")
        self.ti_crop_t = champ(cfg["crop_haut"], "Haut", input_filter="float")
        self.ti_crop_r = champ(cfg["crop_droite"], "Droite", input_filter="float")
        self.ti_crop_b = champ(cfg["crop_bas"], "Bas", input_filter="float")
        for w in (self.ti_crop_l, self.ti_crop_t, self.ti_crop_r, self.ti_crop_b):
            g.add_widget(w)
        c4.add_widget(g)
        box.add_widget(c4)

        # --- actions : Convertir et Réparer sont deux boutons distincts
        c5 = Carte("Terminer", icone_nom="coche")
        c5.add_widget(Texte(text="Convertir : applique le format, la taille, le fond et les retouches choisis.",
                            color=T.MUTED, font_size="11sp"))
        b_go = BoutonPro(text="Convertir", bg=T.OK, height=dp(52), font_size="15sp")
        b_go.bind(on_press=self._convertir_photos)
        c5.add_widget(b_go)
        c5.add_widget(Texte(text="Réparer : corrige une photo abîmée ou une mauvaise extension, sans rien changer d'autre.",
                            color=T.MUTED, font_size="11sp"))
        b_rep = BoutonPro(text="Réparer la photo")
        b_rep.bind(on_press=self._reparer_photos)
        c5.add_widget(b_rep)
        b_pdf = BoutonPro(text="Assembler en un seul PDF")
        b_pdf.bind(on_press=self._photos_en_pdf)
        c5.add_widget(b_pdf)
        b_save = BoutonPro(text="Mémoriser ces réglages", height=dp(40), variante="texte")
        b_save.bind(on_press=lambda *_: self._sauver_cfg())
        c5.add_widget(b_save)
        self.pb_photo = Barre(max=1, value=0)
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
        self._sync_photos()
        if self.fichiers_photo:
            courante = self.fichiers_photo[self.index_apercu % len(self.fichiers_photo)]
            if courante not in self._miniatures:      # décodage hors du thread principal : l'écran reste réactif
                if hasattr(self, "lbl_banniere"):
                    self.lbl_banniere.text = "Chargement de la photo…"
                self._precharger_photo(courante, self._maj_infos_visu)
                return
        self._maj_infos_visu()

    def _vider_photos(self, *_):
        self.fichiers_photo.clear()
        self._miniatures.clear()
        self.index_apercu = 0
        self.lbl_photos.text = "Aucune photo importée."
        self._sync_photos()
        self._maj_infos_visu()

    # --- vignettes : voir, agrandir, réordonner
    def _sync_photos(self):
        if not hasattr(self, "bande_photos"):
            return
        self.bande_photos.definir(self.fichiers_photo)
        if self.fichiers_photo:
            self.lbl_photos.text = (f"{len(self.fichiers_photo)} photo(s). Touchez pour agrandir ; "
                                    "maintenez puis glissez pour changer l'ordre.")

    def _ordre_photos(self, ordre):
        courante = self.fichiers_photo[self.index_apercu] if self.fichiers_photo else None
        self.fichiers_photo[:] = ordre
        if courante in ordre:
            self.index_apercu = ordre.index(courante)
        self._maj_infos_visu()

    def _ouvrir_photo_grand(self, chemin):
        ouvrir_apercu(chemin, on_modifie=lambda nouveau, ancien=chemin: self._remplacer_photo(ancien, nouveau))

    def _remplacer_photo(self, ancien, nouveau):
        if ancien in self.fichiers_photo:
            self.fichiers_photo[self.fichiers_photo.index(ancien)] = nouveau
            self._miniatures.pop(ancien, None)
            self._infos_cache.pop(ancien, None)
            self._sync_photos()
            self._maj_infos_visu()

    def _retirer_photo(self, chemin):
        if chemin in self.fichiers_photo:
            self.fichiers_photo.remove(chemin)
            self._miniatures.pop(chemin, None)
            self.index_apercu = min(self.index_apercu, max(len(self.fichiers_photo) - 1, 0))
            if not self.fichiers_photo:
                self.lbl_photos.text = "Aucune photo importée."
            self._sync_photos()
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
        self._sync_photos()
        self._maj_infos_visu()

    def _nav_apercu(self, delta):
        if self.fichiers_photo:
            self.index_apercu = (self.index_apercu + delta) % len(self.fichiers_photo)
            self._maj_infos_visu()

    # --- aperçus (miniature en cache, rendu debouncé) + calcul exact du poids en arrière-plan
    @staticmethod
    def _miniature_rapide(chemin):
        """JPEG/PNG sains : décodage directement à taille réduite (5 à 10 fois plus rapide que la photo entière)."""
        if Path(chemin).suffix.lower() not in (".jpg", ".jpeg", ".png"):
            return None
        try:
            with Image.open(chemin) as im:
                taille = im.size
                im.draft("RGB", (1440, 1440))
                im = ImageOps.exif_transpose(im)
                im.thumbnail((720, 720))
                return (im.convert("RGB"), "OK", taille)
        except Exception:
            return None            # fichier abîmé : le chemin lent sait le réparer

    def _precharger_photo(self, chemin, suite):
        """Prépare la miniature dans un thread, puis appelle suite() dans le thread principal (écran jamais figé)."""
        def tache():
            self._miniature(chemin)
            Clock.schedule_once(lambda dt: suite())
        threading.Thread(target=tache, daemon=True).start()

    def _miniature(self, chemin):
        if chemin not in self._miniatures:
            try:
                rapide = self._miniature_rapide(chemin)
                if rapide is not None:
                    self._miniatures[chemin] = rapide
                    return rapide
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
        self.lbl_banniere.text = f"{self.index_apercu + 1} / {len(self.fichiers_photo)}  •  {Path(chemin).name}"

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
        c = Carte("Fichier audio ou vidéo", icone_nom="media")
        self.lbl_media = Texte(text="Aucun fichier sélectionné.", color=T.MUTED, font_size="13sp")
        c.add_widget(self.lbl_media)
        self.lbl_duree = Texte(text="", bold=True, font_size="13sp")
        c.add_widget(self.lbl_duree)
        self.zone_lecteur = BoxLayout(size_hint_y=None, height=0)
        c.add_widget(self.zone_lecteur)
        b_pick = BoutonPro(text="Choisir un fichier", variante="primaire", icone_nom="dossier")
        b_pick.bind(on_press=lambda *_: SelecteurPopup(
            "Choisir audio ou vidéo", EXT_MEDIA, False,
            lambda s, d=None: self._set_media(s[0], d), self._dernier_dossier).open())
        c.add_widget(b_pick)
        box.add_widget(c)

        cc = Carte("Découpage précis", icone_nom="ciseaux")
        cc.add_widget(Texte(text="Écrivez les temps comme 1:23.456  •  83,5  •  1500ms. Fin vide = jusqu'à la fin.",
                            color=T.MUTED, font_size="11sp"))
        self.ti_cut_debut = champ(cfg["cut_debut"], "00:00:00.000")
        cc.add_widget(ligne("Début", self.ti_cut_debut))
        self.ti_cut_fin = champ(cfg["cut_fin"], "00:00:05.250")
        cc.add_widget(ligne("Fin", self.ti_cut_fin))
        r, self.sw_precis = ligne_switch("Découpe précise (plus lente)", cfg["cut_precis"])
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

        cv = CarteRepliable("Vidéo vers images", icone_nom="image")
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
        self.pb_media = Barre(max=1, value=0)
        cv.add_widget(self.pb_media)
        self.lbl_res_frames = Texte(text="", color=T.MUTED, font_size="12sp")
        cv.add_widget(self.lbl_res_frames)
        box.add_widget(cv)

        c3 = Carte("Changer de format", icone_nom="rotation")
        self.sp_aud = liste(cfg["format_audio_cible"] or self.params_app["format_audio_defaut"], FORMATS_AUDIO)
        c3.add_widget(ligne("Format audio cible", self.sp_aud))
        self.sp_vid = liste(cfg["format_video_cible"] or self.params_app["format_video_defaut"], FORMATS_VIDEO)
        c3.add_widget(ligne("Format vidéo cible", self.sp_vid))
        b1 = BoutonPro(text="Vidéo vers audio", variante="primaire")
        b1.bind(on_press=lambda *_: self._run_media("VIDEO_TO_AUDIO", self.sp_aud.text))
        b2 = BoutonPro(text="Vidéo vers autre vidéo")
        b2.bind(on_press=lambda *_: self._run_media("VIDEO_TO_VIDEO", self.sp_vid.text))
        b3 = BoutonPro(text="Audio vers autre audio")
        b3.bind(on_press=lambda *_: self._run_media("AUDIO_TO_AUDIO", self.sp_aud.text))
        for b in (b1, b2, b3):
            c3.add_widget(b)
        ff = ffmpeg_disponible()
        c3.add_widget(Texte(
            text=("FFmpeg intégré : MP3, AAC/M4A, FLAC, WAV, OGG ; vidéos MP4, MKV, MOV, AVI, TS, FLV "
                  "(WEBM indisponible)." if ff else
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
        self._maj_lecteur_media(chemin)

        def tache():
            d = duree_media(chemin)
            Clock.schedule_once(lambda dt: setattr(
                self.lbl_duree, "text", f"Durée : {fmt_temps(d)}" if d is not None else "Durée : inconnue"))

        threading.Thread(target=tache, daemon=True).start()

    def _maj_lecteur_media(self, chemin):
        """Lecteur directement sous le fichier importé : on écoute (audio) ou on regarde (vidéo) tout de suite."""
        z = self.zone_lecteur
        for w in list(z.children):
            if hasattr(w, "arreter"):
                w.arreter()
        z.clear_widgets()
        if FF.type_de(chemin) == "audio":
            lecteur = LecteurAudio(chemin)
            z.height = lecteur.height
            z.add_widget(lecteur)
        else:
            b = BoutonPro(text="Voir la vidéo", icone_nom="lecture", variante="doux")
            b.bind(on_release=lambda *_: ouvrir_apercu(chemin))
            z.height = dp(46)
            z.add_widget(b)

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

        cs = Carte("Scanner un document", icone_nom="scan")
        cs.add_widget(Texte(
            text="Photographiez un sujet, un TD ou une feuille : KoraStudio redresse la page, efface ombres et "
                 "taches, et recrée une copie propre, prête à imprimer.", color=T.MUTED, font_size="12sp"))
        self.lbl_scan_nb = Texte(text="Aucune page ajoutée.", color=T.MUTED, font_size="13sp")
        cs.add_widget(self.lbl_scan_nb)
        rang = BoxLayout(size_hint_y=None, height=dp(88), spacing=dp(8))
        rang.add_widget(Tuile("Appareil photo", "camera", self._prendre_photo_scan, principal=True, height=dp(88)))
        rang.add_widget(Tuile("Galerie", "image", self._importer_scan_galerie, height=dp(88)))
        cs.add_widget(rang)
        self.bande_scan = BandeVignettes(on_ordre=self._ordre_scan, on_ouvrir=self._menu_page_scan,
                                         on_retirer=self._retirer_scan_chemin)
        cs.add_widget(self.bande_scan)
        self.b_vider_scan = BoutonPro(text="Retirer toutes les pages", variante="texte", height=0)
        self.b_vider_scan.bind(on_release=lambda *_: self._vider_scan())
        cs.add_widget(self.b_vider_scan)
        box.add_widget(cs)

        cm = Carte("Résultat souhaité", icone_nom="fichier")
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

        ca = CarteRepliable("Options avancées", icone_nom="reglages")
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
        b_ap = BoutonPro(text="Aperçu de la page 1", icone_nom="oeil")
        b_ap.bind(on_press=self._apercu_scan)
        cg.add_widget(b_ap)
        b_go = BoutonPro(text="Créer le document", variante="primaire", icone_nom="coche", height=dp(52), font_size="15sp")
        b_go.bind(on_press=self._exporter_scan_pdf)
        cg.add_widget(b_go)
        rang2 = BoxLayout(size_hint_y=None, height=dp(72), spacing=dp(6))
        for txt, ic, fn in (("Écouter", "son", lambda *_: self._lire_doc(self._dernier_doc_id, self.lbl_res_scan)),
                            ("Fiche", "note", lambda *_: self._fiche_doc(self._dernier_doc_id, self.lbl_res_scan)),
                            ("Mes documents", "dossier", lambda *_: self._changer_onglet("classeur"))):
            rang2.add_widget(Tuile(txt, ic, fn, height=dp(72)))
        cg.add_widget(rang2)
        self.pb_scan = Barre(max=1, value=0)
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
        c = Carte("Notes et formules", icone_nom="note")
        self.ti_pdf_nom = champ(self.cfg["note_pdf_nom"], "Nom du fichier")
        c.add_widget(ligne("Nom du PDF", self.ti_pdf_nom))
        self.ti_pdf_titre = champ(self.cfg["note_pdf_titre"], "Titre (facultatif)")
        c.add_widget(ligne("Titre", self.ti_pdf_titre))
        self.sp_pdf_taille = liste(self.cfg["note_pdf_taille"], ["9", "10", "11", "12", "14", "16"])
        c.add_widget(ligne("Taille du texte", self.sp_pdf_taille))
        self.sp_modele = liste("Choisir un modèle…", ["Choisir un modèle…"] + list(MODELES_PDF))
        self.sp_modele.bind(text=self._appliquer_modele)
        c.add_widget(ligne("Modèle", self.sp_modele))

        c.add_widget(Texte(text="Symboles mathématiques", color=T.MUTED, font_size="12sp"))
        grille = GridLayout(cols=8, spacing=dp(5), size_hint_y=None, height=dp(40) * 3 + dp(10))
        for s in SYMBOLES_MATHS:
            b = BoutonPro(text=s, height=dp(40), font_size="16sp", bold=False)
            b.bind(on_press=lambda _b, sym=s: self.ti_pdf_texte.insert_text(sym))
            grille.add_widget(b)
        c.add_widget(grille)

        r, self.sw_pdf_maths = ligne_switch("Convertir x^2 en x²", True)
        c.add_widget(r)
        self.ti_pdf_texte = champ(self.cfg["note_pdf_texte"], "Écrivez vos notes ici…", multiline=True, size_hint_y=None, height=dp(200))
        self.lbl_compteur = Texte(text="", color=T.MUTED, font_size="12sp")
        self.ti_pdf_texte.bind(text=self._maj_compteur)
        c.add_widget(self.ti_pdf_texte)
        c.add_widget(self.lbl_compteur)
        self._maj_compteur()

        b_pdf = BoutonPro(text="Exporter en PDF", variante="primaire", icone_nom="telecharger", height=dp(52), font_size="15sp")
        b_pdf.bind(on_press=self._exporter_pdf)
        b_clr = BoutonPro(text="Effacer le texte", variante="texte", height=dp(40))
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
        if not hasattr(self, "bande_scan"):
            return
        n = len(self.photos_scan)
        self.bande_scan.definir(self.photos_scan)
        self.b_vider_scan.height = dp(36) if n else 0
        self.b_vider_scan.opacity = 1 if n else 0
        self.b_vider_scan.disabled = not n
        self.lbl_scan_nb.text = (f"{n} page(s) prête(s). Touchez une page pour la voir, la cadrer ou la tourner ; "
                                 "maintenez puis glissez pour changer l'ordre." if n else "Aucune page ajoutée.")

    def _ordre_scan(self, ordre):
        self.photos_scan[:] = ordre

    def _retirer_scan_chemin(self, chemin):
        if chemin in self.photos_scan:
            self._retirer_scan(self.photos_scan.index(chemin))

    def _menu_page_scan(self, chemin):
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        rot = int(self.rot_scan.get(str(chemin), 0)) % 360
        cadree = str(chemin) in self.coins_scan
        box.add_widget(Texte(text=f"Rotation : {rot}°   •   Cadrage : {'oui' if cadree else 'non'}",
                             color=T.MUTED, font_size="12sp"))
        pop = Popup(title=Path(chemin).name, content=box, size_hint=(0.92, None), height=dp(330))

        def action(f):
            def go(*_):
                pop.dismiss()
                f()
            return go
        for texte, icone_nom, f, var in (
                ("Voir en grand (zoom, rotation, recadrage)", "oeil",
                 lambda: ouvrir_apercu(chemin, on_modifie=lambda nouveau, a=chemin: self._remplacer_scan(a, nouveau)),
                 "primaire"),
                ("Cadrer la page (4 coins)", "cadrer", lambda: self._cadrer_page(chemin), None),
                ("Tourner de 90°", "rotation", lambda: self._tourner_scan(chemin), None),
                ("Retirer cette page", "fermer", lambda: self._retirer_scan_chemin(chemin), "danger")):
            b = BoutonPro(text=texte, icone_nom=icone_nom, variante=var, font_size="12.5sp")
            b.bind(on_release=action(f))
            box.add_widget(b)
        pop.open()

    def _remplacer_scan(self, ancien, nouveau):
        if ancien in self.photos_scan:
            self.photos_scan[self.photos_scan.index(ancien)] = nouveau
            self.coins_scan.pop(str(ancien), None)
            self.rot_scan.pop(str(ancien), None)
            self._maj_liste_scan()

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
            textes = list(getattr(scanner_document, "derniers_textes", []))
            return ("ok", chemins, sig, resume, textes)

        def fin(r):
            if r[0] == "erreur":
                self._message(self.lbl_res_scan, f"Erreur : {r[1]}", T.WARN)
                return
            _, chemins, sig, resume, textes = r
            self._exports = list(chemins)
            try:  # rangement automatique dans « Mes documents » (texte lu = recherche possible)
                self._dernier_doc_id = classeur_documents.enregistrer(
                    chemins[0], nom or "document_scanne", "\n\n".join(t for t in textes if t),
                    len(fichiers), opts.get("mode", ""), sig)
            except Exception:
                pass
            self.pb_scan.value = 1
            liste_f = "\n".join(chemins[:3]) + (f"\n… et {len(chemins) - 3} autre(s)" if len(chemins) > 3 else "")
            self._message(self.lbl_res_scan,
                          f"{resume}\n{liste_f}\nSignature KoraStudio : {self._id_sig(sig)}\n"
                          "Les pages restent dans la liste : changez de mode pour comparer.", T.OK)

        self._lancer(travail, fin, self.pb_scan)

    # ------------------------------------------------------------ mises à jour, invitation
    def _verifier_maj(self, forcer=False):
        version = OMNIMATH_META["version"]
        derniere = float(self.params_app.get("derniere_verif_maj", 0.0) or 0.0)
        if forcer and hasattr(self, "lbl_maj"):
            self._message(self.lbl_maj, "Vérification…", T.MUTED)

        def tache():
            info, t = mise_a_jour.verifier(version, derniere, forcer)

            def fin(_dt):
                reussi = t != derniere
                if reussi:
                    self.params_app["derniere_verif_maj"] = float(t)
                    self._sauver_params_differe()
                if info:
                    self._info_maj = info
                    self._afficher_maj()
                if forcer and hasattr(self, "lbl_maj"):
                    if info:
                        self._message(self.lbl_maj, f"Version {info['version']} disponible.", T.OK)
                    elif reussi:
                        self._message(self.lbl_maj, "Vous avez la dernière version.", T.OK)
                    else:
                        self._message(self.lbl_maj, "Vérification impossible : êtes-vous connecté à Internet ?", T.TIP)

            Clock.schedule_once(fin)

        threading.Thread(target=tache, daemon=True).start()

    def _afficher_maj(self):
        b = getattr(self, "btn_maj", None)
        if b is None:
            return
        info = self._info_maj
        if not info:
            b.height, b.opacity, b.disabled = 0, 0, True
            return
        b.text = f"Nouvelle version {info['version']} disponible : touchez pour la télécharger"
        if info.get("notes"):
            b.text += "\n" + " • ".join(info["notes"][:2])
        b.height, b.opacity, b.disabled = dp(54), 1, False

    def _ouvrir_telechargement(self, *_):
        try:
            import webbrowser
            webbrowser.open((self._info_maj or {}).get("url") or invitation.LIEN_SITE)
        except Exception:
            pass

    def _inviter(self, cle):
        try:
            import partage_android
        except ImportError:
            self._message(self.lbl_inv, "partage_android.py est introuvable.", T.WARN)
            return
        ok, msg = partage_android.partager_texte(invitation.message_invitation(), cle, "KoraStudio par OmniMath")
        self._message(self.lbl_inv, msg, T.OK if ok else T.WARN)

    def _afficher_qr(self, *_):
        octets = invitation.qr_png()
        if not octets:
            self._message(self.lbl_inv, "QR code indisponible (module segno absent).", T.WARN)
            return
        self.img_qr.texture = CoreImage(BytesIO(octets), ext="png").texture
        self.img_qr.height, self.img_qr.opacity = dp(240), 1
        self._message(self.lbl_inv, "Faites scanner ce code : il ouvre le site pour télécharger l'application.", T.MUTED)

    def _copier_lien(self, *_):
        try:
            from kivy.core.clipboard import Clipboard
            Clipboard.copy(invitation.LIEN_SITE)
            self._message(self.lbl_inv, "Lien copié : " + invitation.LIEN_SITE, T.OK)
        except Exception as e:
            self._message(self.lbl_inv, f"Copie impossible : {e}", T.WARN)

    # ------------------------------------------------------------ écran Mes documents
    def _ecran_classeur(self):
        sv, box = scroll_box()
        b_ret = BoutonPro(text="Retour au scanner", icone_nom="gauche", height=dp(38), variante="texte", size_hint_x=None, width=dp(180))
        b_ret.bind(on_press=lambda *_: (lecture_voix.arreter(), self._changer_onglet("scanner")))
        box.add_widget(b_ret)
        c = Carte("Mes documents", icone_nom="dossier")
        self.ti_recherche = champ("", "Rechercher dans le texte : limites, Pythagore…", size_hint_y=None, height=dp(46))
        self.ti_recherche.bind(text=lambda *_: self._planifier_recherche())
        c.add_widget(self.ti_recherche)
        b_stop = BoutonPro(text="Arrêter la lecture", height=dp(38), font_size="12sp")
        b_stop.bind(on_press=lambda *_: (lecture_voix.arreter(), self._message(self.lbl_classeur, "Lecture arrêtée.", T.MUTED)))
        c.add_widget(b_stop)
        self.lbl_classeur = Texte(text="", color=T.MUTED, font_size="12sp")
        c.add_widget(self.lbl_classeur)
        box.add_widget(c)
        self.liste_classeur = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10))
        self.liste_classeur.bind(minimum_height=self.liste_classeur.setter("height"))
        box.add_widget(self.liste_classeur)
        self._ev_recherche = None
        return sv

    def _planifier_recherche(self):
        if self._ev_recherche is not None:
            self._ev_recherche.cancel()
        self._ev_recherche = Clock.schedule_once(lambda dt: self._maj_classeur(), 0.3)

    def _maj_classeur(self):
        self.liste_classeur.clear_widgets()
        requete = self.ti_recherche.text.strip()
        res = classeur_documents.rechercher(requete)
        if not res:
            self.liste_classeur.add_widget(Texte(
                text=("Aucun document ne contient « " + requete + " »." if requete else
                      "Aucun document pour l'instant : chaque scan créé est rangé ici automatiquement."),
                color=T.MUTED, font_size="13sp"))
            return
        for d, extrait, _score in res[:60]:
            carte = Carte(d["titre"])
            infos = f"{d['date']}  •  {d['pages']} page(s)" + ("" if d.get("existe") else "  •  fichier déplacé")
            carte.add_widget(Texte(text=infos, color=T.MUTED, font_size="11sp"))
            if extrait:
                carte.add_widget(Texte(text=extrait, font_size="12sp"))
            rang = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(4))
            for txt, fn, bg in (("Envoyer", lambda _b, x=d: self._envoyer_doc(x), None),
                                ("Lire", lambda _b, x=d: self._lire_doc(x["id"], self.lbl_classeur), None),
                                ("Fiche", lambda _b, x=d: self._fiche_doc(x["id"], self.lbl_classeur), None),
                                ("Retirer", lambda _b, x=d: self._retirer_doc(x["id"]), T.WARN)):
                b = BoutonPro(text=txt, height=dp(40), font_size="11.5sp", bg=bg)
                b.bind(on_press=fn)
                rang.add_widget(b)
            carte.add_widget(rang)
            self.liste_classeur.add_widget(carte)

    def _envoyer_doc(self, d):
        if not d.get("existe"):
            self._message(self.lbl_classeur, "Ce fichier a été déplacé ou supprimé.", T.WARN)
            return
        try:
            import partage_android
        except ImportError:
            self._message(self.lbl_classeur, "partage_android.py est introuvable.", T.WARN)
            return

        def tache():
            ok, msg = partage_android.partager([d["fichier"]], None)
            Clock.schedule_once(lambda dt: self._message(self.lbl_classeur, msg, T.OK if ok else T.WARN))

        threading.Thread(target=tache, daemon=True).start()

    def _retirer_doc(self, doc_id):
        classeur_documents.supprimer(doc_id, False)
        self._message(self.lbl_classeur, "Retiré de la liste (le fichier PDF reste sur le téléphone).", T.MUTED)
        self._maj_classeur()

    def _lire_doc(self, doc_id, label):
        if not doc_id:
            self._message(label, "Créez d'abord un document.", T.TIP)
            return
        texte = classeur_documents.texte_de(doc_id)
        ok, msg = lecture_voix.lire(texte, rappel=lambda o, m: Clock.schedule_once(
            lambda dt: self._message(label, m, T.OK if o else T.WARN)))
        self._message(label, msg, T.OK if ok else T.WARN)

    def _fiche_doc(self, doc_id, label):
        d = classeur_documents.trouver(doc_id) if doc_id else None
        if not d:
            self._message(label, "Créez d'abord un document.", T.TIP)
            return
        texte, params = classeur_documents.texte_de(doc_id), dict(self.params_app)
        if not texte.strip():
            self._message(label, "Ce document n'a pas de texte lu : la fiche a besoin de la lecture du texte.", T.TIP)
            return
        self._message(label, "Création de la fiche…", T.MUTED)

        def travail(progres):
            progres(0.3)
            fiche, cartes, stats = fiche_revision.construire_fiche(d["titre"], texte)
            out, sig = exporter_pdf_notes(f"Fiche de révision : {d['titre']}", fiche.split("\n", 2)[-1],
                                          "fiche_" + d["titre"], 12, params, trouver_police("sans"),
                                          True, trouver_police("manuscrit"))
            return ("ok", out, sig, cartes, stats, fiche)

        def fin(r):
            if r[0] == "erreur":
                self._message(label, f"Fiche impossible : {r[1]}", T.WARN)
                return
            _, out, sig, cartes, stats, fiche = r
            fiche_revision.ecrire_cartes(cartes, out)
            self._exports = [out]
            try:
                classeur_documents.enregistrer(out, "Fiche : " + d["titre"], fiche, 1, "Fiche de révision", sig)
            except Exception:
                pass
            self._message(label, f"Fiche créée ({stats['blocs']} bloc(s), {stats['formules']} formule(s)) :\n{out}", T.OK)

        self._lancer(travail, fin, self.pb_scan)

    # ------------------------------------------------------------ écran Dossiers administratifs
    def _ecran_admin(self):
        sv, box = scroll_box()
        self._adm = {"recto": None, "verso": None, "photo": None, "doc": None}
        b_ret = BoutonPro(text="Retour", icone_nom="gauche", height=dp(38), variante="texte", size_hint_x=None, width=dp(110))
        b_ret.bind(on_press=lambda *_: self._changer_onglet("outils"))
        box.add_widget(b_ret)

        c1 = Carte("Pièce d'identité sur page A4", icone_nom="fichier")
        c1.add_widget(Texte(text="Photographiez ou choisissez chaque face : KoraStudio les redresse, les nettoie "
                                 "et les place l'une sous l'autre, prêtes à imprimer ou à envoyer.",
                            color=T.MUTED, font_size="12sp"))
        self.lbl_rv = Texte(text="Recto : aucun    Verso : aucun", font_size="12sp")
        c1.add_widget(self.lbl_rv)
        for face, txt in (("recto", "Recto"), ("verso", "Verso")):
            r = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
            bg_ = BoutonPro(text=f"{txt} : Galerie", height=dp(42), font_size="12sp")
            bg_.bind(on_press=lambda _b, f=face: self._adm_galerie(f))
            bc_ = BoutonPro(text=f"{txt} : Caméra", height=dp(42), font_size="12sp", bg=T.ACTIVE)
            bc_.bind(on_press=lambda _b, f=face: self._adm_camera(f))
            r.add_widget(bg_)
            r.add_widget(bc_)
            c1.add_widget(r)
        self.sp_rv_taille = liste(list(identite_admin.TAILLES_CARTE)[0], list(identite_admin.TAILLES_CARTE))
        c1.add_widget(ligne("Taille", self.sp_rv_taille))
        r, self.sw_rv_pdf = ligne_switch("Créer un PDF (sinon une image)", True)
        c1.add_widget(r)
        b_rv = BoutonPro(text="Créer la page recto-verso", bg=T.OK)
        b_rv.bind(on_press=self._adm_creer_rv)
        c1.add_widget(b_rv)
        box.add_widget(c1)

        c2 = Carte("Photo d'identité", icone_nom="personne")
        c2.add_widget(Texte(text="Prenez-vous devant un mur clair et uni. Le fond est remplacé, la photo est "
                                 "recadrée au format voulu, avec une planche 10 x 15 cm à imprimer.",
                            color=T.MUTED, font_size="12sp"))
        self.lbl_pid = Texte(text="Photo : aucune", font_size="12sp")
        c2.add_widget(self.lbl_pid)
        r = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        bg_ = BoutonPro(text="Galerie", height=dp(42), font_size="12sp")
        bg_.bind(on_press=lambda *_: self._adm_galerie("photo"))
        bc_ = BoutonPro(text="Caméra", height=dp(42), font_size="12sp", bg=T.ACTIVE)
        bc_.bind(on_press=lambda *_: self._adm_camera("photo"))
        r.add_widget(bg_)
        r.add_widget(bc_)
        c2.add_widget(r)
        self.sp_pid_format = liste(list(identite_admin.FORMATS_PHOTO_ID)[0], list(identite_admin.FORMATS_PHOTO_ID))
        c2.add_widget(ligne("Format", self.sp_pid_format))
        self.ti_pid_fond = champ("#FFFFFF", "#FFFFFF")
        c2.add_widget(ligne("Couleur du fond", self.ti_pid_fond))
        self.lbl_pid_tol = Texte(text="Tolérance du fond : 45", font_size="13sp")
        self.sl_pid_tol = curseur_reglable(min=15, max=100, step=1, value=45)
        self.sl_pid_tol.bind(value=lambda _w, v: setattr(self.lbl_pid_tol, "text", f"Tolérance du fond : {int(v)}"))
        c2.add_widget(self.lbl_pid_tol)
        c2.add_widget(self.sl_pid_tol)
        r, self.sw_pid_planche = ligne_switch("Créer aussi la planche 10 x 15 cm", True)
        c2.add_widget(r)
        b_pid = BoutonPro(text="Créer la photo d'identité", bg=T.OK)
        b_pid.bind(on_press=self._adm_creer_photo)
        c2.add_widget(b_pid)
        box.add_widget(c2)

        c3 = Carte("Signer un document", icone_nom="bouclier")
        self.lbl_sig = Texte(text="", font_size="12sp")
        c3.add_widget(self.lbl_sig)
        r = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        b_dess = BoutonPro(text="Dessiner ma signature", height=dp(42), font_size="12sp", bg=T.ACTIVE)
        b_dess.bind(on_press=self._adm_dessiner)
        b_eff = BoutonPro(text="Effacer", height=dp(42), font_size="12sp", variante="texte", size_hint_x=0.4)
        b_eff.bind(on_press=lambda *_: (identite_admin.effacer_signature(), self._maj_lbl_sig()))
        r.add_widget(b_dess)
        r.add_widget(b_eff)
        c3.add_widget(r)
        self.lbl_doc_sig = Texte(text="Document : aucun (PDF ou photo)", font_size="12sp")
        c3.add_widget(self.lbl_doc_sig)
        b_doc = BoutonPro(text="Choisir le document (PDF ou image)", height=dp(42), font_size="12sp")
        b_doc.bind(on_press=lambda *_: SelecteurPopup("Choisir un document", ["*.pdf"] + EXT_IMAGES, False,
                                                      lambda s_, d=None: self._adm_doc(s_[0], d), self._dernier_dossier).open())
        c3.add_widget(b_doc)
        self.ti_sig_page = champ("1", "page", input_filter="int")
        c3.add_widget(ligne("Page à signer", self.ti_sig_page))
        self.lbl_sig_x, self.lbl_sig_y, self.lbl_sig_l = Texte(text="", font_size="12sp"), Texte(text="", font_size="12sp"), Texte(text="", font_size="12sp")
        self.sl_sig_x = curseur_reglable(min=0, max=95, value=55, step=1)
        self.sl_sig_y = curseur_reglable(min=0, max=95, value=82, step=1)
        self.sl_sig_l = curseur_reglable(min=5, max=60, value=28, step=1)
        for lbl, sl, nom in ((self.lbl_sig_x, self.sl_sig_x, "Position horizontale"), (self.lbl_sig_y, self.sl_sig_y, "Position verticale (du haut)"),
                             (self.lbl_sig_l, self.sl_sig_l, "Taille de la signature")):
            sl.bind(value=lambda _w, v, l=lbl, n=nom: setattr(l, "text", f"{n} : {int(v)} %"))
            lbl.text = f"{nom} : {int(sl.value)} %"
            c3.add_widget(lbl)
            c3.add_widget(sl)
        r = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        b_ap = BoutonPro(text="Aperçu", height=dp(44))
        b_ap.bind(on_press=self._adm_apercu_sig)
        b_si = BoutonPro(text="Signer et créer", bg=T.OK, height=dp(44))
        b_si.bind(on_press=self._adm_signer)
        r.add_widget(b_ap)
        r.add_widget(b_si)
        c3.add_widget(r)
        self.cad_sig = CadreImage(size_hint_y=None, height=dp(0))
        c3.add_widget(self.cad_sig)
        box.add_widget(c3)

        cg = Carte("")
        self.pb_admin = Barre(max=1, value=0)
        cg.add_widget(self.pb_admin)
        self.lbl_res_admin = Texte(text="", color=T.MUTED, font_size="12sp")
        cg.add_widget(self.lbl_res_admin)
        cg.add_widget(self._barre_partage())
        box.add_widget(cg)
        self._maj_lbl_sig()
        return sv

    def _maj_lbl_sig(self):
        self._message(self.lbl_sig, "Signature enregistrée sur ce téléphone." if identite_admin.signature_existe()
                      else "Aucune signature : dessinez-la une fois, elle sera gardée.",
                      T.OK if identite_admin.signature_existe() else T.TIP)

    def _adm_galerie(self, cle):
        SelecteurPopup("Choisir une photo", EXT_IMAGES, False,
                       lambda s_, d=None: self._adm_fixer(cle, s_[0], d), self._dernier_dossier).open()

    def _adm_camera(self, cle):
        def apres(chemin):
            if chemin and os.path.isfile(chemin):
                self._adm_fixer(cle, chemin)
        try:
            from partage_android import prendre_photo
            prendre_photo(lambda ch: Clock.schedule_once(lambda dt: apres(ch), 0), dossier_temp())
            return
        except Exception:
            pass
        try:
            from plyer import camera
            camera.take_picture(filename=str(dossier_temp() / f"adm_{random.randint(100000, 999999)}.jpg"), on_complete=apres)
        except Exception as e:
            self._message(self.lbl_res_admin, f"Caméra indisponible : {e}. Utilisez la galerie.", T.WARN)

    def _adm_fixer(self, cle, chemin, dossier=None):
        self._dernier_dossier = dossier or self._dernier_dossier
        self._adm[cle] = chemin
        self.lbl_rv.text = "Recto : {}    Verso : {}".format(
            Path(self._adm["recto"]).name if self._adm["recto"] else "aucun",
            Path(self._adm["verso"]).name if self._adm["verso"] else "aucun")
        self.lbl_pid.text = "Photo : " + (Path(self._adm["photo"]).name if self._adm["photo"] else "aucune")

    def _adm_doc(self, chemin, dossier=None):
        self._dernier_dossier = dossier or self._dernier_dossier
        self._adm["doc"] = chemin
        self.lbl_doc_sig.text = "Document : " + Path(chemin).name

    def _adm_creer_rv(self, *_):
        if not (self._adm["recto"] and self._adm["verso"]):
            self._message(self.lbl_res_admin, "Choisissez le recto ET le verso.", T.TIP)
            return
        if self._occupe:
            return
        recto, verso, params = self._adm["recto"], self._adm["verso"], dict(self.params_app)
        taille, en_pdf = self.sp_rv_taille.text, bool(self.sw_rv_pdf.active)
        self._demander_nom("Nom du fichier", "piece_identite", ".pdf" if en_pdf else ".jpg", False,
                           lambda nom: self._lancer_adm(
                               lambda: identite_admin.recto_verso_a4(recto, verso, params, nom or None, taille, en_pdf),
                               "Création de la page recto-verso…"))

    def _adm_creer_photo(self, *_):
        if not self._adm["photo"]:
            self._message(self.lbl_res_admin, "Choisissez d'abord une photo.", T.TIP)
            return
        if self._occupe:
            return
        photo, params = self._adm["photo"], dict(self.params_app)
        fmt = identite_admin.FORMATS_PHOTO_ID.get(self.sp_pid_format.text, (35, 45))
        fond, tol, planche = self.ti_pid_fond.text.strip() or "#FFFFFF", int(self.sl_pid_tol.value), bool(self.sw_pid_planche.active)
        self._demander_nom("Nom de la photo", "photo_identite", ".jpg", False,
                           lambda nom: self._lancer_adm(
                               lambda: identite_admin.photo_identite(photo, params, nom or None, fmt, fond, tol, planche),
                               "Création de la photo d'identité…"))

    def _lancer_adm(self, fonction, texte):
        self._message(self.lbl_res_admin, texte, T.MUTED)

        def travail(progres):
            progres(0.3)
            sortie, sig = fonction()
            return ("ok", sortie, sig)

        def fin(r):
            if r[0] == "erreur":
                self._message(self.lbl_res_admin, f"Erreur : {r[1]}", T.WARN)
                return
            fichiers = r[1] if isinstance(r[1], list) else [r[1]]
            self._exports = list(fichiers)
            self.pb_admin.value = 1
            enregistrer_log(f"ADMIN {fichiers[0]} | {r[2]}")
            self._message(self.lbl_res_admin, "Créé :\n" + "\n".join(fichiers) + f"\nSignature {self._id_sig(r[2])}", T.OK)

        self._lancer(travail, fin, self.pb_admin)

    def _adm_dessiner(self, *_):
        largeur = min(Window.width * 0.9, dp(520))
        zone = ZoneSignature(size_hint=(None, None), size=(largeur, largeur * 0.4))
        box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        box.add_widget(Texte(text="Signez avec le doigt dans le cadre blanc.", font_size="12sp", color=T.MUTED))
        ctr = BoxLayout(size_hint_y=None, height=zone.height)
        ctr.add_widget(Widget())
        ctr.add_widget(zone)
        ctr.add_widget(Widget())
        box.add_widget(ctr)
        box.add_widget(Widget())
        rang = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        b_e, b_a, b_v = BoutonPro(text="Effacer", variante="texte"), BoutonPro(text="Annuler"), BoutonPro(text="Valider", bg=T.OK)
        for b in (b_e, b_a, b_v):
            rang.add_widget(b)
        box.add_widget(rang)
        pop = Popup(title="Ma signature", content=box, size_hint=(0.96, None), height=zone.height + dp(190), auto_dismiss=False)
        b_e.bind(on_press=lambda *_: zone.effacer())
        b_a.bind(on_press=lambda *_: pop.dismiss())

        def valider(*_):
            chemin = identite_admin.enregistrer_signature(zone.traits_normalises())
            pop.dismiss()
            self._maj_lbl_sig()
            if not chemin:
                self._message(self.lbl_sig, "Le dessin était vide : rien n'a été enregistré.", T.TIP)

        b_v.bind(on_press=valider)
        pop.open()

    def _params_sig(self):
        try:
            page = max(1, int(self.ti_sig_page.text or "1"))
        except ValueError:
            page = 1
        return page, float(self.sl_sig_x.value), float(self.sl_sig_y.value), float(self.sl_sig_l.value)

    def _adm_verif_sig(self):
        if not self._adm["doc"]:
            self._message(self.lbl_res_admin, "Choisissez d'abord le document à signer.", T.TIP)
            return False
        if not identite_admin.signature_existe():
            self._message(self.lbl_res_admin, "Dessinez d'abord votre signature.", T.TIP)
            return False
        return not self._occupe

    def _adm_apercu_sig(self, *_):
        if not self._adm_verif_sig():
            return
        doc, (page, x, y, w), params = self._adm["doc"], self._params_sig(), dict(self.params_app)
        self._message(self.lbl_res_admin, "Calcul de l'aperçu…", T.MUTED)

        def travail(progres):
            progres(0.3)
            return ("ok", identite_admin.apercu_signature(doc, page, x, y, w, params, dossier_temp()))

        def fin(r):
            if r[0] == "erreur":
                self._message(self.lbl_res_admin, f"Aperçu impossible : {r[1]}", T.WARN)
                return
            self.pb_admin.value = 1
            self.cad_sig.height = dp(360)
            self.cad_sig.set_texture(self._tex(r[1]))
            self._message(self.lbl_res_admin, "Aperçu ci-dessus. Ajustez la position puis « Signer et créer ».", T.MUTED)

        self._lancer(travail, fin, self.pb_admin)

    def _adm_signer(self, *_):
        if not self._adm_verif_sig():
            return
        doc, (page, x, y, w), params = self._adm["doc"], self._params_sig(), dict(self.params_app)
        en_pdf = Path(doc).suffix.lower() == ".pdf"
        self._demander_nom("Nom du document signé", Path(doc).stem + "_signe", ".pdf" if en_pdf else ".jpg", False,
                           lambda nom: self._lancer_adm(
                               lambda: identite_admin.signer_document(doc, page, x, y, w, params, nom or None, en_pdf,
                                                                      dossier_temp()), "Ajout de la signature…"))

    # ------------------------------------------------------------ écran Outils
    def _ecran_outils(self):
        sv, box = scroll_box()
        c_app = Carte("", padding=dp(6), spacing=dp(2))
        for ic, titre, detail, cible in (
                ("dossier", "Mes documents", "Retrouver un scan par son texte", "classeur"),
                ("bouclier", "Dossiers administratifs", "Pièce d'identité, photo, signature", "admin"),
                ("reglages", "Réglages", "Apparence, export, compte", "reglages")):
            c_app.add_widget(LigneMenu(ic, titre, detail, lambda _b, k=cible: self._changer_onglet(k)))
        box.add_widget(c_app)

        c_inv = CarteRepliable("Partager l'application", icone_nom="partage")
        c_inv.add_widget(Texte(text="Invitez vos camarades : le message et le lien sont déjà prêts.",
                               color=T.MUTED, font_size="12sp"))
        r_inv = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        for txt, cle, bg in (("WhatsApp", "whatsapp", T.OK), ("Business", "business", None),
                             ("Autres", None, None)):
            b = BoutonPro(text=txt, bg=bg, height=dp(44), font_size="12sp")
            b.bind(on_press=lambda _b, c=cle: self._inviter(c))
            r_inv.add_widget(b)
        c_inv.add_widget(r_inv)
        r_qr = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        b_qr = BoutonPro(text="Afficher le QR code", height=dp(42), font_size="12sp")
        b_qr.bind(on_press=self._afficher_qr)
        b_cp = BoutonPro(text="Copier le lien", height=dp(42), font_size="12sp")
        b_cp.bind(on_press=self._copier_lien)
        r_qr.add_widget(b_qr)
        r_qr.add_widget(b_cp)
        c_inv.add_widget(r_qr)
        self.img_qr = image_contenue(size_hint_y=None, height=0)
        self.img_qr.opacity = 0
        c_inv.add_widget(self.img_qr)
        self.lbl_inv = Texte(text="", color=T.MUTED, font_size="12sp")
        c_inv.add_widget(self.lbl_inv)
        box.add_widget(c_inv)

        c_acc = CarteRepliable("Conditions et accords", icone_nom="info")
        c_acc.add_widget(Texte(text="Conditions d'utilisation, politique de confidentialité, politique de sécurité et "
                                    "accord de confidentialité de KoraStudio.", color=T.MUTED, font_size="12sp"))
        b_acc = BoutonPro(text="Lire les documents")
        b_acc.bind(on_release=self._ouvrir_accords)
        c_acc.add_widget(b_acc)
        box.add_widget(c_acc)

        c_maj = CarteRepliable("Version et mises à jour", icone_nom="info")
        c_maj.add_widget(Texte(text=f"KoraStudio {OMNIMATH_META['version']}. La vérification lit un petit fichier "
                                    "sur le site OmniMath ; rien d'autre n'est envoyé.", color=T.MUTED, font_size="12sp"))
        b_mj = BoutonPro(text="Vérifier maintenant")
        b_mj.bind(on_press=lambda *_: self._verifier_maj(forcer=True))
        c_maj.add_widget(b_mj)
        self.lbl_maj = Texte(text="", color=T.MUTED, font_size="12sp")
        c_maj.add_widget(self.lbl_maj)
        box.add_widget(c_maj)

        c = Carte("Préréglages rapides", icone_nom="etoile")
        c.add_widget(Texte(text="Format, taille et qualité réglés en un geste.", color=T.MUTED, font_size="12sp"))
        grille = GridLayout(cols=2, spacing=dp(8), size_hint_y=None, height=dp(48) * 4 + dp(24))
        courts = {"Autocollant (fond supprimé)": "Autocollant", "Photo sur fond blanc": "Fond blanc",
                  "Icône Play Store 512": "Icône Play Store", "Léger (< 200 Ko)": "Léger < 200 Ko"}
        for nom in PRESETS:
            b = BoutonPro(text=courts.get(nom, nom), height=dp(48), font_size="12.5sp")
            b.bind(on_release=lambda _b, n=nom: self._appliquer_preset(n))
            grille.add_widget(b)
        c.add_widget(grille)
        box.add_widget(c)

        c_ic = CarteRepliable("Créateur d'icônes Android", icone_nom="grille")
        c_ic.add_widget(Texte(text="À partir de la photo affichée dans l'onglet Photos : icônes mdpi à xxxhdpi "
                                   "(carrées et rondes), Play Store 512, visuel 1024x500 et App Store 1024. "
                                   "Les fichiers mipmap gardent les noms exigés par Android.",
                              color=T.MUTED, font_size="11sp"))
        b_ic = BoutonPro(text="Générer le pack d'icônes", bg=T.OK)
        b_ic.bind(on_press=self._pack_icones)
        c_ic.add_widget(b_ic)
        box.add_widget(c_ic)

        c_an = CarteRepliable("GIF ou WEBP animé", icone_nom="media")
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

        c_co = CarteRepliable("Collage de photos", icone_nom="image")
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
        self.pb_outils = Barre(max=1, value=0)
        c_co.add_widget(self.pb_outils)
        self.lbl_res_outils = Texte(text="", color=T.MUTED, font_size="12sp")
        c_co.add_widget(self.lbl_res_outils)
        c_co.add_widget(self._barre_partage())
        box.add_widget(c_co)

        c_sig = CarteRepliable("Vérifier une signature", icone_nom="bouclier")
        c_sig.add_widget(Texte(text="Chaque fichier créé par KoraStudio contient une signature interne. "
                                    "Choisissez un fichier pour vérifier qu'il vient bien de l'application.",
                               color=T.MUTED, font_size="12sp"))
        b_sig = BoutonPro(text="Vérifier un fichier")
        b_sig.bind(on_press=lambda *_: SelecteurPopup("Choisir un fichier", ["*"], False,
                                                      lambda s_, d=None: self._verifier_signature(s_[0])).open())
        c_sig.add_widget(b_sig)
        box.add_widget(c_sig)

        c2 = Carte("Historique", icone_nom="horloge")
        b_h = BoutonPro(text="Voir l'historique des conversions")
        b_h.bind(on_press=lambda *_: popup_texte(
            "Historique", "\n".join(lire_log(60)) or "Aucune conversion pour le moment."))
        b_hv = BoutonPro(text="Vider l'historique", variante="texte", height=dp(40))
        b_hv.bind(on_press=lambda *_: popup_texte("Historique", "Historique vidé." if vider_log() else "Impossible de vider l'historique."))
        c2.add_widget(b_h)
        c2.add_widget(b_hv)
        box.add_widget(c2)

        c3 = CarteRepliable("Guide d'astuces", icone_nom="info")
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
            popup_texte("Signature KoraStudio", texte)
            return
        texte = (f"{Path(chemin).name}\n\nSignature {'VALIDE' if sig['valide'] else 'ALTÉRÉE'}\n"
                 f"Opération : {sig['operation']}\nIdentifiant : {sig['id']}\nDate : {sig['date']}\n\n{sig['signature']}")

        def avec_serveur(j):
            popup_texte("Signature KoraStudio", texte + "\n\nServeur KoraStudio : " + (
                "signature enregistrée en ligne." if j.get("enregistree") else
                "signature non enregistrée en ligne (fichier créé hors connexion ou sans compte)."))

        def sans_serveur(_e=None):
            popup_texte("Signature KoraStudio", texte)
        try:                                   # vérification en ligne facultative ; repli sur le résultat local
            from ecran_compte import client as _cl, en_arriere_plan as _bg
            _c = _cl(str(dossier_donnees()))
            _bg(lambda: _c.signature_verifier(sig["signature"]), avec_serveur, sans_serveur)
        except Exception:
            sans_serveur()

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

        b_ret = BoutonPro(text="Retour", icone_nom="gauche", height=dp(38), variante="texte", size_hint_x=None, width=dp(110))
        b_ret.bind(on_press=lambda *_: self._changer_onglet("outils"))
        box.add_widget(b_ret)

        c_id = CarteRepliable("À propos", icone_nom="info")
        c_id.add_widget(Texte(text=(
            f"{OMNIMATH_META['app_name']} v{OMNIMATH_META['version']}\n"
            f"Éditeur : {OMNIMATH_META['suite_name']} ({OMNIMATH_META['developer_account']})\n"
            f"Développeur : {OMNIMATH_META['developer_name']}\n"
            f"Domaine : {OMNIMATH_META['domain']}\n"
            f"Projet lié : {OMNIMATH_META['sibling_app']}\n"
            f"Architecture : {p['architecture_cible']}  •  fonctionne hors ligne\n"
            f"Pillow {PIL.__version__}"), font_size="12sp"))
        box.add_widget(c_id)

        from ecran_compte import ouvrir_compte, client as _client_compte
        c_cpt = Carte("Compte en ligne", icone_nom="personne")
        _cl = _client_compte(str(dossier_donnees()))
        c_cpt.add_widget(Texte(text=(f"Connecté : {_cl.etat.get('email')}" if _cl.connecte else
                                     "Sauvegarde des réglages, partage par lien, vérification en ligne des signatures. "
                                     "L'application reste utilisable sans compte."), font_size="12sp"))
        b_cpt = BoutonPro(text="Mon compte" if _cl.connecte else "Se connecter / créer un compte", height=dp(42))
        b_cpt.bind(on_press=lambda *_: ouvrir_compte())
        c_cpt.add_widget(b_cpt)
        box.add_widget(c_cpt)

        c_ui = Carte("Apparence", icone_nom="oeil")
        r, sw = ligne_switch("Thème sombre", p["theme_sombre"])
        sw.bind(active=lambda _w, v: self._changer_param("theme_sombre", v, reconstruire=True))
        c_ui.add_widget(r)
        r, sw = ligne_switch("Afficher l'image de fond", p["afficher_art_fond"])
        sw.bind(active=lambda _w, v: self._changer_param("afficher_art_fond", v, fond=True))
        c_ui.add_widget(r)
        self.lbl_opacite = Texte(text=f"Visibilité du fond : {int(p['opacite_art_fond'] * 100)} %", font_size="13sp")
        sl = curseur_reglable(min=0.1, max=1.0, step=0.05, value=p["opacite_art_fond"])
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
        b_bg0 = BoutonPro(text="Revenir à l'image d'origine", height=dp(38), variante="texte")
        b_bg0.bind(on_press=lambda *_: (retirer_fond_utilisateur(), self._recharger_fond()))
        c_ui.add_widget(b_bg0)
        r, sw = ligne_switch("Afficher le logo", p["afficher_logo"])
        sw.bind(active=lambda _w, v: self._changer_param("afficher_logo", v, reconstruire=True))
        c_ui.add_widget(r)
        r, sw = ligne_switch("Afficher les astuces", p["afficher_astuces"])
        sw.bind(active=lambda _w, v: (self._changer_param("afficher_astuces", v), self._astuce_suivante()))
        c_ui.add_widget(r)
        box.add_widget(c_ui)

        c_d = CarteRepliable("Valeurs par défaut", icone_nom="reglages")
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
        slq = curseur_reglable(min=10, max=100, step=1, value=p["qualite_defaut"])
        slq.bind(value=self._changer_qualite_defaut)
        c_d.add_widget(self.lbl_q_def)
        c_d.add_widget(slq)
        r, sw = ligne_switch("Modifier l'original par défaut", p["ecraser_original_par_defaut"])
        sw.bind(active=self._defaut_ecraser)
        c_d.add_widget(r)
        r, sw = ligne_switch("Réparation auto des images", p["reparation_auto_images"])
        sw.bind(active=lambda _w, v: self._changer_param("reparation_auto_images", v))
        c_d.add_widget(r)
        r, sw = ligne_switch("Vérifier les mises à jour au démarrage", p.get("mise_a_jour_auto", True))
        sw.bind(active=lambda _w, v: self._changer_param("mise_a_jour_auto", v))
        c_d.add_widget(r)
        box.add_widget(c_d)

        c_s = CarteRepliable("Stockage", icone_nom="dossier")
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
