"""Aperçu plein écran de KoraStudio : photo (zoom, rotation, recadrage), audio (lecteur), vidéo, document.

Point d'entrée : ouvrir_apercu(chemin, on_modifie=None). Rien n'est modifié sans « Enregistrer » ; l'original
n'est jamais écrasé (une copie « _modifie » est créée).
"""
import os
import threading
import time
from io import BytesIO
from pathlib import Path

from PIL import Image
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.core.window import Window
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.graphics.transformation import Matrix
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image as KImage
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.scatter import Scatter
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.stencilview import StencilView
from kivy.uix.widget import Widget

import formats_fichiers as FF
import favoris
from lecteur_client import LECTEUR
from ui_texture import texture_pil
from ui_outils_doc import OutilsDocument
from ui_doc_styles import StylesDocument
from ui_pro import icone
from ui_pro import BoutonIcone, BoutonPro, Icone, Popup, T, Texte, surface
from ui_visionneuse import HabillagePhoto

MAX_AFFICHAGE = 2200


def _texture(im):
    return texture_pil(im)


def _enregistrer_copie(im, chemin_source):
    p = Path(chemin_source)
    ext = p.suffix.lower() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".bmp") else ".png"
    dossiers = [p.parent]
    try:
        from parametres_omnimath import dossier_donnees
        autre = Path(dossier_donnees()) / "exports"
        autre.mkdir(parents=True, exist_ok=True)
        dossiers.append(autre)
    except Exception:
        pass
    for d in dossiers:
        cand, n = d / f"{p.stem}_modifie{ext}", 1
        while cand.exists():
            cand = d / f"{p.stem}_modifie_{n}{ext}"
            n += 1
        try:
            if ext in (".jpg", ".jpeg") and im.mode != "RGB":
                im = im.convert("RGB")
            im.save(cand, quality=95) if ext in (".jpg", ".jpeg", ".webp") else im.save(cand)
            return str(cand)
        except Exception:
            continue
    raise OSError("aucun dossier accessible en écriture")


# ============================================================================ recadrage
class _Rognage(Widget):
    """Rectangle de recadrage à 4 poignées sur la zone où l'image est affichée."""

    POIGNEE = dp(30)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.zone = (0, 0, 1, 1)            # x, y, l, h de l'image affichée
        self.boite = [0.08, 0.08, 0.92, 0.92]   # gauche, bas, droite, haut (0..1 dans l'image)
        self._mode = None
        self.bind(pos=self._dessiner, size=self._dessiner)

    def regler(self, zone):
        self.zone = zone
        self._dessiner()

    def _px(self):
        zx, zy, zl, zh = self.zone
        g, b, d, h = self.boite
        return zx + g * zl, zy + b * zh, zx + d * zl, zy + h * zh

    def _dessiner(self, *_):
        self.canvas.clear()
        zx, zy, zl, zh = self.zone
        x0, y0, x1, y1 = self._px()
        with self.canvas:
            Color(0, 0, 0, 0.62)
            Rectangle(pos=(zx, zy), size=(zl, y0 - zy))
            Rectangle(pos=(zx, y1), size=(zl, zy + zh - y1))
            Rectangle(pos=(zx, y0), size=(x0 - zx, y1 - y0))
            Rectangle(pos=(x1, y0), size=(zx + zl - x1, y1 - y0))
            Color(1, 1, 1, 0.95)
            Line(rectangle=(x0, y0, x1 - x0, y1 - y0), width=dp(1.4))
            Color(1, 1, 1, 0.35)
            for i in (1, 2):
                Line(points=[x0 + (x1 - x0) * i / 3, y0, x0 + (x1 - x0) * i / 3, y1], width=dp(0.7))
                Line(points=[x0, y0 + (y1 - y0) * i / 3, x1, y0 + (y1 - y0) * i / 3], width=dp(0.7))
            Color(*T.PRIMAIRE)
            r = dp(9)
            for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
                Rectangle(pos=(x - r, y - r), size=(2 * r, 2 * r))

    def _proche(self, x, y):
        x0, y0, x1, y1 = self._px()
        for nom, (cx, cy) in (("bg", (x0, y0)), ("bd", (x1, y0)), ("hd", (x1, y1)), ("hg", (x0, y1))):
            if abs(x - cx) < self.POIGNEE and abs(y - cy) < self.POIGNEE:
                return nom
        if x0 < x < x1 and y0 < y < y1:
            return "corps"
        return None

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False
        self._mode = self._proche(*touch.pos)
        if self._mode:
            touch.grab(self)
            return True
        return False

    def on_touch_move(self, touch):
        if touch.grab_current is not self or not self._mode:
            return False
        zx, zy, zl, zh = self.zone
        dx, dy = touch.dx / max(zl, 1), touch.dy / max(zh, 1)
        g, b, d, h = self.boite
        mini = 0.06
        if self._mode == "corps":
            dx = max(-g, min(1 - d, dx))
            dy = max(-b, min(1 - h, dy))
            g, d, b, h = g + dx, d + dx, b + dy, h + dy
        else:
            if "g" in self._mode:
                g = max(0, min(d - mini, g + dx))
            if "d" in self._mode:
                d = min(1, max(g + mini, d + dx))
            if self._mode.startswith("b"):
                b = max(0, min(h - mini, b + dy))
            if self._mode.startswith("h"):
                h = min(1, max(b + mini, h + dy))
        self.boite = [g, b, d, h]
        self._dessiner()
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is self:
            touch.ungrab(self)
            self._mode = None
            return True
        return False


