"""Système de design de KoraStudio : une seule palette et des composants communs à tous les écrans."""
from io import BytesIO
from pathlib import Path

from PIL import Image
from kivy.core.image import Image as CoreImage
from kivy.core.text import LabelBase
from kivy.effects.scroll import ScrollEffect
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty
from kivy.resources import resource_find
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup as _PopupKivy
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.spinner import Spinner, SpinnerOption
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

import ui_icones
from maths_manuscrit import police_couvre, trouver_police
from parametres_omnimath import dossier_donnees

# Aucune liste ne dépasse son début ni sa fin (pas de rebond), dans toute l'application.
_init_defilement = ScrollView.__init__


def _sans_rebond(self, **kw):
    kw.setdefault("effect_cls", ScrollEffect)
    _init_defilement(self, **kw)


ScrollView.__init__ = _sans_rebond


# --------------------------------------------------------------------------- palette

class T:
    """Palette courante ; appliquer_theme() la bascule clair / sombre."""


_SOMBRE = dict(
    BASE=(0.035, 0.027, 0.075, 1), CARD=(0.075, 0.063, 0.130, 0.80), BARRE=(0.055, 0.045, 0.102, 0.93),
    INPUT=(0.125, 0.108, 0.200, 1), BTN=(0.165, 0.143, 0.255, 1), CONTOUR=(1, 1, 1, 0.09),
    PRIMAIRE=(0.478, 0.341, 0.949, 1), ACTIVE=(0.478, 0.341, 0.949, 0.24), ACCENT=(0.718, 0.627, 1.0, 1),
    OK=(0.298, 0.812, 0.627, 1), WARN=(0.969, 0.482, 0.522, 1), TIP=(0.949, 0.757, 0.388, 1),
    TEXT=(0.957, 0.949, 0.984, 1), MUTED=(0.682, 0.659, 0.780, 1),
)
_CLAIR = dict(
    BASE=(0.953, 0.945, 0.980, 1), CARD=(1, 1, 1, 0.88), BARRE=(1, 1, 1, 0.96),
    INPUT=(0.945, 0.933, 0.976, 1), BTN=(0.918, 0.898, 0.969, 1), CONTOUR=(0.20, 0.12, 0.40, 0.13),
    PRIMAIRE=(0.388, 0.243, 0.855, 1), ACTIVE=(0.388, 0.243, 0.855, 0.15), ACCENT=(0.325, 0.180, 0.760, 1),
    OK=(0.047, 0.522, 0.353, 1), WARN=(0.776, 0.157, 0.231, 1), TIP=(0.557, 0.353, 0.0, 1),
    TEXT=(0.090, 0.071, 0.157, 1), MUTED=(0.353, 0.325, 0.475, 1),
)


def appliquer_theme(sombre):
    for cle, valeur in (_SOMBRE if sombre else _CLAIR).items():
        setattr(T, cle, valeur)


appliquer_theme(True)
BLANC = (1, 1, 1, 1)


# --------------------------------------------------------------------------- polices (symboles en carrés)
# La police par défaut (Roboto) ne dessine pas certains symboles : DejaVu Sans prend le relais.
_ROBOTO = resource_find("data/fonts/Roboto-Regular.ttf")
_DEJAVU = trouver_police("sans")
_DEJAVU_GRAS = trouver_police("sans_gras") or _DEJAVU
POLICE_SYMBOLES = "Roboto"
try:
    if _DEJAVU:
        LabelBase.register(name="KSSymboles", fn_regular=_DEJAVU, fn_bold=_DEJAVU_GRAS)
        POLICE_SYMBOLES = "KSSymboles"
except Exception:
    POLICE_SYMBOLES = "Roboto"


def police_pour(texte):
    if POLICE_SYMBOLES == "Roboto" or not _ROBOTO:
        return "Roboto"
    return "Roboto" if police_couvre(_ROBOTO, texte) else POLICE_SYMBOLES


def _police_auto(widget):
    def maj(*_):
        f = police_pour(widget.text)
        if widget.font_name != f:
            widget.font_name = f
    widget.bind(text=maj)
    maj()


# --------------------------------------------------------------------------- textures (icônes, curseur)

_textures = {}


def _texture(image):
    tampon = BytesIO()
    image.save(tampon, format="PNG")
    return CoreImage(BytesIO(tampon.getvalue()), ext="png").texture


