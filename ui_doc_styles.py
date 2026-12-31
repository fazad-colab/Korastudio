"""Une présentation par type de document, PDF continu, et toucher pour masquer les boutons."""
import re
import threading

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.graphics.texture import Texture
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

WORD = ("docx", "docm", "dotx", "doc", "wps", "wpt", "odt")
TABLEUR = ("xlsx", "xlsm", "xltx", "csv", "tsv")
DIAPOS = ("pptx", "pptm", "ppsx", "potx", "ppt", "pps", "dps")
ENCRE = (0.10, 0.10, 0.12, 1)


def _fond(w, couleur):
    with w.canvas.before:
        Color(*couleur)
        r = Rectangle()
    w.bind(pos=lambda _w, v: setattr(r, "pos", v), size=lambda _w, v: setattr(r, "size", v))


def _texte(texte, taille, couleur=ENCRE, **kw):
    l = Label(text=texte, font_size="%ssp" % taille, color=couleur, halign="left", valign="middle",
              size_hint_y=None, **kw)
    l.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
           texture_size=lambda w, v: setattr(w, "height", v[1] + dp(4)))
    return l


def _colonne(fond=None, marge=12, ecart=2):
    c = BoxLayout(orientation="vertical", size_hint_y=None, padding=dp(marge), spacing=dp(ecart))
    c.bind(minimum_height=c.setter("height"))
    if fond:
        _fond(c, fond)
    return c


