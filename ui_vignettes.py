"""Grille de vignettes des fichiers importés.

• on voit directement les photos (plus de simples noms) ;
• appui court : ouvre le fichier en grand ; croix : retire de la liste ;
• appui long puis glisser : déplace la vignette à une autre position (l'ordre est celui du PDF final).
"""
import hashlib
import os
import queue
import threading
from collections import OrderedDict
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps
from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

import formats_fichiers as FF
from parametres_omnimath import dossier_donnees
from ui_pro import Icone, T, surface

ECART = dp(8)
APPUI_LONG = 0.38
_CACHE = OrderedDict()   # (chemin, mtime) -> texture (ou None si illisible) ; 160 entrées au plus (mémoire)
_MAX_CACHE = 160
_ICONES = {"audio": "musique", "video": "video", "document": "note", "image": "image"}


def _image_vignette(chemin):
    """Vignette carrée 192 px (PIL) pour une photo, ou une image de vidéo quand Android sait la fournir."""
    ext = FF.extension(chemin)
    if FF.type_de(chemin) == "video":
        try:
            from jnius import autoclass  # type: ignore
            R = autoclass("android.media.MediaMetadataRetriever")()
            R.setDataSource(str(chemin))
            bmp = R.getFrameAtTime(1000000)
            Format = autoclass("android.graphics.Bitmap$CompressFormat")
            Flux = autoclass("java.io.ByteArrayOutputStream")
            flux = Flux()
            bmp.compress(Format.JPEG, 85, flux)
            im = Image.open(BytesIO(bytes(bytearray(flux.toByteArray()))))
            return ImageOps.fit(im.convert("RGB"), (192, 192))
        except Exception:
            return None
    if FF.type_de(chemin) != "image" or ext in ("svg", "svgz"):
        return None
    try:
        with Image.open(chemin) as im:
            im.draft("RGB", (384, 384))
            return ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (192, 192))
    except Exception:
        pass
    try:  # HEIC, fichiers abîmés : le moteur sait les décoder / réparer
        import moteur_korastudio as M
        im, _ = M.charger_ou_reparer_image(chemin, True)
        return ImageOps.fit(im.convert("RGB"), (192, 192))
    except Exception:
        return None


def _fichier_vignette(chemin):
    """Vignette gardée sur le téléphone (None si le fichier a disparu)."""
    try:
        cle = hashlib.md5(f"{chemin}|{os.path.getmtime(chemin)}".encode("utf-8", "surrogateescape")).hexdigest()
    except OSError:
        return None
    dossier = Path(dossier_donnees()) / "vignettes"
    dossier.mkdir(parents=True, exist_ok=True)
    return dossier / (cle + ".jpg")


def _nettoyer_vignettes(maximum=2000):
    """Efface les vignettes les plus anciennes au-delà du maximum."""
    try:
        fichiers = sorted((Path(dossier_donnees()) / "vignettes").glob("*.jpg"), key=os.path.getmtime)
        for f in fichiers[:-maximum]:
            f.unlink()
    except OSError:
        pass


class _Rond(Widget):
    """Pastille sombre arrondie (numéro de page, croix) dessinée AU-DESSUS de la vignette."""

    def __init__(self, contenu, **kw):
        super().__init__(size_hint=(None, None), **kw)
        with self.canvas.before:
            Color(0.08, 0.06, 0.16, 0.86)
            self._r = RoundedRectangle(radius=[dp(9)])
        self.contenu = contenu
        self.add_widget(contenu)
        self.bind(pos=self._maj, size=self._maj)

    def _maj(self, *_):
        self._r.pos, self._r.size = self.pos, self.size
        self.contenu.pos, self.contenu.size = self.pos, self.size


def memoriser(cle, tex):
    _CACHE[cle] = tex
    _CACHE.move_to_end(cle)
    while len(_CACHE) > _MAX_CACHE:
        _CACHE.popitem(last=False)


class _Fabrique:
    """UN seul fil prépare toutes les vignettes (au lieu d'un fil par vignette) : moins de mémoire, défilement fluide."""

    def __init__(self):
        self.file, self.fil = queue.Queue(), None
        self.verrou = threading.Lock()

    def demander(self, chemin, rappel, jeton=None):
        self.file.put((chemin, rappel, jeton))
        with self.verrou:
            if self.fil is None or not self.fil.is_alive():
                self.fil = threading.Thread(target=self._boucle, daemon=True)
                self.fil.start()

    def _boucle(self):
        _nettoyer_vignettes()
        while True:
            try:
                chemin, rappel, jeton = self.file.get(timeout=15)
            except queue.Empty:
                return
            if jeton is not None and jeton.get("annule"):
                continue
            donnees = None
            try:
                gardee = _fichier_vignette(chemin)
                if gardee is not None and gardee.is_file():
                    donnees = gardee.read_bytes()
                else:
                    im = _image_vignette(chemin)
                    if im is not None:
                        tampon = BytesIO()
                        im.save(tampon, "JPEG", quality=82)
                        donnees = tampon.getvalue()
                        if gardee is not None:
                            gardee.write_bytes(donnees)
            except Exception:
                donnees = None
            if jeton is not None and jeton.get("annule"):
                continue
            Clock.schedule_once(lambda _dt, r=rappel, d=donnees: r(d))


