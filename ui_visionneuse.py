"""Habillage de la visionneuse photo : barre du haut, barre d'actions et menu « Plus »."""
import os
import threading
import time
from pathlib import Path

from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.textinput import TextInput

import formats_fichiers as FF
import suppression
from ui_pro import T, Icone, BoutonIcone, BoutonPro, Popup, Texte, champ, surface


def _fond(widget, couleur):
    with widget.canvas.before:
        Color(*couleur)
        r = Rectangle(pos=widget.pos, size=widget.size)
    widget.bind(pos=lambda w, v: setattr(r, "pos", v), size=lambda w, v: setattr(r, "size", v))


def _libelle(texte, taille, couleur, **kw):
    lbl = Label(text=texte, font_size=taille, color=couleur, halign=kw.pop("halign", "left"), valign="middle",
                shorten=True, shorten_from="center", **kw)
    lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
    return lbl


class _Action(ButtonBehavior, BoxLayout):
    """Icône avec son nom en dessous."""

    def __init__(self, icone, texte, action, **kw):
        super().__init__(orientation="vertical", padding=[0, dp(7), 0, dp(5)], spacing=dp(2), **kw)
        self.texte = texte
        zone = BoxLayout()
        zone.add_widget(Icone(icone, T.TEXT, 22))
        self.add_widget(zone)
        self.add_widget(_libelle(texte, "10.5sp", T.TEXT, halign="center", size_hint_y=None, height=dp(18)))
        self.bind(on_release=lambda *_: action())


class _Choix(ButtonBehavior, BoxLayout):
    def __init__(self, icone, texte, action, **kw):
        super().__init__(size_hint_y=None, height=dp(48), spacing=dp(14), padding=[dp(16), 0], **kw)
        self.texte = texte
        zone = BoxLayout(size_hint_x=None, width=dp(22))
        zone.add_widget(Icone(icone, T.TEXT, 20))
        self.add_widget(zone)
        self.add_widget(_libelle(texte, "14sp", T.TEXT))
        self.bind(on_release=lambda *_: action())