def icone(nom):
    if nom not in _textures:
        _textures[nom] = _texture(ui_icones.dessiner(nom))
    return _textures[nom]


class Icone(Widget):
    """Icône teintée, centrée dans son espace."""

    def __init__(self, nom, couleur=None, taille=22, **kw):
        super().__init__(**kw)
        self._taille = dp(taille)
        with self.canvas:
            self.teinte = Color(*(couleur or T.TEXT))
            self._r = Rectangle(texture=icone(nom))
        self.bind(pos=self._maj, size=self._maj)
        self._maj()

    def _maj(self, *_):
        c = self._taille
        self._r.size = (c, c)
        self._r.pos = ((self.x + self.width / 2) - c / 2, (self.y + self.height / 2) - c / 2)


def surface(widget, couleur, rayon=16, contour=True, index=None):
    """Fond arrondi (avec liseré) qui suit le widget. Retourne (Color_fond, Color_liseré)."""
    from kivy.graphics import InstructionGroup
    g = InstructionGroup()
    c_fond = Color(*couleur)
    fond = RoundedRectangle(radius=[dp(rayon)])
    c_trait = Color(*(T.CONTOUR if contour else (0, 0, 0, 0)))
    trait = Line(width=dp(0.55))
    for instr in (c_fond, fond, c_trait, trait):
        g.add(instr)
    if index is None:
        widget.canvas.before.add(g)
    else:                      # TextInput : dessiner AVANT ses propres instructions de couleur
        widget.canvas.before.insert(index, g)

    def maj(*_):
        fond.pos, fond.size = widget.pos, widget.size
        trait.rounded_rectangle = (widget.x, widget.y, widget.width, widget.height, dp(rayon))
    widget.bind(pos=maj, size=maj)
    maj()
    return c_fond, c_trait


# --------------------------------------------------------------------------- textes

class Texte(Label):
    """Label qui retourne à la ligne et ajuste sa hauteur tout seul."""

    def __init__(self, **kw):
        kw.setdefault("color", T.TEXT)
        kw.setdefault("halign", "left")
        kw.setdefault("size_hint_y", None)
        kw.setdefault("font_size", "14sp")
        kw.setdefault("line_height", 1.12)
        super().__init__(**kw)
        self.bind(width=self._w, texture_size=self._h, text=self._h)
        _police_auto(self)
        self._h()

    def _w(self, *_):
        self.text_size = (self.width, None)

    def _h(self, *_):
        # un message vide ne laisse pas de trou dans la carte
        self.height = max(dp(20), self.texture_size[1] + dp(4)) if self.text else 0


# --------------------------------------------------------------------------- boutons

def _variante(bg):
    """Traduit l'ancienne couleur « bg » en style cohérent."""
    if bg is None or bg == T.BTN:
        return "secondaire"
    if bg == T.OK or bg == T.PRIMAIRE:
        return "primaire"
    if bg == T.ACTIVE:
        return "doux"
    if bg == T.WARN:
        return "danger"
    return "couleur"