# ============================================================================ socle plein écran
class _Plein(ModalView):
    def __init__(self, titre, **kw):
        super().__init__(size_hint=(1, 1), auto_dismiss=False, background="", background_color=(0.02, 0.015, 0.04, 1),
                         overlay_color=(0, 0, 0, 1), **kw)
        self.racine = BoxLayout(orientation="vertical")
        self.haut = haut = BoxLayout(size_hint_y=None, height=dp(54), padding=[dp(10), dp(6)], spacing=dp(8))
        self.lbl_titre = Label(text=titre, font_size="14sp", color=T.TEXT, halign="left", valign="middle",
                               shorten=True, shorten_from="center")
        self.lbl_titre.bind(size=lambda w, s: setattr(w, "text_size", s))
        haut.add_widget(self.lbl_titre)
        haut.add_widget(BoutonIcone("fermer", lambda *_: self.fermer(), T.TEXT, size_hint=(None, None),
                                    size=(dp(42), dp(42))))
        self.racine.add_widget(haut)
        self.zone = FloatLayout()
        self.racine.add_widget(self.zone)
        self.barre = BoxLayout(size_hint_y=None, height=dp(58), padding=[dp(8), dp(6)], spacing=dp(6))
        self.racine.add_widget(self.barre)
        self.info = Label(text="", font_size="11sp", color=T.MUTED, size_hint_y=None, height=dp(22))
        self.racine.add_widget(self.info)
        self.add_widget(self.racine)

    # ---- un toucher court (sans glisser) masque ou affiche les boutons
    TOUCHER_MASQUE = False
    GARDER_PLACE = False          # vrai : la photo ne bouge pas et garde son zoom
    _masque, _attente = False, None

    def on_touch_down(self, touch):
        if touch.is_double_tap and self._attente:       # double toucher = zoom, pas masquage
            self._attente.cancel()
            self._attente = None
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        fait = super().on_touch_up(touch)
        if (self.TOUCHER_MASQUE and self.zone.collide_point(*touch.pos) and not touch.is_mouse_scrolling
                and not touch.is_double_tap and not touch.ud.get("bascule")
                and abs(touch.x - touch.ox) < dp(10) and abs(touch.y - touch.oy) < dp(10)
                and time.time() - touch.time_start < 0.35 and self._peut_masquer()):
            touch.ud["bascule"] = True
            self._attente = Clock.schedule_once(self._basculer_barres, 0.3)
        return fait

    def _peut_masquer(self):
        return True

    def _basculer_barres(self, *_):
        self._attente, self._masque = None, not self._masque
        if self._masque:
            self._barres = [(w, w.height) for w in self.racine.children if w is not self.zone]
        for w, h in self._barres:
            w.opacity, w.disabled = (0, True) if self._masque else (1, False)
            if not self.GARDER_PLACE:
                w.height = 0 if self._masque else h

    def fermer(self):
        self.dismiss()

    def bouton(self, texte, action, icone=None, variante=None, **kw):
        b = BoutonPro(text=texte, icone_nom=icone, variante=variante, height=dp(46), font_size="11.5sp", **kw)
        b.bind(on_release=lambda *_: action())
        self.barre.add_widget(b)
        return b


