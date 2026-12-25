"""Aperçu plein écran de KoraStudio : photo (zoom, rotation, recadrage), audio (lecteur), vidéo, document.

Point d'entrée : ouvrir_apercu(chemin, on_modifie=None). Rien n'est modifié sans « Enregistrer » ; l'original
n'est jamais écrasé (une copie « _modifie » est créée).
"""
import gc
import os
import threading
from io import BytesIO
from pathlib import Path

from PIL import Image
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.core.window import Window
from kivy.graphics import Color, Line, Rectangle
from kivy.graphics.transformation import Matrix
from kivy.metrics import dp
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
from ui_pro import BoutonIcone, BoutonPro, Icone, T, Texte, surface

MAX_AFFICHAGE = 2200


def _texture(im):
    """Texture Kivy d'une image PIL (JPEG si pas de transparence : bien plus rapide)."""
    tampon = BytesIO()
    if im.mode in ("RGBA", "LA", "P"):
        im.convert("RGBA").save(tampon, "PNG", compress_level=1)
        return CoreImage(BytesIO(tampon.getvalue()), ext="png").texture
    im.convert("RGB").save(tampon, "JPEG", quality=92)
    return CoreImage(BytesIO(tampon.getvalue()), ext="jpg").texture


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
        haut = BoxLayout(size_hint_y=None, height=dp(54), padding=[dp(10), dp(6)], spacing=dp(8))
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

    def fermer(self):
        self.dismiss()

    def bouton(self, texte, action, icone=None, variante=None, **kw):
        b = BoutonPro(text=texte, icone_nom=icone, variante=variante, height=dp(46), font_size="11.5sp", **kw)
        b.bind(on_release=lambda *_: action())
        self.barre.add_widget(b)
        return b