class BoutonPro(Button):
    """primaire (action principale), secondaire, doux (sélection), danger, texte, couleur."""

    def __init__(self, bg=None, variante=None, icone_nom=None, **kw):
        kw.setdefault("size_hint_y", None)
        kw.setdefault("height", dp(46))
        kw.setdefault("font_size", "13.5sp")
        kw.setdefault("bold", True)
        super().__init__(**kw)
        self.background_normal = self.background_down = ""
        self.background_disabled_normal = self.background_disabled_down = ""
        self.background_color = (0, 0, 0, 0)
        self._bg, self._icone = bg, icone_nom
        self._variante = variante or _variante(bg)
        self._c_fond, self._c_trait = surface(self, (0, 0, 0, 0), rayon=14)
        if icone_nom:
            with self.canvas.after:
                self._c_ic = Color(1, 1, 1, 1)
                self._r_ic = Rectangle(texture=icone(icone_nom), size=(0, 0))
            if self.text:
                self.padding = [dp(26), 0, 0, 0]  # = icône (19) + écart (7)
            self.bind(pos=self._placer, size=self._placer, texture_size=self._placer)
        self.bind(state=lambda *_: self._peindre())
        self._peindre()
        _police_auto(self)

    def _couleurs(self):
        v = self._variante
        if v == "primaire":
            return T.PRIMAIRE, BLANC, False
        if v == "doux":
            return T.ACTIVE, T.ACCENT, False
        if v == "danger":
            return T.WARN[:3] + (0.12,), T.WARN, False
        if v == "discret":
            return T.BARRE, T.MUTED, False
        if v == "texte":
            return (0, 0, 0, 0), T.ACCENT, False
        if v == "couleur":
            return self._bg, BLANC, True
        return T.BTN, T.TEXT, True

    def _peindre(self):
        fond, texte, lisere = self._couleurs()
        if self.state == "down":
            r, g, b, a = fond
            fond = (min(1, r + .10), min(1, g + .10), min(1, b + .10), max(a, 0.18))
        self._c_fond.rgba = fond
        self._c_trait.rgba = T.CONTOUR if lisere else (0, 0, 0, 0)
        self.color = texte
        if self._icone:
            self._c_ic.rgba = texte

    def set_bg(self, bg):
        self._bg, self._variante = bg, _variante(bg)
        self._peindre()

    def _placer(self, *_):
        c = dp(19)
        # x + largeur / 2 et non center_x : pendant un déplacement, center_x n'est pas encore à jour
        # et l'icône restait à l'ancienne place (hors du bouton).
        cx, cy = self.x + self.width / 2, self.y + self.height / 2
        if self.text:      # icône + écart + texte forment un groupe centré (texture_size inclut le padding)
            x = cx - self.texture_size[0] / 2
        else:
            x = cx - c / 2
        self._r_ic.size, self._r_ic.pos = (c, c), (x, cy - c / 2)


class Tuile(ButtonBehavior, BoxLayout):
    """Gros bouton carré : icône au-dessus du libellé."""

    def __init__(self, texte, icone_nom, action=None, principal=False, **kw):
        kw.setdefault("size_hint_y", None)
        kw.setdefault("height", dp(76))
        super().__init__(orientation="vertical", padding=[dp(4), dp(10), dp(4), dp(8)], spacing=dp(4), **kw)
        self._fond = T.PRIMAIRE if principal else T.BTN
        self._c, _ = surface(self, self._fond, rayon=16, contour=not principal)
        self.add_widget(Icone(icone_nom, BLANC if principal else T.ACCENT, 24))
        lbl = Label(text=texte, font_size="12sp", bold=True, color=BLANC if principal else T.TEXT,
                    size_hint_y=None, height=dp(20), halign="center", valign="middle", shorten=True)
        lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.add_widget(lbl)
        if action:
            self.bind(on_release=action)

    def on_state(self, _w, etat):
        r, g, b, a = self._fond
        self._c.rgba = (min(1, r + .1), min(1, g + .1), min(1, b + .1), a) if etat == "down" else self._fond


class LigneMenu(ButtonBehavior, BoxLayout):
    """Ligne de menu : pastille d'icône, titre, explication, chevron."""

    def __init__(self, icone_nom, titre, detail="", action=None, **kw):
        kw.setdefault("size_hint_y", None)
        kw.setdefault("height", dp(64))
        super().__init__(padding=[dp(10), dp(8)], spacing=dp(12), **kw)
        self._c, _ = surface(self, (0, 0, 0, 0), rayon=14, contour=False)
        pastille = BoxLayout(size_hint=(None, None), size=(dp(44), dp(44)), pos_hint={"center_y": 0.5})
        surface(pastille, T.ACTIVE, rayon=13, contour=False)
        pastille.add_widget(Icone(icone_nom, T.ACCENT, 22))
        self.add_widget(pastille)
        textes = BoxLayout(orientation="vertical")
        for texte, taille, couleur, gras, valign in (
                (titre, "14sp", T.TEXT, True, "bottom" if detail else "middle"),
                (detail, "11.5sp", T.MUTED, False, "top")):
            if not texte:
                continue
            lbl = Label(text=texte, font_size=taille, color=couleur, bold=gras, halign="left", valign=valign,
                        shorten=True, shorten_from="right")
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            textes.add_widget(lbl)
        self.add_widget(textes)
        self.add_widget(Icone("droite", T.MUTED, 18, size_hint_x=None, width=dp(18)))
        if action:
            self.bind(on_release=action)

    def on_state(self, _w, etat):
        self._c.rgba = T.ACTIVE if etat == "down" else (0, 0, 0, 0)