# ============================================================================ photo
class ApercuImage(HabillagePhoto, _Plein):
    """Visionneuse : on REGARDE (zoom, glisser pour la photo suivante, partager, supprimer).
    Les outils de modification n'apparaissent que si on touche « Modifier »."""

    TOUCHER_MASQUE = GARDER_PLACE = True

    def _peut_masquer(self):
        return not self._mode_rognage and not self._mode_edition

    def __init__(self, chemin, on_modifie=None, liste=None, index=0, on_supprime=None, **kw):
        super().__init__(Path(chemin).name, **kw)
        self._habiller()
        self.liste = [str(c) for c in liste] if liste else [str(chemin)]
        self.i = max(0, min(int(index), len(self.liste) - 1))
        self.chemin, self.on_modifie, self.on_supprime = self.liste[self.i], on_modifie, on_supprime
        self._gen, self._depart = 0, None
        self._mode_edition = False
        self.complet = self.affiche = None
        self.modifie = False
        self._mode_rognage = False
        self._anim = FF.extension(self.chemin) in ("gif", "apng")
        self.cadre = StencilView(pos_hint={"x": 0, "y": 0})
        self.zone.add_widget(self.cadre)
        self.scatter = Scatter(do_rotation=False, scale_min=0.4, scale_max=12, auto_bring_to_front=False,
                               size_hint=(None, None))
        self.image = KImage(size_hint=(None, None), allow_stretch=True, keep_ratio=True)
        self.image.fit_mode = "contain"          # Kivy >= 2.2 ; les anciennes versions utilisent allow_stretch
        self.scatter.add_widget(self.image)
        self.cadre.add_widget(self.scatter)
        self.rognage = _Rognage(size_hint=(1, 1), pos_hint={"x": 0, "y": 0})
        self.zone.add_widget(self.rognage)
        self.rognage.opacity = 0
        self.rognage.disabled = True
        self.cadre.bind(size=self._ajuster, pos=self._ajuster)
        self.scatter.bind(scale=self._sur_zoom)
        self._construire_barre()
        self._titre()
        self.info.text = "Chargement…"
        threading.Thread(target=self._charger, args=(self._gen, self.chemin), daemon=True).start()

    def _sur_zoom(self, *_):
        self.scatter.do_translation = self.scatter.scale > 1.05     # image fixe tant qu'elle n'est pas agrandie

    # ---- barre
    def _construire_barre(self):
        self.barre.clear_widgets()
        self.barre.padding, self.barre.spacing = [dp(8), dp(6)], dp(6)
        if self._mode_rognage:
            self.bouton("Annuler", self._fin_rognage)
            self.bouton("Appliquer", lambda: self._fin_rognage(True), variante="primaire")
            return
        if self._mode_edition:
            self.bouton("Tourner", self._tourner)
            self.bouton("Rogner", self._debut_rognage)
            if self.modifie:
                self.bouton("Enregistrer", self._enregistrer, variante="primaire")
            self.bouton("Terminé", self._quitter_edition)
            return
        self._barre_actions()

    def _entrer_edition(self):
        self._mode_edition = True
        self._construire_barre()
        self.info.text = "Mode modification : tourner ou rogner, puis Enregistrer (une copie est créée)."

    def _quitter_edition(self):
        self._mode_edition = False
        self._construire_barre()
        self._rafraichir() if self.complet is not None else None

    def _partager(self):
        try:
            import partage_android
            ok, msg = partage_android.partager([self.chemin])
        except Exception as e:
            ok, msg = False, str(e)
        self.info.text = msg

    def _demander_suppression(self):
        box = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(12))
        box.add_widget(Texte(text=Path(self.chemin).name + "\nImpossible à annuler.", halign="center"))
        rang = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        pop = Popup(title="Supprimer définitivement ?", content=box, size_hint=(0.88, None), height=dp(220))
        non, oui = BoutonPro(text="Annuler"), BoutonPro(text="Supprimer", variante="danger")
        non.bind(on_release=lambda *_: pop.dismiss())
        oui.bind(on_release=lambda *_: (pop.dismiss(), self._supprimer()))
        rang.add_widget(non)
        rang.add_widget(oui)
        box.add_widget(rang)
        pop.open()

    def _supprimer(self):
        import suppression
        ancien = self.chemin
        ok, msg = suppression.supprimer(ancien)
        if not ok:
            self.info.text = msg
            return
        if self.on_supprime:
            self.on_supprime(ancien)
        self.liste.pop(self.i)
        if not self.liste:
            self.dismiss()
            return
        self.i = min(self.i, len(self.liste) - 1)
        self._ouvrir_courant()
        self.info.text = msg

    # ---- navigation (glisser vers la gauche / la droite)
    def _aller(self, delta):
        if len(self.liste) > 1 and not self._mode_rognage:
            self.i = (self.i + delta) % len(self.liste)
            self._ouvrir_courant()

    def _ouvrir_courant(self):
        self.chemin = self.liste[self.i]
        self._gen += 1
        self.complet = self.affiche = None
        self.modifie, self._mode_edition, self._mode_rognage = False, False, False
        self.rognage.opacity, self.rognage.disabled = 0, True
        if getattr(self, "_svg_widget", None) is not None:      # retour à l'image normale après un SVG
            self.scatter.remove_widget(self._svg_widget)
            self._svg_widget, self._svg_taille = None, None
            if self.image.parent is None:
                self.scatter.add_widget(self.image)
        self.image.texture = None
        self.image.source = ""
        self._anim = FF.extension(self.chemin) in ("gif", "apng")
        self._construire_barre()
        self._titre()
        self._ajuster()
        self.info.text = "Chargement…"
        threading.Thread(target=self._charger, args=(self._gen, self.chemin), daemon=True).start()

    def on_touch_down(self, touch):
        if touch.is_double_tap and self.cadre.collide_point(*touch.pos) and not self._mode_rognage:
            if self.scatter.scale > 1.2:
                self._ajuster()
            else:
                self.scatter.apply_transform(Matrix().scale(2.5, 2.5, 2.5), anchor=self.scatter.to_local(*touch.pos))
            return True
        self._depart = touch.pos if self.cadre.collide_point(*touch.pos) else None
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        depart, self._depart = self._depart, None
        if (depart and not self._mode_rognage and self.scatter.scale <= 1.05
                and abs(touch.x - depart[0]) > dp(80) and abs(touch.y - depart[1]) < abs(touch.x - depart[0]) * 0.6):
            self._aller(-1 if touch.x > depart[0] else 1)       # vers la droite : photo précédente
            return True
        return super().on_touch_up(touch)

    # ---- chargement
    def _charger(self, gen, chemin):
        ext = FF.extension(chemin)
        try:
            if ext in ("svg", "svgz"):
                Clock.schedule_once(lambda *_: gen == self._gen and self._afficher_svg())
                return
            if self._anim:
                Clock.schedule_once(lambda *_: gen == self._gen and self._afficher_anime())
                return
            import moteur_korastudio as M
            im, _etat = M.charger_ou_reparer_image(chemin, True)
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGBA" if "transparency" in im.info else "RGB")
            if max(im.size) > 4096:              # évite de saturer la mémoire avec les très grandes photos
                im.thumbnail((4096, 4096))
            Clock.schedule_once(lambda *_: gen == self._gen and self._poser(im))
        except Exception as e:
            message = f"Aperçu impossible : {e}"
            Clock.schedule_once(lambda *_: gen == self._gen and setattr(self.info, "text", message))

    def _poser(self, im):
        self.complet = im
        self._rafraichir()

    def _rafraichir(self):
        a = self.complet.copy()
        a.thumbnail((MAX_AFFICHAGE, MAX_AFFICHAGE))
        self.affiche = a
        self.image.texture = _texture(a)
        self.info.text = f"{self.complet.width} × {self.complet.height} px" + ("  •  modifiée" if self.modifie else "")
        self._ajuster()

    def _afficher_anime(self):
        self.image.source = self.chemin
        self.image.anim_delay = 0.06
        self.image.reload()
        self.info.text = "GIF animé"
        self._ajuster()

    def _afficher_svg(self):
        try:
            from kivy.graphics.svg import Svg
            self.scatter.remove_widget(self.image)
            self._svg_widget = Widget()
            with self._svg_widget.canvas:
                svg = Svg(self.chemin)
            self._svg_widget.size = (svg.width or 400, svg.height or 400)
            self.scatter.size = self._svg_widget.size
            self.scatter.add_widget(self._svg_widget)
            self._svg_taille = tuple(self._svg_widget.size)
            self.info.text = "Image vectorielle (SVG)"
            self._ajuster()
        except Exception as e:
            self.info.text = f"SVG non affichable ici ({e})"

    # ---- affichage
    def _taille_image(self):
        if self.complet is not None:
            return self.complet.size
        if getattr(self, "_svg_taille", None):
            return self._svg_taille
        t = self.image.texture
        return t.size if t else (1, 1)

    def _ajuster(self, *_):
        w, h = self.cadre.size
        if w < 2 or h < 2:
            return
        iw, ih = self._taille_image()
        if getattr(self, "_svg_taille", None):
            s = min(w / iw, h / ih)
            self.scatter.scale = s
            self.scatter.pos = (self.cadre.x + (w - iw * s) / 2, self.cadre.y + (h - ih * s) / 2)
        else:
            self.scatter.scale = 1
            self.scatter.rotation = 0
            self.scatter.size = (w, h)
            self.scatter.pos = self.cadre.pos
            self.image.size = (w, h)             # un Scatter ne redimensionne pas ses enfants tout seul
            self.image.pos = (0, 0)
        if self._mode_rognage:
            self.rognage.regler(self._zone_image())

    def _zone_image(self):
        iw, ih = self._taille_image()
        w, h = self.cadre.size
        s = min(w / iw, h / ih)
        dw, dh = iw * s, ih * s
        return (self.cadre.x + (w - dw) / 2, self.cadre.y + (h - dh) / 2, dw, dh)

    def _zoom(self, facteur):
        centre = self.cadre.center
        nouveau = self.scatter.scale * facteur
        if not (self.scatter.scale_min <= nouveau <= self.scatter.scale_max):
            return
        self.scatter.apply_transform(Matrix().scale(facteur, facteur, facteur), anchor=self.scatter.to_local(*centre))

    # ---- modifications
    def _tourner(self):
        if self.complet is None:
            self.info.text = "Rotation impossible sur ce type d'image."
            return
        self.complet = self.complet.rotate(-90, expand=True)
        self.modifie = True
        self._rafraichir()
        self._construire_barre()

    def _debut_rognage(self):
        if self.complet is None:
            self.info.text = "Recadrage impossible sur ce type d'image."
            return
        self._ajuster()
        self._mode_rognage = True
        self.rognage.boite = [0.08, 0.08, 0.92, 0.92]
        self.rognage.regler(self._zone_image())
        self.rognage.opacity, self.rognage.disabled = 1, False
        self._construire_barre()
        self.info.text = "Glissez les coins ou le cadre, puis « Appliquer »."

    def _fin_rognage(self, appliquer=False):
        if appliquer and self.complet is not None:
            g, b, d, h = self.rognage.boite
            w, hh = self.complet.size
            boite = (int(g * w), int((1 - h) * hh), int(d * w), int((1 - b) * hh))
            if boite[2] - boite[0] > 8 and boite[3] - boite[1] > 8:
                self.complet = self.complet.crop(boite)
                self.modifie = True
        self._mode_rognage = False
        self.rognage.opacity, self.rognage.disabled = 0, True
        self._rafraichir()
        self._construire_barre()

    def fermer(self):
        self.complet = self.affiche = None
        self.image.texture = None
        super().fermer()

    def _enregistrer(self):
        try:
            sortie = _enregistrer_copie(self.complet, self.chemin)
        except Exception as e:
            self.info.text = f"Enregistrement impossible : {e}"
            return
        self.info.text = f"Enregistré : {Path(sortie).name}"
        self.modifie = False
        self._construire_barre()
        if self.on_modifie:
            self.on_modifie(sortie)