# ============================================================================ photo
class ApercuImage(_Plein):
    def __init__(self, chemin, on_modifie=None, **kw):
        super().__init__(Path(chemin).name, **kw)
        self.chemin, self.on_modifie = str(chemin), on_modifie
        self.complet = self.affiche = None
        self.modifie = False
        self._mode_rognage = False
        self._anim = FF.extension(chemin) in ("gif", "apng")
        self.cadre = StencilView()
        self.zone.add_widget(self.cadre)
        self.scatter = Scatter(do_rotation=False, scale_min=0.4, scale_max=12, auto_bring_to_front=False,
                               size_hint=(None, None))
        self.image = KImage(size_hint=(None, None), allow_stretch=True, keep_ratio=True)
        self.image.fit_mode = "contain"          # Kivy >= 2.2 ; les anciennes versions utilisent allow_stretch
        self.scatter.add_widget(self.image)
        self.cadre.add_widget(self.scatter)
        self.rognage = _Rognage(size_hint=(1, 1))
        self.zone.add_widget(self.rognage)
        self.rognage.opacity = 0
        self.rognage.disabled = True
        self.cadre.bind(size=self._ajuster, pos=self._ajuster)
        self._construire_barre()
        self.info.text = "Chargement…"
        threading.Thread(target=self._charger, daemon=True).start()

    # ---- barre
    def _construire_barre(self):
        self.barre.clear_widgets()
        if self._mode_rognage:
            self.bouton("Annuler", self._fin_rognage)
            self.bouton("Appliquer", lambda: self._fin_rognage(True), variante="primaire")
            return
        self.bouton("−", lambda: self._zoom(1 / 1.4))
        self.bouton("+", lambda: self._zoom(1.4))
        self.bouton("Tourner", self._tourner)
        self.bouton("Rogner", self._debut_rognage)
        if self.modifie:
            self.bouton("Enregistrer", self._enregistrer, variante="primaire")

    # ---- chargement
    def _charger(self):
        ext = FF.extension(self.chemin)
        try:
            if ext in ("svg", "svgz"):
                Clock.schedule_once(lambda *_: self._afficher_svg())
                return
            if self._anim:
                Clock.schedule_once(lambda *_: self._afficher_anime())
                return
            import moteur_korastudio as M
            im, _etat = M.charger_ou_reparer_image(self.chemin, True)
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGBA" if "transparency" in im.info else "RGB")
            if max(im.size) > 4096:              # évite de saturer la mémoire avec les très grandes photos
                im.thumbnail((4096, 4096))
            Clock.schedule_once(lambda *_: self._poser(im))
        except Exception as e:
            message = f"Aperçu impossible : {e}"
            Clock.schedule_once(lambda *_: setattr(self.info, "text", message))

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

    def on_touch_down(self, touch):
        if touch.is_double_tap and self.cadre.collide_point(*touch.pos) and not self._mode_rognage:
            if self.scatter.scale > 1.2:
                self._ajuster()
            else:
                self.scatter.apply_transform(Matrix().scale(2.5, 2.5, 2.5), anchor=self.scatter.to_local(*touch.pos))
            return True
        return super().on_touch_down(touch)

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
        gc.collect()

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
class MoteurSon:
    """Lecture audio : MediaPlayer d'Android si disponible, sinon le lecteur de Kivy."""

    def __init__(self, chemin):
        self.chemin, self.mp, self.son, self.en_lecture, self._pos_pause = str(chemin), None, None, False, 0.0
        self.erreur = ""
        try:
            from jnius import autoclass  # type: ignore
            MP = autoclass("android.media.MediaPlayer")
            self.mp = MP()
            self.mp.setDataSource(self.chemin)
            self.mp.prepare()
            try:                                  # garde le processeur éveillé écran éteint (permission WAKE_LOCK)
                from jnius import autoclass as _ac  # type: ignore
                self.mp.setWakeMode(_ac("org.kivy.android.PythonActivity").mActivity, 1)
            except Exception:
                pass
        except Exception:
            self.mp = None
            try:
                from kivy.core.audio import SoundLoader
                self.son = SoundLoader.load(self.chemin)
            except Exception:
                self.son = None
        if not self.mp and not self.son:
            self.erreur = "Ce format audio n'est pas lisible ici."

    def duree(self):
        try:
            if self.mp:
                return self.mp.getDuration() / 1000.0
            return float(self.son.length) if self.son else 0.0
        except Exception:
            return 0.0

    def position(self):
        try:
            if self.mp:
                return self.mp.getCurrentPosition() / 1000.0
            if self.son:
                return float(self.son.get_pos()) if self.en_lecture else self._pos_pause
        except Exception:
            pass
        return 0.0

    def lire(self):
        if self.mp:
            self.mp.start()
        elif self.son:
            self.son.play()
            if self._pos_pause:
                self.son.seek(self._pos_pause)
        self.en_lecture = True

    def pause(self):
        if self.mp:
            self.mp.pause()
        elif self.son:
            self._pos_pause = self.position()
            self.son.stop()
        self.en_lecture = False

    def aller_a(self, sec):
        try:
            if self.mp:
                self.mp.seekTo(int(sec * 1000))
            elif self.son:
                self._pos_pause = sec
                if self.en_lecture:
                    self.son.seek(sec)
        except Exception:
            pass

    def fini(self):
        d = self.duree()
        try:
            if self.mp:
                return not self.mp.isPlaying() and self.en_lecture and d and self.position() >= d - 0.3
            return bool(self.son) and self.en_lecture and self.son.state == "stop"
        except Exception:
            return False

    def liberer(self):
        try:
            if self.mp:
                self.mp.stop()
                self.mp.release()
            elif self.son:
                self.son.stop()
                self.son.unload()
        except Exception:
            pass
        self.mp = self.son = None
        self.en_lecture = False


# --- un seul morceau à la fois, géré globalement : il continue quand on ferme l'aperçu ou qu'on change d'écran
_ACTIF = {"moteur": None, "chemin": None, "ecouteurs": []}


def moteur_pour(chemin):
    a, chemin = _ACTIF, str(chemin)
    if a["moteur"] is not None and a["chemin"] == chemin and not a["moteur"].erreur:
        return a["moteur"]
    arreter_audio(notifier=False)
    a["moteur"], a["chemin"] = MoteurSon(chemin), chemin
    _prevenir()
    return a["moteur"]


def arreter_audio(notifier=True):
    a = _ACTIF
    if a["moteur"] is not None:
        a["moteur"].liberer()
    a["moteur"], a["chemin"] = None, None
    if notifier:
        _prevenir()


def audio_actif():
    return _ACTIF["moteur"], _ACTIF["chemin"]


def _prevenir():
    for f in list(_ACTIF["ecouteurs"]):
        try:
            f()
        except Exception:
            pass