class BoutonIcone(ButtonBehavior, Widget):
    """Petit bouton rond sans texte."""

    def __init__(self, icone_nom, action=None, couleur=None, **kw):
        kw.setdefault("size_hint", (None, None))
        kw.setdefault("size", (dp(40), dp(40)))
        super().__init__(**kw)
        self._c, _ = surface(self, T.BTN, rayon=12)
        with self.canvas:
            Color(*(couleur or T.TEXT))
            self._r = Rectangle(texture=icone(icone_nom))
        self.bind(pos=self._maj, size=self._maj)
        self._maj()
        if action:
            self.bind(on_release=action)

    def _maj(self, *_):
        c = dp(19)
        self._r.size, self._r.pos = (c, c), ((self.x + self.width / 2) - c / 2, (self.y + self.height / 2) - c / 2)

    def remplacer_icone(self, nom):
        self._r.texture = icone(nom)

    def on_state(self, _w, etat):
        self._c.rgba = T.ACTIVE if etat == "down" else T.BTN


class OngletNav(ButtonBehavior, BoxLayout):
    """Élément de la barre du bas."""

    def __init__(self, texte, icone_nom, **kw):
        super().__init__(orientation="vertical", padding=[0, dp(7), 0, dp(6)], spacing=dp(2), **kw)
        zone = BoxLayout(size_hint_y=None, height=dp(28))
        with zone.canvas.before:
            self._c_pilule = Color(0, 0, 0, 0)
            pilule = RoundedRectangle(radius=[dp(14)])

        def maj(*_):
            pilule.size = (dp(54), dp(28))
            pilule.pos = ((zone.x + zone.width / 2) - dp(27), (zone.y + zone.height / 2) - dp(14))
        zone.bind(pos=maj, size=maj)
        self._icone = Icone(icone_nom, T.MUTED, 21)
        zone.add_widget(self._icone)
        self.add_widget(zone)
        self._lbl = Label(text=texte, font_size="11sp", color=T.MUTED, size_hint_y=None, height=dp(17))
        self.add_widget(self._lbl)

    def activer(self, actif):
        self._c_pilule.rgba = T.ACTIVE if actif else (0, 0, 0, 0)
        self._icone.teinte.rgba = T.ACCENT if actif else T.MUTED
        self._lbl.color = T.TEXT if actif else T.MUTED
        self._lbl.bold = actif


# --------------------------------------------------------------------------- cartes

class Carte(BoxLayout):
    """Carte à hauteur automatique, avec titre et icône facultatifs."""

    def __init__(self, titre="", auto=True, icone_nom=None, **kw):
        kw.setdefault("orientation", "vertical")
        kw.setdefault("padding", dp(16))
        kw.setdefault("spacing", dp(10))
        kw.setdefault("size_hint_y", None)
        super().__init__(**kw)
        surface(self, T.CARD, rayon=20)
        if auto:
            self.bind(minimum_height=self.setter("height"))
        if titre:
            rang = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(9))
            if icone_nom:
                rang.add_widget(Icone(icone_nom, T.ACCENT, 20, size_hint_x=None, width=dp(20)))
            lbl = Label(text=titre, bold=True, font_size="15.5sp", color=T.TEXT, halign="left", valign="middle",
                        shorten=True, shorten_from="right")
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            _police_auto(lbl)
            rang.add_widget(lbl)
            self.add_widget(rang)


class _Entete(ButtonBehavior, BoxLayout):
    def __init__(self, titre, icone_nom=None, **kw):
        super().__init__(size_hint_y=None, height=dp(28), spacing=dp(9), **kw)
        if icone_nom:
            self.add_widget(Icone(icone_nom, T.ACCENT, 20, size_hint_x=None, width=dp(20)))
        lbl = Label(text=titre, bold=True, font_size="14.5sp", color=T.TEXT, halign="left", valign="middle",
                    shorten=True, shorten_from="right")
        lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.add_widget(lbl)
        self.chevron = Icone("bas", T.MUTED, 20, size_hint_x=None, width=dp(22))
        self.add_widget(self.chevron)