# ============================================================================ audio
LIBELLE_BOUCLE = {"aucune": "Pas de boucle", "une": "Boucle : ce morceau", "liste": "Boucle : toute la file"}


def _mmss(sec):
    sec = int(max(0, sec))
    return f"{sec // 60}:{sec % 60:02d}"


class LecteurAudio(BoxLayout):
    """Lecteur compact (onglet Média, bandeaux). Le son est joué par le lecteur global (service Android)."""

    def __init__(self, chemin=None, liste=None, index=0, lire=False, **kw):
        kw.setdefault("orientation", "horizontal")
        kw.setdefault("size_hint_y", None)
        kw.setdefault("height", dp(56))
        kw.setdefault("spacing", dp(8))
        super().__init__(**kw)
        if chemin and (LECTEUR.chemin != str(chemin) or (liste and LECTEUR.liste != [str(c) for c in liste])):
            LECTEUR.charger(liste or [chemin], index, lire)
        elif lire and not LECTEUR.en_lecture:
            LECTEUR.lire()
        self._glisse, self._ic = False, None
        self.bouton = BoutonIcone("lecture", lambda *_: LECTEUR.basculer(), T.ACCENT, size_hint=(None, None),
                                  size=(dp(48), dp(48)), pos_hint={"center_y": 0.5})
        self.add_widget(self.bouton)
        centre = BoxLayout(orientation="vertical")
        self.curseur = Slider(min=0, max=1, value=0, size_hint_y=0.6)
        self.curseur.bind(on_touch_down=self._debut, on_touch_up=self._fin)
        self.lbl = Label(text="0:00 / 0:00", font_size="11sp", color=T.MUTED, size_hint_y=0.4)
        centre.add_widget(self.curseur)
        centre.add_widget(self.lbl)
        self.add_widget(centre)
        self.b_boucle = BoutonIcone("boucle", lambda *_: LECTEUR.cycler_mode(), T.MUTED, size_hint=(None, None),
                                    size=(dp(40), dp(40)), pos_hint={"center_y": 0.5})
        self.add_widget(self.b_boucle)
        LECTEUR.ecouter(self._maj)
        self._horloge = Clock.schedule_interval(self._maj, 0.25)
        self._maj()

    def _debut(self, w, touch):
        if w.collide_point(*touch.pos):
            self._glisse = True

    def _fin(self, w, touch):
        if self._glisse:
            self._glisse = False
            LECTEUR.aller_a(self.curseur.value * (LECTEUR.duree() or 0))

    def _maj(self, *_):
        d, p = LECTEUR.duree(), LECTEUR.position()
        if not self._glisse and d:
            self.curseur.value = min(1, p / d)
        self.lbl.text = LECTEUR.erreur or f"{_mmss(p)} / {_mmss(d)}"
        ic = "pause" if LECTEUR.en_lecture else "lecture"
        if ic != self._ic:
            self._ic = ic
            self.bouton.remplacer_icone(ic)
        self.b_boucle.opacity = 1 if LECTEUR.mode != "aucune" else 0.45

    def arreter(self):
        """Détache l'affichage ; la musique, elle, continue (✕ du bandeau ou de la notification pour l'arrêter)."""
        LECTEUR.retirer(self._maj)
        try:
            self._horloge.cancel()
        except Exception:
            pass


class MiniLecteur(BoxLayout):
    """Bandeau au-dessus du menu : visible tant qu'un morceau est chargé, sur tous les onglets."""

    def __init__(self, **kw):
        super().__init__(orientation="horizontal", size_hint_y=None, height=0, padding=[dp(8), dp(4)],
                         spacing=dp(4), opacity=0, **kw)
        surface(self, T.CARD[:3] + (0.95,), rayon=16)

        def bi(nom, action, coul=None, taille=38):
            b = BoutonIcone(nom, lambda *_: action(), coul or T.TEXT, size_hint=(None, None),
                            size=(dp(taille), dp(taille)), pos_hint={"center_y": 0.5})
            self.add_widget(b)
            return b
        self.titre = Label(text="", font_size="12.5sp", color=T.TEXT, halign="left", valign="middle", shorten=True,
                           shorten_from="center")
        self.titre.bind(size=lambda w, s: setattr(w, "text_size", s))
        self._ic = None
        self.b_prec = bi("precedent", LECTEUR.precedent)
        self.bouton = bi("lecture", LECTEUR.basculer, T.ACCENT)
        self.b_suiv = bi("suivant", LECTEUR.suivant)
        self.add_widget(self.titre)
        self.b_boucle = bi("boucle", LECTEUR.cycler_mode, T.MUTED, 34)
        bi("fermer", LECTEUR.arreter, T.MUTED, 34)
        LECTEUR.ecouter(self._maj)
        Clock.schedule_interval(self._maj, 0.5)

    def on_touch_down(self, touch):
        if self.height > 0 and self.titre.collide_point(*touch.pos):
            if LECTEUR.chemin:
                ouvrir_apercu(LECTEUR.chemin)
            return True
        return super().on_touch_down(touch)

    def _maj(self, *_):
        visible = LECTEUR.actif
        self.height, self.opacity, self.disabled = (dp(54), 1, False) if visible else (0, 0, True)
        if not visible:
            return
        n = LECTEUR.total
        self.titre.text = LECTEUR.titre + (f"   [{LECTEUR.index + 1}/{n}]" if n > 1 else "")
        ic = "pause" if LECTEUR.en_lecture else "lecture"
        if ic != self._ic:
            self._ic = ic
            self.bouton.remplacer_icone(ic)
        for b in (self.b_prec, self.b_suiv):
            b.opacity = 1 if n > 1 else 0.4
        self.b_boucle.opacity = 1 if LECTEUR.mode != "aucune" else 0.45


class _RangeeFile(ButtonBehavior, BoxLayout):
    def __init__(self, rang, titre, courant, action, **kw):
        super().__init__(size_hint_y=None, height=dp(38), padding=[dp(10), 0], spacing=dp(8), **kw)
        if courant:
            surface(self, T.PRIMAIRE[:3] + (0.35,), rayon=10, contour=False)
        self.add_widget(Label(text=f"{rang}", font_size="11sp", color=T.MUTED, size_hint_x=None, width=dp(26)))
        lbl = Label(text=titre, font_size="12.5sp", color=T.TEXT if courant else T.MUTED, halign="left",
                    valign="middle", shorten=True, shorten_from="center", bold=courant)
        lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.add_widget(lbl)
        self.bind(on_release=lambda *_: action())


