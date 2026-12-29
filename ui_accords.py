"""Écran des accords de KoraStudio.

• Au premier lancement (et à chaque nouvelle version des documents) : fenêtre plein écran impossible à fermer.
  Il faut ouvrir et lire chaque document, puis l'accepter. « Refuser et quitter » ferme l'application.
• Depuis les Réglages : consultation des documents, avec la possibilité de retirer son accord.
"""
import webbrowser

from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivy.utils import escape_markup

import accords_korastudio as A
from ui_pro import BoutonIcone, BoutonPro, Icone, T, Texte, surface


def _ouvrir_site(url):
    try:
        webbrowser.open(url)
    except Exception:
        pass


class _Case(ButtonBehavior, Widget):
    """Case à cocher visible et facile à toucher."""

    def __init__(self, **kw):
        super().__init__(size_hint=(None, None), size=(dp(34), dp(34)), **kw)
        with self.canvas.before:
            self._c = Color(*T.INPUT)
            self._r = RoundedRectangle(radius=[dp(9)])
        self.ic = Icone("coche", (1, 1, 1, 1), 20)
        self.ic.opacity = 0
        self.add_widget(self.ic)
        self.coche = False
        self.bind(pos=self._m, size=self._m)

    def _m(self, *_):
        self._r.pos, self._r.size = self.pos, self.size
        self.ic.pos, self.ic.size = self.pos, self.size

    def mettre(self, oui):
        self.coche = bool(oui)
        self._c.rgba = T.PRIMAIRE if oui else T.INPUT
        self.ic.opacity = 1 if oui else 0


class LectureDocument(ModalView):
    """Texte complet d'un document. En mode acceptation, le bouton du bas valide la lecture."""

    def __init__(self, doc, a_la_validation=None, **kw):
        super().__init__(size_hint=(1, 1), auto_dismiss=False, background="", background_color=(0, 0, 0, 0),
                         overlay_color=(0, 0, 0, 0.9), **kw)
        self.doc = doc
        corps = BoxLayout(orientation="vertical", padding=[dp(14), dp(12), dp(14), dp(10)], spacing=dp(10))
        with corps.canvas.before:
            Color(T.BASE[0], T.BASE[1], T.BASE[2], 1)
            self._fond = RoundedRectangle()
        corps.bind(pos=lambda w, v: setattr(self._fond, "pos", v), size=lambda w, v: setattr(self._fond, "size", v))
        haut = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        titre = Label(text=doc["titre"], font_size="14.5sp", bold=True, color=T.TEXT, halign="left", valign="middle")
        titre.bind(size=lambda w, s: setattr(w, "text_size", s))
        haut.add_widget(titre)
        haut.add_widget(BoutonIcone("fermer", lambda *_: self.dismiss(), T.TEXT, pos_hint={"center_y": 0.5}))
        corps.add_widget(haut)
        sv = ScrollView(do_scroll_x=False, bar_width=dp(4))
        lbl = Label(text=A.vers_markup(doc, escape_markup), markup=True, font_size="13.5sp", color=T.TEXT,
                    halign="left", valign="top", size_hint_y=None, padding=(dp(2), dp(4)), line_height=1.15)
        lbl.bind(width=lambda w, v: setattr(w, "text_size", (v - dp(4), None)))
        lbl.bind(texture_size=lambda w, s: setattr(w, "height", s[1] + dp(24)))
        sv.add_widget(lbl)
        corps.add_widget(sv)
        site = BoutonPro(text="Ouvrir cette page sur le site", variante="texte", height=dp(38), font_size="12sp")
        site.bind(on_release=lambda *_: _ouvrir_site(doc["url"]))
        corps.add_widget(site)
        if a_la_validation:
            b = BoutonPro(text="J'ai lu ce document", variante="primaire", height=dp(50))
            b.bind(on_release=lambda *_: (self.dismiss(), a_la_validation(doc["id"])))
            corps.add_widget(b)
        else:
            b = BoutonPro(text="Fermer", height=dp(46))
            b.bind(on_release=lambda *_: self.dismiss())
            corps.add_widget(b)
        self.add_widget(corps)

    def fermer(self):
        self.dismiss()