class CarteRepliable(Carte):
    """Carte dont le contenu se déplie au toucher."""

    def __init__(self, titre="", ouverte=False, icone_nom=None, **kw):
        kw.setdefault("padding", [dp(16), dp(14)])
        super().__init__(titre="", **kw)
        self._corps, self._ouverte = [], bool(ouverte)
        self._entete = _Entete(titre, icone_nom)
        self._entete.bind(on_release=self.basculer)
        self._fleche()
        super().add_widget(self._entete)

    def _fleche(self):
        self._entete.chevron._r.texture = icone("haut" if self._ouverte else "bas")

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
        self._fleche()


# --------------------------------------------------------------------------- champs

def champ(texte="", hint="", **kw):
    kw.setdefault("multiline", False)
    if not kw["multiline"]:
        kw.setdefault("size_hint_y", None)
        kw.setdefault("height", dp(46))
    t = TextInput(
        text=str(texte), hint_text=hint, background_normal="", background_active="",
        background_color=(0, 0, 0, 0), foreground_color=T.TEXT, hint_text_color=T.MUTED,
        cursor_color=T.ACCENT, selection_color=T.PRIMAIRE[:3] + (0.4,),
        padding=[dp(14), dp(13), dp(14), dp(10)], font_size="14sp", **kw,
    )
    _, c_trait = surface(t, T.INPUT, rayon=12, index=0)
    t.bind(focus=lambda _w, f: setattr(c_trait, "rgba", T.PRIMAIRE if f else T.CONTOUR))
    return t


class OptionPro(SpinnerOption):
    def __init__(self, **kw):
        kw.setdefault("height", dp(46))
        kw.setdefault("font_size", "14sp")
        super().__init__(**kw)
        self.background_normal = self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        self.color = T.TEXT
        surface(self, T.INPUT[:3] + (1,), rayon=8)
        _police_auto(self)


class _Liste(Spinner):
    """Liste déroulante dont le menu n'est construit qu'à la première ouverture (27 listes au démarrage = 2 à 3 s)."""
    _pret = False

    def _build_dropdown(self, *a):
        if self._pret:
            super()._build_dropdown(*a)

    def _update_dropdown(self, *a, **kw):
        if self._pret:
            super()._update_dropdown(*a, **kw)

    def _toggle_dropdown(self, *a):
        if not self._pret:
            self._pret = True
            super()._build_dropdown()
            super()._update_dropdown()
        super()._toggle_dropdown(*a)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.background_normal = self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        surface(self, T.INPUT, rayon=12)
        with self.canvas.after:
            Color(*T.MUTED)
            chevron = Rectangle(texture=icone("bas"))

        def maj(*_):
            chevron.size = (dp(18), dp(18))
            chevron.pos = (self.x + self.width - dp(32), (self.y + self.height / 2) - dp(9))
            self.text_size = (self.width, None)
        self.bind(pos=maj, size=maj)
        _police_auto(self)


def liste(texte, valeurs, **kw):
    kw.setdefault("size_hint_y", None)
    kw.setdefault("height", dp(46))
    return _Liste(text=str(texte), values=valeurs, color=T.TEXT, font_size="14sp", halign="left",
                  valign="middle", padding=[dp(14), 0, dp(38), 0], shorten=True, shorten_from="right",
                  option_cls=OptionPro, **kw)


def ligne(libelle, widget, h=None):
    """Libellé au-dessus du champ : alignement net sur tous les téléphones."""
    r = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(70), spacing=dp(5))
    lbl = Label(text=libelle, font_size="12sp", color=T.MUTED, size_hint_y=None, height=dp(19),
                halign="left", valign="middle")
    lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
    r.add_widget(lbl)
    widget.size_hint_x = 1
    r.add_widget(widget)
    return r


class Interrupteur(ButtonBehavior, Widget):
    active = BooleanProperty(False)

    def __init__(self, **kw):
        kw.setdefault("size_hint", (None, None))
        kw.setdefault("size", (dp(48), dp(28)))
        kw.setdefault("pos_hint", {"center_y": 0.5})
        super().__init__(**kw)
        with self.canvas:
            self._c_piste = Color()
            self._piste = RoundedRectangle(radius=[dp(14)])
            self._c_bouton = Color(1, 1, 1, 1)
            self._bouton = RoundedRectangle(radius=[dp(10)])
        self.bind(pos=self._maj, size=self._maj, active=self._maj)
        self._maj()

    def on_release(self):
        self.active = not self.active

    def _maj(self, *_):
        self._c_piste.rgba = T.PRIMAIRE if self.active else T.BTN
        self._c_bouton.rgba = BLANC if self.active else T.MUTED
        self._piste.pos, self._piste.size = self.pos, self.size
        d = dp(20)
        x = self.x + self.width - d - dp(4) if self.active else self.x + dp(4)
        self._bouton.pos, self._bouton.size = (x, (self.y + self.height / 2) - d / 2), (d, d)