FABRIQUE = _Fabrique()


def texture_depuis(donnees):
    try:
        return CoreImage(BytesIO(donnees), ext="jpg").texture if donnees else None
    except Exception:
        return None


class _Tuile(Widget):
    def __init__(self, chemin, **kw):
        super().__init__(size_hint=(None, None), **kw)
        self.chemin = str(chemin)
        self.type_ = FF.type_de(chemin) or "document"
        self.numero = 1
        surface(self, T.INPUT, rayon=14)
        self._vignette = None
        self.icone = Icone(_ICONES.get(self.type_, "fichier"), T.ACCENT, 34)
        self.add_widget(self.icone)
        self.nom = Label(text=Path(chemin).name, font_size="9.5sp", color=T.MUTED, halign="center", valign="bottom",
                         shorten=True, shorten_from="center")
        self.nom.opacity = 1 if self.type_ != "image" else 0
        self.add_widget(self.nom)
        self.lbl_num = Label(text="1", font_size="10.5sp", bold=True, color=(1, 1, 1, 1))
        self.pastille = _Rond(self.lbl_num)
        self.croix = _Rond(Icone("fermer", (1, 1, 1, 1), 14))
        self.add_widget(self.pastille)
        self.add_widget(self.croix)
        self.bind(pos=self._maj, size=self._maj)
        self._maj()

    def zone_croix(self):
        t = dp(34)
        return (self.right - t, self.top - t, t, t)

    def _maj(self, *_):
        x, y = self.pos
        w, h = self.size
        self.icone.pos, self.icone.size = (x, y + dp(12)), (w, h - dp(12))
        self.nom.pos, self.nom.size = (x + dp(4), y + dp(2)), (w - dp(8), dp(20))
        self.nom.text_size = self.nom.size
        self.pastille.size = (dp(24), dp(22))
        self.pastille.pos = (x + dp(5), y + h - dp(27))
        self.croix.size = (dp(24), dp(24))
        self.croix.pos = (x + w - dp(29), y + h - dp(29))
        if self._vignette is not None:
            self._vignette.pos, self._vignette.size = self.pos, self.size

    def mettre_texture(self, texture):
        if texture is None:
            return
        with self.canvas:
            Color(1, 1, 1, 1)
            self._vignette = RoundedRectangle(texture=texture, pos=self.pos, size=self.size, radius=[dp(14)])
        self.icone.opacity = 0
        self.nom.opacity = 0
        self._maj()

    def set_numero(self, n):
        self.numero = n
        self.lbl_num.text = str(n)