class EcranAccords(ModalView):
    """consultation=False : porte d'entrée obligatoire (suite() est appelée une fois TOUT accepté)."""

    def __init__(self, dossier, version_app, suite=None, consultation=False, au_retrait=None, **kw):
        super().__init__(size_hint=(1, 1), auto_dismiss=False, background="", background_color=(0, 0, 0, 0),
                         overlay_color=(0, 0, 0, 1), **kw)
        self.dossier, self.version_app, self.suite = dossier, version_app, suite
        self.consultation, self.au_retrait = consultation, au_retrait
        self.lus, self.cases = set(), {}
        corps = BoxLayout(orientation="vertical", padding=[dp(16), dp(16), dp(16), dp(12)], spacing=dp(10))
        with corps.canvas.before:
            Color(T.BASE[0], T.BASE[1], T.BASE[2], 1)
            self._fond = RoundedRectangle()
        corps.bind(pos=lambda w, v: setattr(self._fond, "pos", v), size=lambda w, v: setattr(self._fond, "size", v))

        if consultation:
            haut = BoxLayout(size_hint_y=None, height=dp(46))
            t = Label(text="Conditions et accords", font_size="18sp", bold=True, color=T.TEXT, halign="left",
                      valign="middle")
            t.bind(size=lambda w, s: setattr(w, "text_size", s))
            haut.add_widget(t)
            haut.add_widget(BoutonIcone("fermer", lambda *_: self.dismiss(), T.TEXT, pos_hint={"center_y": 0.5}))
            corps.add_widget(haut)
            a = A.lire_acceptation(dossier)
            msg = (f"Acceptés le {a['date']} (documents du {A.ACCORDS_VERSION})." if a and A.accords_valides(dossier)
                   else "Aucune acceptation enregistrée.")
            corps.add_widget(Texte(text=msg, color=T.MUTED, font_size="12.5sp", size_hint_y=None, height=dp(24)))
        else:
            corps.add_widget(Icone("info", T.ACCENT, 40, size_hint_y=None, height=dp(54)))
            corps.add_widget(Texte(text="Avant de commencer", font_size="21sp", bold=True, halign="center",
                                   size_hint_y=None, height=dp(34)))
            corps.add_widget(Texte(
                text="KoraStudio est développé par fazad-colab (Omnimath.dev). Pour l'utiliser, ouvrez et lisez "
                     "chacun des quatre documents ci-dessous, puis acceptez-les. L'application reste fermée tant "
                     "que ce n'est pas fait.", color=T.MUTED, font_size="13sp", halign="center",
                size_hint_y=None, height=dp(86)))

        sv = ScrollView(do_scroll_x=False, bar_width=dp(3))
        liste = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        liste.bind(minimum_height=liste.setter("height"))
        for doc in A.DOCUMENTS:
            liste.add_widget(self._ligne(doc))
        sv.add_widget(liste)
        corps.add_widget(sv)

        if consultation:
            site = BoutonPro(text="Voir tous les documents sur le site", variante="texte", height=dp(40))
            site.bind(on_release=lambda *_: _ouvrir_site(A.URL_DOCUMENTS))
            corps.add_widget(site)
            retrait = BoutonPro(text="Retirer mon accord et quitter", variante="danger", height=dp(46))
            retrait.bind(on_release=lambda *_: self._retirer())
            corps.add_widget(retrait)
        else:
            self.lbl_etat = Texte(text="", color=T.MUTED, font_size="12.5sp", halign="center", size_hint_y=None,
                                  height=dp(22))
            corps.add_widget(self.lbl_etat)
            self.b_ok = BoutonPro(text="Accepter et continuer", variante="primaire", height=dp(52))
            self.b_ok.bind(on_release=lambda *_: self._valider())
            corps.add_widget(self.b_ok)
            b_non = BoutonPro(text="Refuser et quitter", variante="texte", height=dp(42))
            b_non.bind(on_release=lambda *_: self._quitter())
            corps.add_widget(b_non)
            self._maj_etat()
        self.add_widget(corps)

    # ------------------------------------------------------------ lignes
    def _ligne(self, doc):
        ligne = BoxLayout(size_hint_y=None, height=dp(64), padding=[dp(10), dp(8)], spacing=dp(10))
        surface(ligne, T.CARD, rayon=16)
        if not self.consultation:
            case = _Case(pos_hint={"center_y": 0.5})
            case.bind(on_release=lambda *_: self._case(doc["id"]))
            self.cases[doc["id"]] = case
            ligne.add_widget(case)
        textes = BoxLayout(orientation="vertical")
        for texte, taille, coul in ((doc["court"], "14sp", T.TEXT), (f"Mis à jour le {doc['maj']}", "10.5sp", T.MUTED)):
            lbl = Label(text=texte, font_size=taille, color=coul, halign="left", valign="middle", shorten=True,
                        shorten_from="right")
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            textes.add_widget(lbl)
        ligne.add_widget(textes)
        lire = BoutonPro(text="Lire", size_hint_x=None, width=dp(78), height=dp(42), font_size="13sp",
                         variante="doux")
        lire.bind(on_release=lambda *_: self._lire(doc))
        ligne.add_widget(lire)
        return ligne

    def _lire(self, doc):
        LectureDocument(doc, None if self.consultation else self._marquer_lu).open()

    def _marquer_lu(self, ident):
        self.lus.add(ident)
        self.cases[ident].mettre(True)             # « J'ai lu ce document » = lu ET accepté
        self._maj_etat()

    def _case(self, ident):
        case = self.cases[ident]
        if ident not in self.lus:                  # on ne coche pas sans avoir ouvert le document
            self._lire(A.document(ident))
            return
        case.mettre(not case.coche)
        self._maj_etat()

    def _maj_etat(self):
        n = sum(1 for c in self.cases.values() if c.coche)
        total = len(A.DOCUMENTS)
        self.lbl_etat.text = f"{n} / {total} documents acceptés"
        pret = n == total
        self.b_ok.disabled = not pret
        self.b_ok.opacity = 1 if pret else 0.45

    # ------------------------------------------------------------ actions
    def _valider(self):
        if not all(c.coche for c in self.cases.values()):
            return
        try:
            A.enregistrer_acceptation(self.dossier, list(self.cases), self.version_app)
        except Exception as e:
            self.lbl_etat.text = f"Enregistrement impossible : {e}"
            return
        self.dismiss()
        if self.suite:
            self.suite()

    def _quitter(self):
        try:
            from kivy.app import App
            App.get_running_app().stop()
        except Exception:
            pass

    def _retirer(self):
        A.retirer_acceptation(self.dossier)
        self.dismiss()
        if self.au_retrait:
            self.au_retrait()
        self._quitter()

    def fermer(self):
        """Touche retour : en mode obligatoire, la fenêtre ne se ferme pas (on accepte ou on quitte)."""
        if self.consultation:
            self.dismiss()
