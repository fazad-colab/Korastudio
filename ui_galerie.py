"""Menu « Photos » : onglets soulignés, photos par jour sur 3 colonnes, toutes affichées (liste recyclée)."""
import os

from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.recycleview.views import RecycleDataViewBehavior

from ui_pro import T, Icone
from ui_recents import ListeRecents, _element, _Tuile


class _Onglet(ButtonBehavior, Label):
    def __init__(self, texte, actif, **kw):
        super().__init__(text=texte, font_size="13.5sp", bold=actif, color=T.ACCENT if actif else T.MUTED, **kw)
        if actif:
            with self.canvas.after:
                Color(*T.ACCENT)
                trait = Rectangle()

            def placer(*_):
                trait.size = (dp(26), dp(3))
                trait.pos = (self.x + self.width / 2 - dp(13), self.y + dp(3))
            self.bind(pos=placer, size=placer)


class OngletsPhotos(BoxLayout):
    def __init__(self, noms, actif, action, **kw):
        super().__init__(size_hint_y=None, height=dp(42), **kw)
        for n in noms:
            b = _Onglet(n, n == actif)
            b.bind(on_release=lambda _w, n=n: action(n))
            self.add_widget(b)


class TuilePhoto(_Tuile):
    """Vignette avec la case à cocher du mode sélection."""

    def __init__(self, **kw):
        super().__init__(**kw)
        with self.canvas:                # sous la coche, au-dessus de la photo
            self._cc = Color(0, 0, 0, 0)
            self._c = RoundedRectangle(radius=[dp(7)])
        self.coche = Icone("coche", (1, 1, 1, 1), 16)
        self.coche.opacity = 0
        self.add_widget(self.coche)
        self.bind(pos=self._placer_coche, size=self._placer_coche)

    def _placer_coche(self, *_):
        x, y = self.x + self.width - dp(27), self.y + self.height - dp(27)
        self._c.pos, self._c.size = (x, y), (dp(22), dp(22))
        self.coche.pos, self.coche.size = (x, y), (dp(22), dp(22))

    def montrer(self, info):
        super().montrer(info)
        selection, coche = info[3]() if info else (False, False)
        self._cc.rgba = (T.ACCENT if coche else (0, 0, 0, .45)) if selection else (0, 0, 0, 0)
        self.coche.opacity = 1 if selection and coche else 0
        self._placer_coche()


class RvGrille(RecycleDataViewBehavior, BoxLayout):
    """Une rangée de 3 photos."""

    def __init__(self, **kw):
        super().__init__(spacing=dp(5), padding=[0, 0, 0, dp(5)], **kw)
        self.tuiles = [TuilePhoto() for _ in range(3)]
        for t in self.tuiles:
            self.add_widget(t)
        self.bind(width=self._tailles)

    def _tailles(self, *_):
        cote = (self.width - dp(10)) / 3
        for t in self.tuiles:
            t.size = (cote, cote)

    def refresh_view_attrs(self, rv, index, data):
        self._tailles()
        infos = data["info"]["tuiles"]
        for k, t in enumerate(self.tuiles):
            t.montrer(infos[k] if k < len(infos) else None)


class RvDate(RecycleDataViewBehavior, Label):
    def __init__(self, **kw):
        super().__init__(markup=True, font_size="14.5sp", bold=True, color=T.TEXT, halign="left",
                         valign="middle", **kw)
        self.bind(size=lambda w, s: setattr(w, "text_size", s))

    def refresh_view_attrs(self, rv, index, data):
        i = data["info"]
        self.text = f"{i['jour']}  [color=9a95b5]({i['nombre']})[/color]"


class VuesGalerie:
    """Partie « photos » de l'écran Fichiers."""

    def creer_zone_photos(self):
        self.zone_photos = BoxLayout(orientation="vertical", spacing=dp(4))
        self.onglets_photos = BoxLayout(size_hint_y=None, height=0)
        self.liste_photos = ListeRecents()
        self.zone_photos.add_widget(self.onglets_photos)
        self.zone_photos.add_widget(self.liste_photos)

    def _rafraichir_photos(self):
        if self.liste_photos.data:
            self.liste_photos.refresh_from_data()

    def _vue_images(self):
        onglet = self.sous.get("image", "TOUT")
        noms = ["TOUT", "DOSSIERS", "REÇU"]
        images = self._filtrer(self.index.get("image", []))
        if onglet == "DOSSIERS" or not images:
            self._zone(self.defil)
            self._bandeau_acces()
            self.contenu.add_widget(OngletsPhotos(noms, onglet, self._choisir_onglet))
            if not images:
                return self._vide("Aucune photo." if self.index else "Chargement…")
            return self._grille_dossiers(images)
        if onglet == "REÇU":
            from ui_bibliotheque import RECU
            images = [x for x in images if any(m in x[0].lower() for m in RECU)]
        self._montrer_photos(images, OngletsPhotos(noms, onglet, self._choisir_onglet))

    def _vue_dossier(self, dossier):
        self._montrer_photos([x for x in self._filtrer(self.index.get("image", []))
                              if os.path.dirname(x[0]) == dossier], None)

    def _montrer_photos(self, images, onglets):
        import ui_bibliotheque as B
        cle = (self.vue, self.sous.get("image"), self.filtre)
        position = self.liste_photos.scroll_y if cle == getattr(self, "_cle_photos", None) else 1
        self._cle_photos = cle
        self._zone(self.zone_photos)
        self.onglets_photos.clear_widgets()
        self.onglets_photos.height = 0
        if onglets:
            self.onglets_photos.height = onglets.height
            self.onglets_photos.add_widget(onglets)
        images = sorted(images, key=lambda x: -x[2])
        self._ordre_courant = [x[0] for x in images]
        jours, groupes, par_heure = [], {}, {}
        for chemin, _taille, date in images:
            heure = int(date // 3600)
            if heure not in par_heure:
                par_heure[heure] = B.libelle_jour(date)
            jour = par_heure[heure]
            if jour not in groupes:
                groupes[jour] = []
                jours.append(jour)
            groupes[jour].append(chemin)
        largeur = self.width - dp(20) if self.width > dp(200) else self._largeur_liste()
        hauteur = (largeur - dp(10)) / 3 + dp(5)
        donnees = []
        for jour in jours:
            chemins = groupes[jour]
            donnees.append(_element("RvDate", dp(40), jour=jour, nombre=len(chemins)))
            for i in range(0, len(chemins), 3):
                donnees.append(_element("RvGrille", hauteur, tuiles=[
                    (c, False, lambda c=c: self._toucher(c),
                     lambda c=c: (self.mode_sel, c in self.selection)) for c in chemins[i:i + 3]]))
        self.liste_photos.data = donnees
        self.liste_photos.scroll_y = position