class BandeVignettes(Widget):
    """À placer dans une Carte (hauteur automatique). Les rappels reçoivent des chemins."""

    def __init__(self, on_ordre=None, on_ouvrir=None, on_retirer=None, **kw):
        kw.setdefault("size_hint_y", None)
        super().__init__(**kw)
        self.on_ordre, self.on_ouvrir, self.on_retirer = on_ordre, on_ouvrir, on_retirer
        self.tuiles = []
        self._tire = None            # tuile en cours de déplacement
        self._cible = None           # position d'insertion visée
        self._chrono = None
        self._depart = None
        self.height = dp(10)
        self.bind(width=self._placer, x=self._placer, y=self._placer)

    # ------------------------------------------------------------ contenu
    def definir(self, chemins):
        existantes = {t.chemin: t for t in self.tuiles}
        nouvelles = []
        for c in chemins:
            t = existantes.pop(str(c), None)
            if t is None:
                t = _Tuile(c)
                self.add_widget(t)
                self._demander_vignette(t)
            nouvelles.append(t)
        for t in existantes.values():
            self.remove_widget(t)
        self.tuiles = nouvelles
        self._placer()

    def chemins(self):
        return [t.chemin for t in self.tuiles]

    def _demander_vignette(self, tuile):
        try:
            cle = (tuile.chemin, os.path.getmtime(tuile.chemin))
        except OSError:
            return
        if cle in _CACHE:
            _CACHE.move_to_end(cle)
            tuile.mettre_texture(_CACHE[cle])
            return
        FABRIQUE.demander(tuile.chemin, lambda d: self._poser(tuile, cle, d))

    def _poser(self, tuile, cle, donnees):
        tex = texture_depuis(donnees)
        memoriser(cle, tex)
        if tuile.parent is self:
            tuile.mettre_texture(tex)

    # ------------------------------------------------------------ disposition
    def _colonnes(self):
        return max(3, int((self.width + ECART) // (dp(104) + ECART)))

    def _cote(self):
        n = self._colonnes()
        return (self.width - ECART * (n - 1)) / n

    def _position(self, i):
        n, cote = self._colonnes(), self._cote()
        ligne, col = divmod(i, n)
        lignes = max(1, -(-max(len(self.tuiles), 1) // n))
        x = self.x + col * (cote + ECART)
        y = self.y + self.height - (ligne + 1) * cote - ligne * ECART
        return x, y, lignes

    def _placer(self, *_):
        if self.width < 10:
            return
        n, cote = self._colonnes(), self._cote()
        lignes = max(1, -(-len(self.tuiles) // n)) if self.tuiles else 0
        self.height = lignes * cote + max(0, lignes - 1) * ECART if lignes else 0
        ordre = [t for t in self.tuiles if t is not self._tire]
        if self._tire is not None and self._cible is not None:
            ordre.insert(min(self._cible, len(ordre)), None)       # None = trou laissé pour la vignette tirée
        i_vis = 0
        for t in ordre:
            if t is not None:
                x, y, _ = self._position(i_vis)
                t.size = (cote, cote)
                t.pos = (x, y)
            i_vis += 1
        for k, t in enumerate(self.tuiles):
            t.set_numero(k + 1)
            if t is not self._tire:
                t.size = (cote, cote)
        if self._tire is None:
            for k, t in enumerate(self.tuiles):
                x, y, _ = self._position(k)
                t.pos = (x, y)

    def _index_proche(self, x, y):
        cote = self._cote()
        n = len(self.tuiles)
        meilleur, dmin = 0, 1e12
        for i in range(n):
            px, py, _ = self._position(i)
            d = (px + cote / 2 - x) ** 2 + (py + cote / 2 - y) ** 2
            if d < dmin:
                meilleur, dmin = i, d
        return meilleur

    # ------------------------------------------------------------ gestes
    def _tuile_en(self, pos):
        for t in reversed(self.tuiles):
            if t.collide_point(*pos):
                return t
        return None

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False
        t = self._tuile_en(touch.pos)
        if t is None:
            return False
        touch.grab(self)
        touch.ud["vign"] = {"tuile": t, "depart": touch.pos, "bouge": False, "tire": False}
        x, y, w, h = t.zone_croix()
        touch.ud["vign"]["croix"] = x <= touch.x <= x + w and y <= touch.y <= y + h
        if not touch.ud["vign"]["croix"]:
            self._chrono = Clock.schedule_once(lambda _dt: self._commencer_glisse(touch), APPUI_LONG)
        return True

    def _commencer_glisse(self, touch):
        info = touch.ud.get("vign")
        if not info or info["bouge"] or touch.time_end > 0:
            return
        info["tire"] = True
        t = info["tuile"]
        self._tire = t
        self._cible = self.tuiles.index(t)
        info["dec"] = (touch.x - t.x, touch.y - t.y)
        parent = self.parent
        while parent is not None:            # empêche la page de défiler pendant le déplacement
            if isinstance(parent, ScrollView):
                touch.ud[parent._get_uid("svavoid")] = True
                break
            parent = parent.parent
        self.remove_widget(t)                # repasser la tuile au premier plan
        self.add_widget(t)
        t.canvas.opacity = 0.88
        self._placer()

    def on_touch_move(self, touch):
        info = touch.ud.get("vign")
        if touch.grab_current is not self or not info:
            return False
        if not info["tire"]:
            dx, dy = touch.x - info["depart"][0], touch.y - info["depart"][1]
            if dx * dx + dy * dy > dp(10) ** 2:
                info["bouge"] = True
                if self._chrono:
                    self._chrono.cancel()
            return True
        t = info["tuile"]
        t.pos = (touch.x - info["dec"][0], touch.y - info["dec"][1])
        cible = self._index_proche(touch.x, touch.y)
        if cible != self._cible:
            self._cible = cible
            self._placer()
        return True

    def on_touch_up(self, touch):
        info = touch.ud.get("vign")
        if touch.grab_current is not self or not info:
            return False
        touch.ungrab(self)
        if self._chrono:
            self._chrono.cancel()
        t = info["tuile"]
        if info["tire"]:
            t.canvas.opacity = 1
            ancien = self.tuiles.index(t)
            nouveau = self._cible if self._cible is not None else ancien
            self._tire, self._cible = None, None
            if nouveau != ancien:
                self.tuiles.insert(nouveau, self.tuiles.pop(ancien))
                if self.on_ordre:
                    self.on_ordre(self.chemins())
            self._placer()
        elif not info["bouge"]:
            if info["croix"]:
                if self.on_retirer:
                    self.on_retirer(t.chemin)
            elif self.on_ouvrir:
                self.on_ouvrir(t.chemin)
        return True