class StylesDocument:
    # ---- Word, tableur, diapositives
    def _afficher_style(self):
        ext = self.chemin.rsplit(".", 1)[-1].lower()
        if self.r["genre"] == "html" or ext not in WORD + TABLEUR + DIAPOS:
            return False
        self.LIGNES = 50 if ext in TABLEUR else 150
        nb = max(1, -(-len(self._lignes) // self.LIGNES))
        self.page = min(self.page, nb - 1)
        lignes = self._lignes[self.page * self.LIGNES:(self.page + 1) * self.LIGNES]
        t = self.taille_police
        for b in list(self.barre.children):
            if getattr(b, "text", "") == "Fond":
                self.barre.remove_widget(b)
        self.zone.clear_widgets()
        tableur = ext in TABLEUR
        sv = self.sv = ScrollView(do_scroll_x=tableur, bar_width=dp(4), pos_hint={"x": 0, "y": 0})
        _fond(sv, (0.88, 0.89, 0.92, 1))
        if tableur:
            sep = "\t" if ext == "tsv" else ","
            rangs = [x.split(" | ") if " | " in x else x.split(sep) if ext in ("csv", "tsv") else [x]
                     for x in (re.sub(r"^\d+:  ", "", y) for y in lignes if not y.startswith("=== "))
                     if x]
            cols = min(max((len(r) for r in rangs), default=1), 15)
            g = GridLayout(cols=cols, size_hint=(None, None), spacing=1, padding=1,
                           col_default_width=dp(9) * t, col_force_default=True,
                           row_default_height=dp(2.6) * t, row_force_default=True)
            g.bind(minimum_size=g.setter("size"))
            _fond(g, (0.72, 0.74, 0.78, 1))
            for i, r in enumerate(rangs):
                for v in (r + [""] * cols)[:cols]:
                    c = Label(text=v[:60], font_size="%ssp" % t, color=ENCRE, shorten=True, halign="left",
                              valign="middle", padding=(dp(5), 0))
                    c.bind(size=lambda w, s: setattr(w, "text_size", s))
                    _fond(c, (0.86, 0.95, 0.89, 1) if i == 0 else (1, 1, 1, 1))
                    g.add_widget(c)
            sv.add_widget(g)
        elif ext in DIAPOS:
            colonne = _colonne(ecart=12, marge=10)
            carte = None
            for x in lignes:
                if carte is None or x.startswith("=== "):
                    carte = _colonne((1, 1, 1, 1), 16, 4)
                    colonne.add_widget(carte)
                    carte.add_widget(_texte(x.strip("= ") if x.startswith("=== ") else x, t - 2,
                                            (0.85, 0.36, 0.12, 1), bold=True))
                elif x:
                    carte.add_widget(_texte(x, t + 4 if len(carte.children) == 1 else t + 1,
                                            bold=len(carte.children) == 1))
            sv.add_widget(colonne)
        else:
            colonne = _colonne(marge=8)
            feuille = _colonne((1, 1, 1, 1), 24, 6)
            _fond(feuille, (1, 1, 1, 1))
            for x in lignes:
                feuille.add_widget(_texte(x or " ", t + 0.5))
            colonne.add_widget(feuille)
            sv.add_widget(colonne)
        self.zone.add_widget(sv)
        self.info.text = "%s  •  page %d/%d" % (ext.upper(), self.page + 1, nb)
        self.position.value = 100 * self.page / nb
        return True

    # ---- PDF : toutes les pages à la suite, rendues seulement près de l'écran
    def _pdf_continu(self):
        self.barre.clear_widgets()
        self.bouton("Ouvrir ailleurs", self._externe)
        self.zone.clear_widgets()
        self.sv = ScrollView(bar_width=dp(4), pos_hint={"x": 0, "y": 0})
        self._pages = _colonne(marge=0, ecart=6)
        _fond(self._pages, (0.55, 0.56, 0.60, 1))
        self.sv.add_widget(self._pages)
        self.zone.add_widget(self.sv)
        self._cases, self._pretes, self._occupe = [], {}, False
        self.info.text = "PDF  •  chargement…"
        self._charger_page(0)
        self._horloge = Clock.schedule_interval(self._suivre_pdf, 0.15)
        self.bind(on_dismiss=lambda *_: self._horloge.cancel())

    def _charger_page(self, n):
        self._occupe = True

        def tache():
            from ui_apercu import _rendre_pdf_android
            try:
                image, total = _rendre_pdf_android(self.chemin, n, max(int(Window.width), 720))
                Clock.schedule_once(lambda *_: self._poser(n, image, total))
            except Exception as e:
                message = str(e)[:140]
                Clock.schedule_once(lambda *_: self._repli("PDF illisible : " + message))
        threading.Thread(target=tache, daemon=True).start()

    def _poser(self, n, image, total):
        self._occupe, self.nb = False, total
        largeur, ratio = Window.width, image.height / image.width
        if not self._cases:
            for _ in range(total):
                case = BoxLayout(size_hint_y=None, height=largeur * ratio)
                _fond(case, (1, 1, 1, 1))
                self._cases.append(case)
                self._pages.add_widget(case)
        tex = Texture.create(size=image.size, colorfmt="rgb")
        tex.blit_buffer(image.tobytes(), colorfmt="rgb", bufferfmt="ubyte")
        tex.flip_vertical()
        case = self._cases[n]
        case.height = largeur * ratio
        case.canvas.after.clear()
        with case.canvas.after:
            Color(1, 1, 1, 1)
            r = Rectangle(texture=tex, pos=case.pos, size=case.size)

        def suivre(c, *_, r=r):
            r.pos, r.size = c.pos, c.size
        case.bind(pos=suivre, size=suivre)
        self._pretes[n] = (r, suivre)

    def _suivre_pdf(self, *_):
        if not self._cases:
            return
        bas = self.sv.scroll_y * max(self._pages.height - self.sv.height, 0)
        haut = bas + self.sv.height
        vues = [i for i, c in enumerate(self._cases) if c.top > bas and c.y < haut]
        if not vues:
            return
        self.page = vues[0]
        self.info.text = "PDF  •  page %d / %d" % (self.page + 1, self.nb)
        self.position.value = 100 * self.page / max(self.nb - 1, 1)
        for n in [n for n in self._pretes if abs(n - self.page) > 3]:     # libère la mémoire
            case = self._cases[n]
            case.unbind(pos=self._pretes[n][1], size=self._pretes[n][1])
            case.canvas.after.clear()
            del self._pretes[n]
        for n in vues + [vues[-1] + 1]:
            if n < self.nb and n not in self._pretes and not self._occupe:
                return self._charger_page(n)

    def _aller_pdf(self, n):
        if self._cases:
            c, reste = self._cases[n], max(self._pages.height - self.sv.height, 1)
            self.sv.scroll_y = max(0, min(1, (c.top - self.sv.height) / reste))