class _BoutonRond(ButtonBehavior, Widget):
    """Bouton rond avec icône (précédent / lecture / suivant du lecteur)."""

    def __init__(self, icone_nom, action, diametre=52, fond=(1, 1, 1, 0.16), couleur=(1, 1, 1, 1), **kw):
        kw.setdefault("size_hint", (None, None))
        kw["size"] = (dp(diametre), dp(diametre))
        super().__init__(**kw)
        with self.canvas.before:
            self._c = Color(*fond)
            self._r = RoundedRectangle(radius=[dp(diametre / 2)])
        self._couleur = couleur
        self.ic = Icone(icone_nom, couleur, int(diametre * 0.42))
        self.add_widget(self.ic)
        self.bind(pos=self._m, size=self._m)
        self.bind(on_release=lambda *_: action())

    def _m(self, *_):
        self._r.pos, self._r.size = self.pos, self.size
        self.ic.pos, self.ic.size = self.pos, self.size

    def remplacer_icone(self, nom):
        self.ic._r.texture = icone(nom)

    def teinte(self, couleur):
        self.ic.teinte.rgba = couleur


FOND_AUDIO = (0.0, 0.17, 0.15, 1)
BLEU = (0.20, 0.52, 1.0, 1)


class ApercuAudio(_Plein):
    """Lecteur plein écran inspiré de SHAREit : pochette, favori, file d'attente, progression,
    boucle / précédent / lecture / suivant / aléatoire, et menu ⋮ (envoyer, minuterie, détails)."""

    def __init__(self, chemin, liste=None, index=0, lire=False, **kw):
        super().__init__(Path(chemin).name, **kw)
        if LECTEUR.chemin != str(chemin) or (liste and LECTEUR.liste != [str(c) for c in liste]):
            LECTEUR.charger(liste or [chemin], index, lire)
        elif lire and not LECTEUR.en_lecture:
            LECTEUR.lire()
        self.background_color = FOND_AUDIO
        # barre du haut à la SHAREit : ⌄  titre  ⋮
        self.racine.remove_widget(self.racine.children[-1])
        haut = BoxLayout(size_hint_y=None, height=dp(56), padding=[dp(6), dp(6)])
        haut.add_widget(BoutonIcone("chevron_bas", lambda *_: self.fermer(), (1, 1, 1, 1), size=(dp(44), dp(44)),
                                    pos_hint={"center_y": 0.5}))
        titres = BoxLayout(orientation="vertical")
        self.lbl_titre = Label(text="", font_size="17sp", bold=True, color=(1, 1, 1, 1), shorten=True,
                               shorten_from="right", halign="center", valign="bottom")
        self.lbl_dossier = Label(text="", font_size="12sp", color=(1, 1, 1, 0.55), halign="center", valign="top")
        for l in (self.lbl_titre, self.lbl_dossier):
            l.bind(size=lambda w, s: setattr(w, "text_size", s))
            titres.add_widget(l)
        haut.add_widget(titres)
        haut.add_widget(BoutonIcone("points", lambda *_: self._menu(), (1, 1, 1, 1), size=(dp(44), dp(44)),
                                    pos_hint={"center_y": 0.5}))
        self.racine.add_widget(haut, index=len(self.racine.children))
        self.barre.size_hint_y, self.barre.height = None, 0

        centre = BoxLayout(orientation="vertical", padding=[dp(14), dp(4), dp(14), dp(8)], spacing=dp(6))
        pochette = Widget()
        with pochette.canvas:
            Color(0.0, 0.40, 0.36, 1)
            self._pochette = RoundedRectangle(radius=[dp(4)])
        pochette.add_widget(Icone("musique", (1, 1, 1, 0.35), 96))
        self._pochette_w = pochette

        def maj_pochette(w, *_):
            c = min(w.width, w.height)
            self._pochette.size = (c, c)
            self._pochette.pos = (w.x + (w.width - c) / 2, w.y + (w.height - c) / 2)
            for e in w.children:
                e.size = (c, c)
                e.pos = self._pochette.pos
        pochette.bind(pos=maj_pochette, size=maj_pochette)
        centre.add_widget(pochette)

        icones = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        icones.add_widget(Widget())
        self.b_fav = _BoutonRond("coeur", self._favori, 44, fond=(0, 0, 0, 0))
        icones.add_widget(self.b_fav)
        icones.add_widget(Widget())
        icones.add_widget(_BoutonRond("dossier_plus", self._enregistrer_liste, 44, fond=(0, 0, 0, 0)))
        icones.add_widget(Widget())
        icones.add_widget(_BoutonRond("file", self._ouvrir_file, 44, fond=(0, 0, 0, 0)))
        icones.add_widget(Widget())
        centre.add_widget(icones)

        prog = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(6))
        self.lbl_t1 = Label(text="00:00", font_size="11.5sp", color=(1, 1, 1, 0.9), size_hint_x=None, width=dp(42))
        self.lbl_t2 = Label(text="00:00", font_size="11.5sp", color=(1, 1, 1, 0.9), size_hint_x=None, width=dp(42))
        self.curseur = Slider(min=0, max=1, value=0)
        self.curseur.bind(on_touch_down=self._debut, on_touch_up=self._fin)
        prog.add_widget(self.lbl_t1)
        prog.add_widget(self.curseur)
        prog.add_widget(self.lbl_t2)
        centre.add_widget(prog)

        ctrl = BoxLayout(size_hint_y=None, height=dp(88), spacing=dp(10), padding=[dp(4), 0])
        self.b_boucle = _BoutonRond("boucle", LECTEUR.cycler_mode, 46, fond=(0, 0, 0, 0))
        self.b_prec = _BoutonRond("precedent", LECTEUR.precedent, 52, pos_hint={"center_y": 0.5})
        self.bouton = _BoutonRond("lecture", LECTEUR.basculer, 76, fond=(1, 1, 1, 1), couleur=BLEU)
        self.b_suiv = _BoutonRond("suivant", LECTEUR.suivant, 52)
        self.b_alea = _BoutonRond("aleatoire", LECTEUR.basculer_aleatoire, 46, fond=(0, 0, 0, 0))
        for b in (self.b_boucle, self.b_prec, self.bouton, self.b_suiv, self.b_alea):
            b.pos_hint = {"center_y": 0.5}
        ctrl.add_widget(self.b_boucle)
        ctrl.add_widget(Widget())
        ctrl.add_widget(self.b_prec)
        ctrl.add_widget(self.bouton)
        ctrl.add_widget(self.b_suiv)
        ctrl.add_widget(Widget())
        ctrl.add_widget(self.b_alea)
        centre.add_widget(ctrl)
        self.zone.add_widget(centre)
        self.info.height, self.info.size_hint_y = 0, None
        self._glisse, self._ic, self._etat_icones = False, None, None
        LECTEUR.ecouter(self._maj)
        self._horloge = Clock.schedule_interval(self._maj, 0.25)
        self._maj()

    def _debut(self, w, touch):
        if w.collide_point(*touch.pos):
            self._glisse = True

    def _fin(self, w, touch):
        if self._glisse:
            self._glisse = False
            LECTEUR.aller_a(self.curseur.value * (LECTEUR.duree() or 0))

    def _maj(self, *_):
        d, p = LECTEUR.duree(), LECTEUR.position()
        if not self._glisse and d:
            self.curseur.value = min(1, p / d)
        self.lbl_t1.text, self.lbl_t2.text = _mmss(p), _mmss(d)
        self.lbl_titre.text = LECTEUR.titre or "Aucun morceau"
        self.lbl_dossier.text = LECTEUR.erreur or (Path(LECTEUR.chemin).parent.name if LECTEUR.chemin else "")
        etat = (LECTEUR.en_lecture, LECTEUR.mode, LECTEUR.aleatoire, LECTEUR.chemin, LECTEUR.total)
        if etat == self._etat_icones:
            return
        self._etat_icones = etat
        self.bouton.remplacer_icone("pause" if LECTEUR.en_lecture else "lecture")
        self.b_boucle.remplacer_icone("boucle1" if LECTEUR.mode == "une" else "boucle")
        self.b_boucle.opacity = 1 if LECTEUR.mode != "aucune" else 0.6
        self.b_alea.opacity = 1 if LECTEUR.aleatoire else 0.6
        self.b_boucle.ic.opacity = self.b_alea.ic.opacity = 1
        self._teinte(self.b_boucle, BLEU if LECTEUR.mode != "aucune" else (1, 1, 1, 0.85))
        self._teinte(self.b_alea, BLEU if LECTEUR.aleatoire else (1, 1, 1, 0.85))
        fav = bool(LECTEUR.chemin) and favoris.est_favori(LECTEUR.chemin)
        self.b_fav.remplacer_icone("coeur_plein" if fav else "coeur")
        self._teinte(self.b_fav, (1.0, 0.35, 0.45, 1) if fav else (1, 1, 1, 0.85))
        for b in (self.b_prec, self.b_suiv):
            b.opacity = 1 if LECTEUR.total > 1 else 0.4

    @staticmethod
    def _teinte(bouton, couleur):
        bouton.teinte(couleur)

    # ---- actions
    def _favori(self):
        if LECTEUR.chemin:
            favoris.basculer_favori(LECTEUR.chemin)
            self._etat_icones = None
            self._maj()

    def _enregistrer_liste(self):
        liste = LECTEUR.liste
        if liste:
            nom = favoris.enregistrer_liste("", liste)
            self._petit_message(f"File enregistrée : « {nom} »")

    def _petit_message(self, texte):
        box = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        box.add_widget(Texte(text=texte, halign="center"))
        pop = Popup(title="", content=box, size_hint=(0.85, None), height=dp(150))
        b = BoutonPro(text="OK", variante="primaire", height=dp(42), size_hint_y=None)
        b.bind(on_release=lambda *_: pop.dismiss())
        box.add_widget(b)
        pop.open()

    def _ouvrir_file(self):
        box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        sv = ScrollView(do_scroll_x=False, bar_width=dp(3))
        lst = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
        lst.bind(minimum_height=lst.setter("height"))
        pop = Popup(title=f"File d'attente ({LECTEUR.total})", content=box, size_hint=(0.94, 0.75))
        for i, c in enumerate(LECTEUR.liste[:200]):
            lst.add_widget(_RangeeFile(i + 1, Path(c).stem, i == LECTEUR.index,
                                       lambda i=i: (LECTEUR.charger(LECTEUR.liste, i), pop.dismiss())))
        sv.add_widget(lst)
        box.add_widget(sv)
        rang = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        b1 = BoutonPro(text="Vider la file", variante="doux")
        b1.bind(on_release=lambda *_: (LECTEUR.vider_file(), pop.dismiss()))
        b2 = BoutonPro(text="Fermer")
        b2.bind(on_release=lambda *_: pop.dismiss())
        rang.add_widget(b1)
        rang.add_widget(b2)
        box.add_widget(rang)
        pop.open()

    def _menu(self):
        box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(6))
        pop = Popup(title="", content=box, size_hint=(0.86, None), height=dp(330))

        def entree(texte, icone_nom, action):
            b = BoutonPro(text=texte, icone_nom=icone_nom, height=dp(46))
            b.bind(on_release=lambda *_: (pop.dismiss(), action()))
            box.add_widget(b)
        entree("Envoyer", "envoyer", self._envoyer)
        restant = LECTEUR.arret_dans
        entree("Minuterie de mise en sommeil" + (f"  ({restant // 60 + 1} min)" if restant else ""), "horloge",
               self._minuterie)
        entree("Détails du morceau", "info", self._details)
        entree("Enregistrer la file en liste de lecture", "dossier_plus", self._enregistrer_liste)
        entree("Vider la file d'attente", "corbeille", LECTEUR.vider_file)
        pop.open()

    def _envoyer(self):
        try:
            import partage_android
            ok, msg = partage_android.partager([LECTEUR.chemin])
        except Exception as e:
            ok, msg = False, str(e)
        if not ok:
            self._petit_message(msg)

    def _minuterie(self):
        box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(6))
        pop = Popup(title="Minuterie de mise en sommeil", content=box, size_hint=(0.86, None), height=dp(400))
        for minutes in (15, 30, 45, 60, 90):
            b = BoutonPro(text=f"Arrêter dans {minutes} min", height=dp(44))
            b.bind(on_release=lambda *_, m=minutes: (LECTEUR.regler_minuterie(m), pop.dismiss()))
            box.add_widget(b)
        b = BoutonPro(text="Désactiver la minuterie", variante="doux", height=dp(44))
        b.bind(on_release=lambda *_: (LECTEUR.regler_minuterie(0), pop.dismiss()))
        box.add_widget(b)
        pop.open()

    def _details(self):
        c = LECTEUR.chemin
        if not c or not os.path.isfile(c):
            return
        taille, d = os.path.getsize(c), LECTEUR.duree()
        lignes = [f"Titre : {Path(c).stem}", f"Format : {FF.extension(c).upper()}", f"Taille : {FF.taille_lisible(taille)}",
                  f"Durée : {_mmss(d)}"]
        if d:
            lignes.append(f"Débit moyen : {int(taille * 8 / d / 1000)} kbit/s")
        lignes += [f"Dossier : {Path(c).parent}", f"Modifié le : {time.strftime('%d/%m/%Y %H:%M', time.localtime(os.path.getmtime(c)))}"]
        self._petit_message("\n".join(lignes))

    def fermer(self):
        LECTEUR.retirer(self._maj)
        try:
            self._horloge.cancel()
        except Exception:
            pass
        super().fermer()           # la musique continue : bandeau et notification restent