def ligne_switch(libelle, actif):
    r = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(12))
    lbl = Label(text=libelle, font_size="13sp", color=T.TEXT, halign="left", valign="middle")
    lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
    r.add_widget(lbl)
    s = Interrupteur(active=bool(actif))
    r.add_widget(s)
    return r, s


def _fichier_interface(nom, image):
    d = Path(dossier_donnees()) / "interface"
    d.mkdir(parents=True, exist_ok=True)
    f = d / nom
    if not f.is_file():
        image.save(f)
    return str(f)


def curseur_reglable(**kw):
    """Slider fin avec pastille ronde."""
    from PIL import ImageDraw
    rond = Image.new("RGBA", (192, 192), (0, 0, 0, 0))
    d = ImageDraw.Draw(rond)
    d.ellipse((0, 0, 191, 191), fill=(183, 160, 255, 255))
    d.ellipse((48, 48, 143, 143), fill=(255, 255, 255, 255))
    pastille = _fichier_interface("curseur.png", rond.resize((64, 64), Image.Resampling.LANCZOS))
    vide = _fichier_interface("vide.png", Image.new("RGBA", (8, 8), (0, 0, 0, 0)))
    kw.setdefault("size_hint_y", None)
    kw.setdefault("height", dp(34))
    s = Slider(cursor_image=pastille, cursor_disabled_image=pastille, cursor_size=(dp(22), dp(22)),
               background_horizontal=vide, value_track=True, value_track_color=T.PRIMAIRE,
               value_track_width=dp(2), padding=dp(12), **kw)
    with s.canvas.before:
        Color(*T.BTN)
        piste = RoundedRectangle(radius=[dp(2)])

    def maj(*_):
        piste.pos = (s.x + s.padding, (s.y + s.height / 2) - dp(2))
        piste.size = (max(0, s.width - 2 * s.padding), dp(4))
    s.bind(pos=maj, size=maj)
    return s


class Barre(Widget):
    """Barre de progression fine, invisible tant que rien n'est lancé."""
    max = NumericProperty(1)
    value = NumericProperty(0)

    def __init__(self, **kw):
        kw.setdefault("size_hint_y", None)
        kw.setdefault("height", 0)
        super().__init__(**kw)
        with self.canvas:
            self._c_piste = Color(0, 0, 0, 0)
            self._piste = RoundedRectangle(radius=[dp(3)])
            self._c_val = Color(0, 0, 0, 0)
            self._val = RoundedRectangle(radius=[dp(3)])
        self.bind(pos=self._maj, size=self._maj, value=self._maj)

    def _maj(self, *_):
        visible = self.value > 0
        self.height = dp(6) if visible else 0
        self._c_piste.rgba = T.BTN if visible else (0, 0, 0, 0)
        self._c_val.rgba = T.PRIMAIRE if visible else (0, 0, 0, 0)
        ratio = max(0.0, min(1.0, self.value / float(self.max or 1)))
        self._piste.pos, self._piste.size = self.pos, (self.width, dp(6))
        self._val.pos, self._val.size = self.pos, (self.width * ratio, dp(6))


# --------------------------------------------------------------------------- fenêtres

class Popup(_PopupKivy):
    """Fenêtre arrondie, sans trait bleu."""

    def __init__(self, **kw):
        kw.setdefault("separator_height", 0)
        kw.setdefault("title_size", "16sp")
        kw["title_color"] = T.TEXT
        kw["background"] = _fichier_interface("vide.png", Image.new("RGBA", (8, 8), (0, 0, 0, 0)))
        kw.setdefault("overlay_color", (0, 0, 0, 0.72))
        super().__init__(**kw)
        surface(self, T.BARRE[:3] + (1,), rayon=22)


appliquer_theme(True)
