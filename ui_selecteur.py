"""Sélecteur de fichiers : liste claire avec vignettes, à la place des grosses icônes de dossiers de Kivy."""
import os
import threading
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from ui_pro import T, BoutonIcone, BoutonPro, Icone, Popup, Texte, surface

RACINE = "/storage/emulated/0"
PAR_PAGE = 60
_EXT_IMAGES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")


def _taille(n):
    for unite in ("o", "Ko", "Mo"):
        if n < 1024:
            return f"{n:.0f} {unite}"
        n /= 1024.0
    return f"{n:.1f} Go"


class _Ligne(ButtonBehavior, BoxLayout):
    def __init__(self, nom, detail, dossier, **kw):
        super().__init__(size_hint_y=None, height=dp(60), padding=[dp(8), dp(7)], spacing=dp(12), **kw)
        self._c, _ = surface(self, (0, 0, 0, 0), rayon=14, contour=False)
        self.vignette = BoxLayout(size_hint=(None, None), size=(dp(46), dp(46)))
        surface(self.vignette, T.BTN, rayon=11, contour=False)
        self.vignette.add_widget(Icone("dossier" if dossier else "fichier", T.ACCENT if dossier else T.MUTED, 22))
        self.add_widget(self.vignette)
        textes = BoxLayout(orientation="vertical")
        for texte, taille, couleur, valign in ((nom, "13.5sp", T.TEXT, "bottom" if detail else "middle"),
                                               (detail, "11sp", T.MUTED, "top")):
            if not texte:
                continue
            lbl = Label(text=texte, font_size=taille, color=couleur, halign="left", valign=valign,
                        shorten=True, shorten_from="right")
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            textes.add_widget(lbl)
        self.add_widget(textes)
        self.marque = Icone("droite" if dossier else "coche", T.MUTED, 18, size_hint_x=None, width=dp(22))
        if not dossier:
            self.marque.teinte.rgba = (0, 0, 0, 0)
        self.add_widget(self.marque)

    def cocher(self, oui):
        self._c.rgba = T.ACTIVE if oui else (0, 0, 0, 0)
        self.marque.teinte.rgba = T.ACCENT if oui else (0, 0, 0, 0)

    def montrer_image(self, texture):
        self.vignette.clear_widgets()
        with self.vignette.canvas:
            Color(1, 1, 1, 1)
            r = RoundedRectangle(texture=texture, pos=self.vignette.pos, size=self.vignette.size, radius=[dp(11)])
        self.vignette.bind(pos=lambda w, v: setattr(r, "pos", v), size=lambda w, v: setattr(r, "size", v))