# ============================================================================ vidéo
class ApercuVideo(_Plein):
    """Ouvre le lecteur vidéo plein écran d'Android (activité VideoActivity), puis se referme tout seul.

    Si ce lecteur n'est pas disponible, la vidéo s'ouvre avec le lecteur du téléphone."""

    def __init__(self, chemin, liste=None, index=0, **kw):
        super().__init__(Path(chemin).name, **kw)
        self.chemin = str(chemin)
        self.liste = [str(c) for c in liste] if liste else [self.chemin]
        self.index = max(0, min(int(index), len(self.liste) - 1))
        self.barre.size_hint_y, self.barre.height = None, 0
        self.info.text = f"{FF.extension(chemin).upper()}  •  {FF.taille_lisible(os.path.getsize(chemin))}"
        self.zone.add_widget(Texte(text="Ouverture de la vidéo…", color=T.MUTED, halign="center"))
        Clock.schedule_once(self._lancer, 0.1)

    def _lancer(self, *_):
        try:
            from jnius import autoclass  # type: ignore
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            intent = autoclass("android.content.Intent")()
            intent.setClassName(act.getPackageName(), "org.korastudio.VideoActivity")
            import json
            intent.putExtra("chemin", self.chemin)
            intent.putExtra("liste", json.dumps(self.liste))
            intent.putExtra("index", int(self.index))
            intent.putExtra("boucle", False)
            act.startActivity(intent)
            Clock.schedule_once(lambda *_: self.dismiss(), 0.4)       # on revient ici en quittant la vidéo
            return
        except Exception as e:
            print("Lecteur vidéo interne indisponible :", e)     # normal dans Pydroid
        self._repli()
        self._externe()

    def _repli(self):
        self.zone.clear_widgets()
        centre = BoxLayout(orientation="vertical", padding=dp(24), spacing=dp(14))
        centre.add_widget(Widget())
        centre.add_widget(Icone("video", T.ACCENT, 84, size_hint_y=None, height=dp(110)))
        centre.add_widget(Texte(text="La lecture se fait avec le lecteur de votre téléphone.",
                                halign="center", color=T.MUTED))
        b = BoutonPro(text="Lire la vidéo", variante="primaire", size_hint_y=None, height=dp(46))
        b.bind(on_release=lambda *_: self._externe())
        centre.add_widget(b)
        centre.add_widget(Widget())
        self.zone.add_widget(centre)

    def _externe(self):
        try:
            import partage_android
            ok, msg = partage_android.ouvrir_externe(self.chemin)
        except Exception as e:
            ok, msg = False, str(e)
        self.info.text = msg