class HabillagePhoto:
    """Mélangé à ApercuImage : tout ce qui entoure la photo."""
    on_renomme = None

    def _habiller(self):
        haut = self.haut
        haut.clear_widgets()
        haut.height, haut.padding, haut.spacing = dp(60), [dp(6), dp(6)], dp(8)
        _fond(haut, T.CARD)
        haut.add_widget(BoutonIcone("gauche", lambda *_: self.fermer(), T.TEXT, size=(dp(44), dp(44)),
                                    pos_hint={"center_y": .5}))
        textes = BoxLayout(orientation="vertical")
        self.lbl_titre = _libelle("", "14sp", T.TEXT)
        self.lbl_date = _libelle("", "11sp", T.MUTED)
        textes.add_widget(self.lbl_titre)
        textes.add_widget(self.lbl_date)
        haut.add_widget(textes)
        haut.add_widget(BoutonIcone("rotation", lambda *_: self._pivoter_vue(), T.TEXT, size=(dp(44), dp(44)),
                                    pos_hint={"center_y": .5}))
        _fond(self.barre, T.CARD)
        self.barre.height = dp(66)

    def _titre(self):
        n = len(self.liste)
        self.lbl_titre.text = Path(self.chemin).name
        try:
            date = time.strftime("%d/%m/%Y  %H:%M", time.localtime(os.path.getmtime(self.chemin)))
        except OSError:
            date = ""
        self.lbl_date.text = date + (f"   •   {self.i + 1}/{n}" if n > 1 else "")

    def _pivoter_vue(self):
        """Tourne l'affichage seulement : le fichier n'est pas modifié."""
        if self.complet is None:
            self.info.text = "Rotation impossible sur ce type d'image."
            return
        self.complet = self.complet.rotate(-90, expand=True)
        self._rafraichir()

    def _barre_actions(self):
        self.barre.padding, self.barre.spacing = [0, 0], 0
        for icone, texte, action in (("envoyer", "Envoyer", self._partager), ("rogner", "Modifier", self._entrer_edition),
                                     ("note", "Lire le texte", self._lire_texte), ("fichier", "En PDF", self._vers_pdf),
                                     ("points", "Plus", self._menu_plus)):
            self.barre.add_widget(_Action(icone, texte, action))

    def _menu_plus(self):
        menu = ModalView(size_hint=(None, None), size=(dp(230), dp(5 * 48 + 12)), background="",
                         background_color=(0, 0, 0, 0), overlay_color=(0, 0, 0, .25),
                         pos_hint={"right": .98, "y": (self.barre.top + dp(4)) / max(1, self.height)})
        boite = BoxLayout(orientation="vertical", padding=[0, dp(6)])
        surface(boite, T.CARD, rayon=14)
        for icone, texte, action in (("partage", "Partager", self._partager), ("note", "Renommer", self._renommer),
                                     ("fichier", "Convertir en PDF", self._vers_pdf),
                                     ("corbeille", "Supprimer", self._demander_suppression),
                                     ("info", "Informations", self._informations)):
            boite.add_widget(_Choix(icone, texte, lambda a=action: (menu.dismiss(), a())))
        menu.add_widget(boite)
        menu.open()
        self._menu = menu

    # ---------------------------------------------------------------- actions
    def _fenetre_texte(self, titre, texte, copier=False):
        boite = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        pop = Popup(title=titre, content=boite, size_hint=(0.94, 0.7))
        boite.add_widget(TextInput(text=texte, readonly=True, font_size="13sp", background_color=T.INPUT,
                                   foreground_color=T.TEXT))
        if copier:
            b = BoutonPro(text="Copier", variante="primaire", height=dp(44))
            b.bind(on_release=lambda *_: (Clipboard.copy(texte), setattr(b, "text", "Copié")))
            boite.add_widget(b)
        boite.add_widget(BoutonPro(text="Fermer", variante="texte", height=dp(40), on_release=lambda *_: pop.dismiss()))
        pop.open()

    def _informations(self):
        try:
            s = os.stat(self.chemin)
        except OSError:
            self.info.text = "Fichier introuvable."
            return
        dims = f"{self.complet.width} × {self.complet.height} px" if self.complet is not None else "inconnues"
        self._fenetre_texte("Informations", "\n".join((
            f"Nom : {Path(self.chemin).name}", f"Dossier : {Path(self.chemin).parent}",
            f"Taille : {FF.taille_lisible(s.st_size)}", f"Dimensions affichées : {dims}",
            "Modifié le : " + time.strftime("%d/%m/%Y à %H:%M", time.localtime(s.st_mtime)))))

    def _renommer(self):
        ancien = Path(self.chemin)
        boite = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(8))
        pop = Popup(title="Renommer", content=boite, size_hint=(0.92, None), height=dp(250), pos_hint={"top": .9})
        saisie = champ(ancien.stem, "Nouveau nom")
        erreur = Texte(text="", color=T.MUTED, font_size="11.5sp")
        boite.add_widget(saisie)
        boite.add_widget(erreur)

        def valider(*_):
            nom = saisie.text.strip()
            nouveau = ancien.with_name(nom + ancien.suffix)
            if not nom or nom.startswith(".") or any(c in nom for c in '/\\:*?"<>|'):
                erreur.text = "Nom refusé."
                return
            if nouveau.exists():
                erreur.text = "Un fichier porte déjà ce nom."
                return
            try:
                os.rename(ancien, nouveau)
            except OSError as e:
                erreur.text = f"Impossible de renommer : {e}"
                return
            suppression.rafraichir_media([ancien, nouveau])
            self.chemin = self.liste[self.i] = str(nouveau)
            self._titre()
            if self.on_renomme:
                self.on_renomme(str(ancien), str(nouveau))
            pop.dismiss()
        for texte, var, action in (("Valider", "primaire", valider), ("Annuler", "texte", lambda *_: pop.dismiss())):
            b = BoutonPro(text=texte, variante=var, height=dp(42))
            b.bind(on_release=action)
            boite.add_widget(b)
        pop.open()

    def _vers_pdf(self):
        chemin = self.chemin
        self.info.text = "Création du PDF…"

        def travail():
            import outils_fichiers as O
            ok, message, _sortie = O.images_vers_pdf([chemin])

            def fin(*_):
                self.info.text = message
                if ok and self.on_modifie:
                    self.on_modifie(_sortie)
            Clock.schedule_once(fin)
        if FF.extension(chemin) in ("heic", "heif", "avif"):     # décodage Android : fil principal obligatoire
            Clock.schedule_once(lambda *_: travail(), 0.1)
        else:
            threading.Thread(target=travail, daemon=True).start()

    def _lire_texte(self):
        if self.complet is None:
            self.info.text = "Attendez la fin du chargement."
            return
        import scanner_fidele as S
        moteur = S.ocr_disponible()          # dans le fil principal : règle pour les appels Java
        if not moteur:
            self._fenetre_texte("Lire le texte", "La lecture du texte n'est pas disponible ici.\n"
                                "Elle demande l'application installée (APK) : elle n'existe pas dans Pydroid.")
            return
        image = self.complet
        self.info.text = "Lecture du texte…"

        def travail():
            try:
                texte, probleme = "\n".join(x["texte"] for x in S.lire_lignes(image, moteur)), None
            except Exception as e:
                texte, probleme = "", str(e)

            def fin(*_):
                self.info.text = ""
                if probleme:
                    self._fenetre_texte("Lire le texte", f"Lecture impossible : {probleme}")
                else:
                    self._fenetre_texte("Texte lu", texte or "Aucun texte trouvé.", copier=bool(texte))
            Clock.schedule_once(fin)
        threading.Thread(target=travail, daemon=True).start()