def _mmss(sec):
    sec = int(max(0, sec))
    return f"{sec // 60}:{sec % 60:02d}"


class LecteurAudio(BoxLayout):
    """Petit lecteur réutilisable (aperçu plein écran, fichier importé, sélecteur)."""

    def __init__(self, chemin, **kw):
        kw.setdefault("orientation", "horizontal")
        kw.setdefault("size_hint_y", None)
        kw.setdefault("height", dp(56))
        kw.setdefault("spacing", dp(8))
        super().__init__(**kw)
        self.moteur = moteur_pour(chemin)
        self._glisse = False
        self.bouton = BoutonIcone("lecture", lambda *_: self.basculer(), T.ACCENT, size_hint=(None, None),
                                  size=(dp(48), dp(48)), pos_hint={"center_y": 0.5})
        self.add_widget(self.bouton)
        centre = BoxLayout(orientation="vertical")
        self.curseur = Slider(min=0, max=1, value=0, size_hint_y=0.6)
        self.curseur.bind(on_touch_down=self._debut, on_touch_up=self._fin)
        self.lbl = Label(text=self.moteur.erreur or "0:00 / 0:00", font_size="11sp", color=T.MUTED, size_hint_y=0.4)
        centre.add_widget(self.curseur)
        centre.add_widget(self.lbl)
        self.add_widget(centre)
        self._horloge = Clock.schedule_interval(self._tic, 0.25)
        self._tic()

    def _debut(self, w, touch):
        if w.collide_point(*touch.pos):
            self._glisse = True

    def _fin(self, w, touch):
        if self._glisse:
            self._glisse = False
            self.moteur.aller_a(self.curseur.value * (self.moteur.duree() or 0))

    def basculer(self, *_):
        if self.moteur.erreur:
            return
        if self.moteur.en_lecture:
            self.moteur.pause()
        else:
            self.moteur.lire()
        self._tic()

    def _tic(self, *_):
        d = self.moteur.duree()
        p = self.moteur.position()
        if self.moteur.fini():
            self.moteur.en_lecture = False
            self.moteur.aller_a(0)
            p = 0
        if not self._glisse and d:
            self.curseur.value = min(1, p / d)
        if not self.moteur.erreur:
            self.lbl.text = f"{_mmss(p)} / {_mmss(d)}"
        nouvelle = "pause" if self.moteur.en_lecture else "lecture"
        if getattr(self, "_ic", None) != nouvelle:
            self._ic = nouvelle
            self.bouton.remplacer_icone(nouvelle)

    def arreter(self):
        """Détache l'affichage ; la musique, elle, continue (le bouton ✕ du mini-lecteur l'arrête)."""
        try:
            self._horloge.cancel()
        except Exception:
            pass


class MiniLecteur(BoxLayout):
    """Bandeau au-dessus du menu : visible tant qu'un morceau est chargé, sur tous les onglets."""

    def __init__(self, **kw):
        super().__init__(orientation="horizontal", size_hint_y=None, height=0, padding=[dp(10), dp(4)],
                         spacing=dp(8), opacity=0, **kw)
        surface(self, T.CARD[:3] + (0.95,), rayon=16)
        self.bouton = BoutonIcone("lecture", lambda *_: self._basculer(), T.ACCENT, size_hint=(None, None),
                                  size=(dp(40), dp(40)), pos_hint={"center_y": 0.5})
        self.titre = Label(text="", font_size="12.5sp", color=T.TEXT, halign="left", valign="middle", shorten=True,
                           shorten_from="center")
        self.titre.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.add_widget(self.bouton)
        self.add_widget(self.titre)
        self.add_widget(BoutonIcone("fermer", lambda *_: arreter_audio(), T.MUTED, size_hint=(None, None),
                                    size=(dp(40), dp(40)), pos_hint={"center_y": 0.5}))
        self._ic = None
        _ACTIF["ecouteurs"].append(self._maj)
        Clock.schedule_interval(self._maj, 0.5)

    def _basculer(self):
        m, _c = audio_actif()
        if m is not None and not m.erreur:
            m.pause() if m.en_lecture else m.lire()
            self._maj()

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos) and self.titre.collide_point(*touch.pos) and self.height > 0:
            m, c = audio_actif()
            if c:
                ouvrir_apercu(c)
            return True
        return super().on_touch_down(touch)

    def _maj(self, *_):
        m, c = audio_actif()
        visible = m is not None
        self.height, self.opacity = (dp(52), 1) if visible else (0, 0)
        self.disabled = not visible
        if visible:
            self.titre.text = Path(c).name
            ic = "pause" if m.en_lecture else "lecture"
            if ic != self._ic:
                self._ic = ic
                self.bouton.remplacer_icone(ic)
            if m.fini():
                m.en_lecture = False
                m.aller_a(0)