# ============================================================================ document
def _rendre_pdf_android(chemin, page, largeur=1100):
    """Page d'un PDF rendue par Android (PdfRenderer). Retourne (image PIL, nb_pages) ou lève une erreur."""
    from jnius import autoclass  # type: ignore
    File = autoclass("java.io.File")
    PFD = autoclass("android.os.ParcelFileDescriptor")
    PdfRenderer = autoclass("android.graphics.pdf.PdfRenderer")
    Bitmap = autoclass("android.graphics.Bitmap")
    Config = autoclass("android.graphics.Bitmap$Config")
    Format = autoclass("android.graphics.Bitmap$CompressFormat")
    Flux = autoclass("java.io.ByteArrayOutputStream")
    pfd = PFD.open(File(str(chemin)), 268435456)             # MODE_READ_ONLY
    rend = PdfRenderer(pfd)
    try:
        n = int(rend.getPageCount())
        p = rend.openPage(max(0, min(page, n - 1)))
        h = int(largeur * p.getHeight() / max(p.getWidth(), 1))
        bmp = Bitmap.createBitmap(largeur, h, Config.ARGB_8888)
        # eraseColor(-1) est pris par pyjnius pour eraseColor(long) : « Invalid ID: 63 »
        autoclass("android.graphics.Canvas")(bmp).drawARGB(255, 255, 255, 255)
        p.render(bmp, None, None, 1)                          # RENDER_MODE_FOR_DISPLAY
        p.close()
        flux = Flux()
        bmp.compress(Format.PNG, 100, flux)
        bmp.recycle()
        brut = flux.toByteArray()
        try:
            donnees = bytes(bytearray(brut))
        except Exception:                                      # octets Java signés (-128..127)
            donnees = bytes((b & 0xFF) for b in brut)
        return Image.open(BytesIO(donnees)).convert("RGB"), n
    finally:
        rend.close()
        pfd.close()


_POLICE_MONO = Path(__file__).parent / "assets" / "fonts" / "DejaVuSansMono.ttf"