class SelecteurPopup(Popup):
    """Même appel qu'avant : callback(liste_des_chemins, dossier)."""

    def __init__(self, titre, extensions, multi, callback, dossier_depart=None, **kw):
        super().__init__(title=titre, size_hint=(0.96, 0.92), **kw)
        self.callback, self.multi = callback, multi
        self.exts = tuple(e.replace("*", "").lower() for e in extensions)
        self.selection, self._lignes, self._generation = [], {}, 0
        racine_ok = os.path.isdir(RACINE)
        self.racine = RACINE if racine_ok else os.path.expanduser("~")
        self.dossier = dossier_depart if dossier_depart and os.path.isdir(dossier_depart) else self.racine

        box = BoxLayout(orientation="vertical", padding=[dp(6), dp(8), dp(6), dp(6)], spacing=dp(10))
        raccourcis = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(6))
        self._raccourcis = []
        for nom, chemin in (("Téléch.", "Download"), ("Photos", "DCIM"), ("Images", "Pictures"), ("Tout", "")):
            chemin = os.path.join(self.racine, chemin) if chemin else self.racine
            if os.path.isdir(chemin):
                b = BoutonPro(text=nom, height=dp(36), font_size="12sp")
                b.bind(on_release=lambda _b, c=chemin: self._ouvrir(c))
                self._raccourcis.append((b, chemin))
                raccourcis.add_widget(b)
        if self._raccourcis:
            box.add_widget(raccourcis)

        fil = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(10))
        fil.add_widget(BoutonIcone("gauche", lambda *_: self._ouvrir(os.path.dirname(self.dossier))))
        self.lbl_chemin = Label(font_size="12sp", color=T.MUTED, halign="left", valign="middle",
                                shorten=True, shorten_from="left")
        self.lbl_chemin.bind(size=lambda w, s: setattr(w, "text_size", s))
        fil.add_widget(self.lbl_chemin)
        box.add_widget(fil)

        self.defil = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.contenu = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(2))
        self.contenu.bind(minimum_height=self.contenu.setter("height"))
        self.defil.add_widget(self.contenu)
        box.add_widget(self.defil)

        bar = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        b_non = BoutonPro(text="Annuler", size_hint_x=0.4, height=dp(48))
        b_non.bind(on_release=lambda *_: self.dismiss())
        self.b_ok = BoutonPro(text="Valider", variante="primaire", height=dp(48))
        self.b_ok.bind(on_release=self._ok)
        bar.add_widget(b_non)
        bar.add_widget(self.b_ok)
        box.add_widget(bar)
        self.content = box
        self._ouvrir(self.dossier)

    # ------------------------------------------------------------ navigation
    def _ouvrir(self, dossier):
        if not dossier or not os.path.isdir(dossier):
            return
        self.dossier = dossier
        self.selection = []
        self._generation += 1
        relatif = dossier[len(self.racine):].strip("/") if dossier.startswith(self.racine) else dossier
        self.lbl_chemin.text = "Stockage" + (" / " + relatif.replace("/", " / ") if relatif else "")
        for b, chemin in self._raccourcis:
            b.set_bg(T.ACTIVE if chemin == dossier else T.BTN)
        self._maj_bouton()

        dossiers, fichiers, erreur = [], [], None
        try:
            with os.scandir(dossier) as it:
                for e in it:
                    if e.name.startswith("."):
                        continue
                    try:
                        if e.is_dir():
                            dossiers.append((e.name, e.path, None))
                        elif e.name.lower().endswith(self.exts):
                            s = e.stat()
                            fichiers.append((e.name, e.path, s))
                    except OSError:
                        pass
        except OSError:
            erreur = "Ce dossier est protégé par Android."
        dossiers.sort(key=lambda x: x[0].lower())
        fichiers.sort(key=lambda x: x[2].st_mtime, reverse=True)     # les plus récents d'abord
        self._elements = fichiers + dossiers if fichiers else dossiers
        self.contenu.clear_widgets()
        self._lignes = {}
        self.defil.scroll_y = 1
        if not self._elements:
            self.contenu.add_widget(Texte(text=erreur or "Aucun fichier compatible dans ce dossier.",
                                          color=T.MUTED, halign="center"))
        self._ajouter_page(0)

    def _ajouter_page(self, debut):
        images = []
        for nom, chemin, stat in self._elements[debut:debut + PAR_PAGE]:
            dossier = stat is None
            ligne = _Ligne(nom, "" if dossier else _taille(stat.st_size), dossier)
            if dossier:
                ligne.bind(on_release=lambda _b, c=chemin: self._ouvrir(c))
            else:
                ligne.bind(on_release=lambda _b, c=chemin: self._basculer(c))
                self._lignes[chemin] = ligne
                if nom.lower().endswith(_EXT_IMAGES):
                    images.append(chemin)
            self.contenu.add_widget(ligne)
        suite = debut + PAR_PAGE
        if suite < len(self._elements):
            b = BoutonPro(text=f"Afficher plus ({len(self._elements) - suite})", variante="texte")

            def plus(bouton):
                self.contenu.remove_widget(bouton)
                self._ajouter_page(suite)
            b.bind(on_release=plus)
            self.contenu.add_widget(b)
        if images:
            threading.Thread(target=self._vignettes, args=(images, self._generation), daemon=True).start()

    def _vignettes(self, chemins, generation):
        for chemin in chemins:
            if generation != self._generation:
                return
            try:
                with Image.open(chemin) as im:
                    im.draft("RGB", (192, 192))
                    petite = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (96, 96))
                tampon = BytesIO()
                petite.save(tampon, format="PNG", compress_level=1)
            except Exception:
                continue
            Clock.schedule_once(lambda _dt, c=chemin, d=tampon.getvalue(): self._poser(c, d, generation))

    def _poser(self, chemin, donnees, generation):
        if generation == self._generation and chemin in self._lignes:
            self._lignes[chemin].montrer_image(CoreImage(BytesIO(donnees), ext="png").texture)

    # ------------------------------------------------------------ sélection
    def _basculer(self, chemin):
        if chemin in self.selection:
            self.selection.remove(chemin)
        else:
            if not self.multi:
                self.selection = []
            self.selection.append(chemin)
        for c, ligne in self._lignes.items():
            ligne.cocher(c in self.selection)
        self._maj_bouton()

    def _maj_bouton(self):
        n = len(self.selection)
        self.b_ok.text = f"Valider ({n})" if n else "Valider"
        self.b_ok.opacity = 1 if n else 0.45
        self.b_ok.disabled = not n

    def _ok(self, *_):
        sel, dossier = list(self.selection), self.dossier
        self.dismiss()
        if sel:
            self.callback(sel, dossier)