class ApercuAudio(_Plein):
    def __init__(self, chemin, **kw):
        super().__init__(Path(chemin).name, **kw)
        centre = BoxLayout(orientation="vertical", padding=dp(24), spacing=dp(18))
        centre.add_widget(Widget())
        centre.add_widget(Icone("musique", T.ACCENT, 84, size_hint_y=None, height=dp(110), size_hint_x=1))
        self.lecteur = LecteurAudio(chemin)
        centre.add_widget(self.lecteur)
        centre.add_widget(Texte(text="La musique continue si vous fermez cette fenêtre.", color=T.MUTED,
                                font_size="11sp", halign="center", size_hint_y=None, height=dp(20)))
        centre.add_widget(Widget())
        self.zone.add_widget(centre)
        self.info.text = f"{FF.extension(chemin).upper()}  •  {FF.taille_lisible(os.path.getsize(chemin))}"

    def fermer(self):
        self.lecteur.arreter()
        super().fermer()


# ============================================================================ vidéo
class _VideoNative:
    """VideoView d'Android posée par-dessus la fenêtre, entre la barre du haut et le bas de l'écran."""

    def __init__(self, chemin, marge_haut, marge_bas):
        from android.runnable import run_on_ui_thread  # type: ignore
        self.vue = None
        self._chemin, self._haut, self._bas = str(chemin), int(marge_haut), int(marge_bas)
        self.erreur = None
        run_on_ui_thread(self._creer)()

    def _creer(self):
        try:
            from jnius import autoclass  # type: ignore
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            VideoView = autoclass("android.widget.VideoView")
            Controleur = autoclass("android.widget.MediaController")
            Params = autoclass("android.widget.FrameLayout$LayoutParams")
            vue = VideoView(act)
            vue.setVideoPath(self._chemin)
            ctrl = Controleur(act)
            ctrl.setAnchorView(vue)
            vue.setMediaController(ctrl)
            lp = Params(-1, -1)
            lp.setMargins(0, self._haut, 0, self._bas)
            act.addContentView(vue, lp)
            vue.requestFocus()
            vue.start()
            self.vue = vue
        except Exception as e:
            self.erreur = e

    def fermer(self):
        try:
            from android.runnable import run_on_ui_thread  # type: ignore

            def retirer():
                try:
                    v = self.vue
                    if v is not None:
                        v.stopPlayback()
                        parent = v.getParent()
                        if parent is not None:
                            parent.removeView(v)
                except Exception:
                    pass
                self.vue = None
            run_on_ui_thread(retirer)()
        except Exception:
            pass


class ApercuVideo(_Plein):
    def __init__(self, chemin, **kw):
        super().__init__(Path(chemin).name, **kw)
        self.chemin = str(chemin)
        self.natif = None
        self.barre.size_hint_y, self.barre.height = None, 0
        self.info.text = f"{FF.extension(chemin).upper()}  •  {FF.taille_lisible(os.path.getsize(chemin))}"
        Clock.schedule_once(self._demarrer, 0.15)    # attend que la fenêtre soit dessinée pour mesurer les marges

    def _demarrer(self, *_):
        try:
            haut = Window.height - self.zone.top           # barre du titre (en pixels)
            bas = self.zone.y                              # barre d'information
            self.natif = _VideoNative(self.chemin, max(haut, 0), max(bas, 0))
            Clock.schedule_once(self._verifier, 0.8)
        except Exception:
            self._repli()

    def _verifier(self, *_):
        if self.natif is not None and self.natif.erreur is not None:
            self._repli()

    def _repli(self):
        self.natif = None
        centre = BoxLayout(orientation="vertical", padding=dp(24), spacing=dp(14))
        centre.add_widget(Widget())
        centre.add_widget(Icone("video", T.ACCENT, 84, size_hint_y=None, height=dp(110)))
        centre.add_widget(Texte(text="La lecture dans l'application n'est pas disponible ici : "
                                     "le lecteur de votre téléphone va s'en charger.", halign="center", color=T.MUTED))
        self.zone.add_widget(centre)
        b = BoutonPro(text="Lire la vidéo", variante="primaire", size_hint_y=None, height=dp(46))
        b.bind(on_release=lambda *_: self._externe())
        centre.add_widget(b)
        centre.add_widget(Widget())

    def _externe(self):
        try:
            import partage_android
            ok, msg = partage_android.ouvrir_externe(self.chemin)
        except Exception as e:
            ok, msg = False, str(e)
        self.info.text = msg

    def fermer(self):
        if self.natif is not None:
            self.natif.fermer()
        super().fermer()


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
        bmp.eraseColor(-1)                                    # blanc opaque (0xFFFFFFFF en entier signé)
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