class ApercuDocument(StylesDocument, OutilsDocument, _Plein):
    """Lecteur de documents : texte, code (police fixe + numéros de ligne), HTML (texte ou code), XML / JSON mis en
    forme, tableaux CSV, archives, PDF (page par page), Word / Excel / PowerPoint / OpenDocument / EPUB (texte)."""

    TOUCHER_MASQUE = True

    def _peut_masquer(self):
        return bool(self.r) and self.r["genre"] != "binaire"

    LIGNES = 150
    FONDS = (((0.02, 0.015, 0.04, 1), (0.95, 0.94, 0.98, 1)),     # sombre
             ((0.97, 0.92, 0.78, 1), (0.10, 0.09, 0.07, 1)),      # sépia
             ((1, 1, 1, 1), (0.08, 0.08, 0.10, 1)))               # blanc
    fond = 0

    def __init__(self, chemin, **kw):
        super().__init__(Path(chemin).name, **kw)
        self.chemin, self.page, self.nb, self.taille_police = str(chemin), 0, 1, 12.5
        self.r, self.html_code, self.sv = None, False, None
        self.info.text = "Chargement…"
        self._installer_outils()
        threading.Thread(target=self._lire, daemon=True).start()

    def _lire(self):
        import outils_fichiers as O
        r = O.lire_pour_affichage(self.chemin)
        Clock.schedule_once(lambda *_: self._montrer(r))

    def _montrer(self, r):
        self.r = r
        genre = r["genre"]
        if genre == "pdf":
            return self._mode_pdf()
        if genre == "binaire":
            return self._repli(r["info"] or "Ce format ne peut pas être affiché ici.")
        if genre == "html":
            import re
            import html as _h
            t = re.sub(r"(?is)<(script|style).*?</\1>", "", r["texte"])
            t = re.sub(r"(?i)<br\s*/?>|</(p|div|h[1-6]|li|tr)>", "\n", t)
            t = _h.unescape(re.sub(r"<[^>]+>", "", t))
            r["texte_lisible"] = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", t)).strip()
        self._lignes = (r["texte"] or "").split("\n")
        self._construire_barre_texte()
        self._afficher_page()

    # ---- texte
    def _construire_barre_texte(self):
        self.barre.clear_widgets()
        self.bouton("A−", lambda: self._police(-1.5))
        self.bouton("A+", lambda: self._police(1.5))
        self.bouton("Fond", self._changer_fond)
        if self.r["genre"] == "html":
            self.b_html = self.bouton("Voir le code", self._basculer_html)
        if len(self._lignes) > self.LIGNES and not (self.r["genre"] == "html" and not self.html_code):
            self.bouton("Précédent", lambda: self._tourner(-1))
            self.bouton("Suivant", lambda: self._tourner(1))
        self.bouton("Ouvrir ailleurs", self._externe)

    def _police(self, delta):
        self.taille_police = max(8, min(24, self.taille_police + delta))
        self._afficher_page()

    def _basculer_html(self):
        self.html_code = not self.html_code
        self.page = 0
        self._construire_barre_texte()
        self._afficher_page()

    def _tourner(self, delta):
        nb = max(1, -(-len(self._lignes) // self.LIGNES))
        self.page = max(0, min(nb - 1, self.page + delta))
        self._afficher_page()

    def _afficher_page(self):
        if self._afficher_style():
            return
        r, genre = self.r, self.r["genre"]
        lisible = genre == "html" and not self.html_code
        police = str(_POLICE_MONO) if genre != "texte" and not lisible and _POLICE_MONO.exists() else None
        lignes = r["texte_lisible"].split("\n") if lisible else self._lignes
        nb = max(1, -(-len(lignes) // self.LIGNES))
        self.page = min(self.page, nb - 1)
        morceau = lignes[self.page * self.LIGNES:(self.page + 1) * self.LIGNES]
        self.zone.clear_widgets()
        fond, encre = self.FONDS[self.fond]
        sv = ScrollView(do_scroll_x=False, bar_width=dp(4), pos_hint={"x": 0, "y": 0})
        kw = {"font_name": police} if police else {}
        corps = Label(text="\n".join(morceau), font_size=f"{self.taille_police}sp", color=encre, halign="left",
                      valign="top", size_hint=(1, None), padding=(dp(12), dp(10)), **kw)
        with sv.canvas.before:
            Color(*fond)
            rect = Rectangle()
        sv.bind(pos=lambda w, v: setattr(rect, "pos", v), size=lambda w, v: setattr(rect, "size", v))
        corps.bind(width=lambda w, v: setattr(w, "text_size", (v - dp(24), None)),
                   texture_size=lambda w, v: setattr(w, "height", v[1]))
        sv.add_widget(corps)
        self.zone.add_widget(sv)
        self.sv = sv
        taille = os.path.getsize(self.chemin) if os.path.exists(self.chemin) else 0
        self.info.text = (f"{FF.extension(self.chemin).upper() or 'Texte'}  •  {FF.taille_lisible(taille)}  •  "
                          f"page {self.page + 1}/{nb}")
        self.position.value = 100 * self.page / nb

    def _changer_fond(self):
        self.fond = (self.fond + 1) % len(self.FONDS)
        self._afficher_page()

    # ---- PDF
    def _mode_pdf(self):
        return self._pdf_continu()
        self.zone.clear_widgets()
        self.vue = KImage(allow_stretch=True, keep_ratio=True, size_hint=(None, None))
        self.vue.fit_mode = "contain"
        self.scatter = Scatter(do_rotation=False, scale_min=0.5, scale_max=8, size_hint=(None, None))
        self.scatter.add_widget(self.vue)
        self.zone.add_widget(self.scatter)
        self.zone.bind(size=self._ajuster_pdf, pos=self._ajuster_pdf)
        self.barre.clear_widgets()
        self.bouton("Précédente", lambda: self._aller(-1))
        self.bouton("Suivante", lambda: self._aller(1))
        self.bouton("Ouvrir ailleurs", self._externe)
        self._aller(0)

    def _aller(self, delta):
        self.page = max(0, min(self.nb - 1, self.page + delta))

        def tache():
            try:
                im, n = _rendre_pdf_android(self.chemin, self.page)
                Clock.schedule_once(lambda *_: self._montrer_pdf(im, n))
            except Exception as e:
                raison = str(e)[:140]
                Clock.schedule_once(lambda *_: self._repli(
                    f"Aperçu PDF impossible ici ({raison}). Ouvrez-le avec une autre application."))
        threading.Thread(target=tache, daemon=True).start()

    def _ajuster_pdf(self, *_):
        self.scatter.scale = 1
        self.scatter.size = self.zone.size
        self.scatter.pos = self.zone.pos
        self.vue.size = self.zone.size
        self.vue.pos = (0, 0)

    def _montrer_pdf(self, im, n):
        self.nb = n
        self.vue.texture = _texture(im)
        self._ajuster_pdf()
        self.info.text = f"PDF  •  page {self.page + 1} / {n}"
        self.position.value = 100 * self.page / max(n - 1, 1)

    # ---- repli
    def _repli(self, message):
        self.zone.clear_widgets()
        self.zone.add_widget(Texte(text=message, halign="center", color=T.MUTED, pos_hint={"x": 0, "y": 0}))
        self.barre.clear_widgets()
        self.bouton("Ouvrir avec une application", self._externe, variante="primaire")
        self.info.text = ""

    def _externe(self):
        try:
            import partage_android
            ok, msg = partage_android.ouvrir_externe(self.chemin)
        except Exception as e:
            ok, msg = False, str(e)
        self.info.text = msg


# ============================================================================ point d'entrée
def ouvrir_apercu(chemin, on_modifie=None, liste=None, index=0, lire=False, on_supprime=None):
    """Ouvre l'aperçu adapté au type de fichier. Retourne la fenêtre (ou None si fichier introuvable)."""
    if not chemin or not os.path.isfile(str(chemin)):
        return None
    type_ = FF.type_de(chemin) or ("image" if FF.affichable_par_pil(chemin) else "document")
    fenetre = {"image": lambda: ApercuImage(chemin, on_modifie, liste, index, on_supprime), "audio": lambda: ApercuAudio(chemin, liste, index, lire),
               "video": lambda: ApercuVideo(chemin, liste, index), "document": lambda: ApercuDocument(chemin)}[type_]()
    fenetre.open()
    return fenetre