class ApercuDocument(_Plein):
    def __init__(self, chemin, **kw):
        super().__init__(Path(chemin).name, **kw)
        self.chemin, self.page, self.nb = str(chemin), 0, 1
        self.info.text = "Chargement…"
        if FF.extension(chemin) == "pdf":
            self._mode_pdf()
        else:
            self._mode_texte()

    def _mode_texte(self):
        import outils_fichiers as O
        texte = O.texte_du_document(self.chemin, 30000)
        if not texte:
            self._repli("Ce format ne peut pas être affiché ici.")
            return
        sv = ScrollView(do_scroll_x=False, bar_width=dp(4))
        lbl = Label(text=texte, font_size="13sp", color=T.TEXT, halign="left", valign="top", size_hint_y=None,
                    padding=(dp(14), dp(10)))
        lbl.bind(width=lambda w, v: setattr(w, "text_size", (v - dp(28), None)))
        lbl.bind(texture_size=lambda w, s: setattr(w, "height", s[1] + dp(20)))
        sv.add_widget(lbl)
        self.zone.add_widget(sv)
        self.info.text = f"{FF.extension(self.chemin).upper()}  •  {FF.taille_lisible(os.path.getsize(self.chemin))}"
        self.bouton("Ouvrir ailleurs", self._externe)

    def _mode_pdf(self):
        self.vue = KImage(allow_stretch=True, keep_ratio=True, size_hint=(None, None))
        self.vue.fit_mode = "contain"
        self.scatter = Scatter(do_rotation=False, scale_min=0.5, scale_max=8, size_hint=(None, None))
        self.scatter.add_widget(self.vue)
        self.zone.add_widget(self.scatter)
        self.zone.bind(size=self._ajuster_pdf, pos=self._ajuster_pdf)
        self.bouton("Précédente", lambda: self._aller(-1))
        self.bouton("Suivante", lambda: self._aller(1))
        self.bouton("Ouvrir ailleurs", self._externe)
        self._aller(0)

    def _aller(self, delta):
        self.page = max(0, min(self.nb - 1, self.page + delta))

        def tache():
            try:
                im, n = _rendre_pdf_android(self.chemin, self.page)
                Clock.schedule_once(lambda *_: self._montrer(im, n))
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

    def _montrer(self, im, n):
        self.nb = n
        self.vue.texture = _texture(im)
        self._ajuster_pdf()
        self.info.text = f"Page {self.page + 1} / {n}"

    def _repli(self, message):
        self.zone.clear_widgets()
        self.zone.add_widget(Texte(text=message, halign="center", color=T.MUTED))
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
def ouvrir_apercu(chemin, on_modifie=None):
    """Ouvre l'aperçu adapté au type de fichier. Retourne la fenêtre (ou None si fichier introuvable)."""
    if not chemin or not os.path.isfile(str(chemin)):
        return None
    type_ = FF.type_de(chemin) or ("image" if FF.affichable_par_pil(chemin) else "document")
    fenetre = {"image": lambda: ApercuImage(chemin, on_modifie), "audio": lambda: ApercuAudio(chemin),
               "video": lambda: ApercuVideo(chemin), "document": lambda: ApercuDocument(chemin)}[type_]()
    fenetre.open()
    return fenetre
