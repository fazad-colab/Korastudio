"""Écran « Musiques » : onglets, dossiers, listes de lecture (créer, ajouter, ordonner, retirer)."""
import os
import random
from pathlib import Path

from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

import favoris
from lecteur_client import LECTEUR
from ui_pro import T, BoutonIcone, BoutonPro, Popup, Texte, champ
from ui_selecteur import _Coche

ONGLETS = ["TOUS", "AJOUTÉ RÉCEMMENT", "DOSSIERS", "FAVORIS", "LU RÉCEMMENT", "LISTE DE LECTURE"]
BLEU = (0.62, 0.80, 0.98, 1)


def _element(chemin):
    try:
        s = os.stat(chemin)
        return chemin, s.st_size, s.st_mtime
    except OSError:
        return chemin, 0, 0


def _texte(texte, taille, couleur, va="middle"):
    lbl = Label(text=texte, font_size=taille, color=couleur, halign="left", valign=va, shorten=True,
                shorten_from="right")
    lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
    return lbl


class _Rangee(ButtonBehavior, BoxLayout):
    """Pastille, titre, sous-titre, puis d'éventuels boutons à droite."""

    def __init__(self, pastille, titre, sous_titre, **kw):
        super().__init__(size_hint_y=None, height=dp(62), spacing=dp(12), padding=[dp(4), dp(6)], **kw)
        self.add_widget(pastille)
        textes = BoxLayout(orientation="vertical")
        textes.add_widget(_texte(titre, "14sp", T.TEXT, "bottom"))
        textes.add_widget(_texte(sous_titre, "11sp", T.MUTED, "top"))
        self.add_widget(textes)


def _bouton_icone(nom, action):
    return BoutonIcone(nom, lambda *_: action(), T.MUTED, size=(dp(36), dp(36)), pos_hint={"center_y": .5})


def _fenetre(titre, boutons, hauteur):
    """Petite fenêtre : une liste de (texte, action, variante)."""
    boite = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(8))
    pop = Popup(title=titre, content=boite, size_hint=(0.9, None), height=dp(hauteur))
    for texte, action, variante in boutons:
        b = BoutonPro(text=texte, variante=variante, height=dp(44))
        b.bind(on_release=lambda _w, a=action: (pop.dismiss(), a and a()))
        boite.add_widget(b)
    pop.open()
    return pop


def demander_nom(titre, suite, initial=""):
    boite = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
    pop = Popup(title=titre, content=boite, size_hint=(0.9, None), height=dp(220), pos_hint={"top": .9})
    saisie = champ(initial, "Nom de la liste")
    boite.add_widget(saisie)
    ok = BoutonPro(text="Valider", variante="primaire", height=dp(44))

    def valider(*_):
        nom = saisie.text.strip()
        if nom:
            pop.dismiss()
            suite(nom)
    ok.bind(on_release=valider)
    boite.add_widget(ok)
    boite.add_widget(BoutonPro(text="Annuler", variante="texte", height=dp(40), on_release=lambda *_: pop.dismiss()))
    pop.open()


class VuesMusique:
    """Partie « musique » de l'écran Fichiers."""

    def _vue_audio(self):
        self._bandeau_acces()
        onglet = self.sous.get("audio", "TOUS")
        tous = self.index.get("audio", [])
        barre = BoxLayout(size_hint_y=None, height=dp(40))
        defil = ScrollView(do_scroll_y=False, bar_width=0)
        rang = BoxLayout(size_hint_x=None, spacing=dp(4), padding=[dp(4), 0])
        rang.bind(minimum_width=rang.setter("width"))
        for n in ONGLETS:
            b = BoutonPro(text=n, size_hint_x=None, width=dp(max(70, 24 + 8.5 * len(n))), height=dp(36),
                          font_size="12sp", variante="primaire" if n == onglet else "doux")
            b.bind(on_release=lambda _w, n=n: self._choisir_onglet(n))
            rang.add_widget(b)
        defil.add_widget(rang)
        defil.scroll_x = ONGLETS.index(onglet) / (len(ONGLETS) - 1) if onglet in ONGLETS else 0
        barre.add_widget(defil)
        self.contenu.add_widget(barre)

        if onglet == "LISTE DE LECTURE":
            return self._vue_listes()
        if onglet == "DOSSIERS":
            return self._vue_dossiers_son()
        if onglet == "FAVORIS":
            fav = set(favoris.favoris())
            elements = [x for x in tous if x[0] in fav]
        elif onglet == "LU RÉCEMMENT":
            dico = {x[0]: x for x in tous}
            elements = [dico[c] for c in favoris.recents() if c in dico]
        elif onglet == "AJOUTÉ RÉCEMMENT":
            elements = sorted(tous, key=lambda x: -x[2])
        else:
            elements = sorted(tous, key=lambda x: os.path.basename(x[0]).lower())
        self._morceaux(self._filtrer(elements))

    def _entete_lecture(self, elements):
        tete = BoxLayout(size_hint_y=None, height=dp(54), spacing=dp(10), padding=[dp(4), dp(4)])
        play = BoutonIcone("lecture", lambda *_: self._lire_liste(elements, melange=True), (1, 1, 1, 1),
                           size=(dp(44), dp(44)), pos_hint={"center_y": 0.5})
        with play.canvas.before:
            Color(0.18, 0.46, 0.96, 1)
            rond = RoundedRectangle(radius=[dp(22)])
        play.bind(pos=lambda w, v: setattr(rond, "pos", v), size=lambda w, v: setattr(rond, "size", v))
        tete.add_widget(play)
        tete.add_widget(_texte(f"Tout mélanger ({len(elements)})", "14.5sp", T.TEXT))
        tout = BoutonPro(text="Tout lire", variante="doux", size_hint_x=None, width=dp(96), height=dp(36),
                         font_size="12.5sp", pos_hint={"center_y": .5})
        tout.bind(on_release=lambda *_: self._lire_liste(elements, melange=False))
        tete.add_widget(tout)
        self.contenu.add_widget(tete)

    def _morceaux(self, elements):
        if not elements:
            return self._vide("Aucun morceau." if self.index else "Chargement…")
        self._entete_lecture(elements)
        self._ordre_courant = [x[0] for x in elements]
        visibles, suite = self._page(elements)
        self._lots([lambda c=c, t=s, d=m: self._ajouter_ligne(c, t, d) for c, s, m in visibles]
                   + ([suite] if suite else []))

    def _lire_liste(self, elements, melange):
        chemins = [x[0] for x in elements]
        if not chemins:
            return
        from ui_apercu import ouvrir_apercu
        if melange:
            random.shuffle(chemins)
            if not LECTEUR.aleatoire:
                LECTEUR.basculer_aleatoire()
        chemins = chemins[:500]
        ouvrir_apercu(chemins[0], liste=chemins, index=0, lire=True)

    # ---------------------------------------------------------------- dossiers
    def _vue_dossiers_son(self):
        import ui_bibliotheque as B
        dossiers = {}
        for x in self.index.get("audio", []):
            dossiers.setdefault(os.path.dirname(x[0]), []).append(x)
        if not dossiers:
            return self._vide("Aucun dossier de musique.")

        def rangee(d, elems):
            r = _Rangee(B._Pastille((0.98, 0.72, 0.16, 1), "dossier", cote=48), Path(d).name or d,
                        f"{len(elems)} morceaux")
            r.bind(on_release=lambda *_: self.ouvrir_vue("son:" + d))
            r.add_widget(_bouton_icone("points", lambda: _fenetre(Path(d).name, [
                ("Tout lire", lambda: self._lire_liste(elems, False), "primaire"),
                ("Tout mélanger", lambda: self._lire_liste(elems, True), "doux"),
                ("Créer une liste avec ce dossier",
                 lambda: self._nouvelle_liste([x[0] for x in elems], Path(d).name), None)], 230)))
            self.contenu.add_widget(r)
        tries = sorted(dossiers.items(), key=lambda kv: Path(kv[0]).name.lower())
        self._lots([lambda d=d, e=e: rangee(d, e) for d, e in tries])

    def _vue_dossier_son(self, dossier):
        self._morceaux(sorted(self._filtrer([x for x in self.index.get("audio", []) if os.path.dirname(x[0]) == dossier]),
                              key=lambda x: os.path.basename(x[0]).lower()))

    # ---------------------------------------------------------------- listes de lecture
    def _nouvelle_liste(self, chemins=(), suggestion=""):
        def creer(nom):
            if nom in favoris.listes():
                nom += " (2)"
            favoris.enregistrer_liste(nom, list(chemins))
            self.sous["audio"] = "LISTE DE LECTURE"
            self.ouvrir_vue("liste:" + nom)
            if not chemins:
                self._choisir_morceaux(nom)
        demander_nom("Nouvelle liste de lecture", creer, suggestion)

    def _vue_listes(self):
        import ui_bibliotheque as B
        for nom, chemins in favoris.listes().items():
            r = _Rangee(B._Pastille(BLEU, "musique", cote=48), nom, f"{len(chemins)} morceaux")
            r.bind(on_release=lambda _w, n=nom: self.ouvrir_vue("liste:" + n))
            r.add_widget(_bouton_icone("points", lambda n=nom: self._menu_liste(n)))
            self.contenu.add_widget(r)
        r = _Rangee(B._Pastille((0.48, 0.34, 0.95, 1), texte="+", cote=48), "Nouvelle liste de lecture",
                    "Composez votre liste personnelle")
        r.bind(on_release=lambda *_: self._nouvelle_liste())
        self.contenu.add_widget(r)

    def _menu_liste(self, nom):
        chemins = favoris.listes().get(nom, [])
        _fenetre(nom, [
            ("Lire", lambda: self._lire_liste([_element(c) for c in chemins], False), "primaire"),
            ("Renommer", lambda: demander_nom("Renommer", lambda n: self._renommer(nom, n), nom), None),
            ("Supprimer la liste", lambda: self._confirmer(
                "Supprimer la liste ?", "Les fichiers de musique ne sont pas effacés.",
                lambda: self._supprimer_liste(nom)), "danger")], 230)

    def _renommer(self, ancien, nouveau):
        if favoris.renommer_liste(ancien, nouveau) and self.vue == "liste:" + ancien:
            self.pile[-1] = "liste:" + nouveau
        self._afficher()

    def _supprimer_liste(self, nom):
        favoris.supprimer_liste(nom)
        if self.vue == "liste:" + nom:
            self.pile.pop()
        self._afficher()

    def _vue_une_liste(self, nom):
        import ui_bibliotheque as B
        elements = [_element(c) for c in favoris.listes().get(nom, [])]
        self.titre.text = nom
        art = BoxLayout(size_hint_y=None, height=dp(130))
        art.add_widget(BoxLayout())
        art.add_widget(B._Pastille((0.14, 0.45, 0.88, 1), "musique", cote=120))
        art.add_widget(BoxLayout())
        self.contenu.add_widget(art)
        actions = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        for texte, action in (("Ajouter", lambda: self._choisir_morceaux(nom)),
                              ("Modifier", lambda: self._modifier(nom)),
                              ("Options", lambda: self._menu_liste(nom))):
            b = BoutonPro(text=texte, height=dp(42))
            b.bind(on_release=lambda _w, a=action: a())
            actions.add_widget(b)
        self.contenu.add_widget(actions)
        self._morceaux(self._filtrer(elements))

    def _modifier(self, nom):
        self._coches = set()
        self.ouvrir_vue("modif:" + nom)

    def _vue_modifier(self, nom):
        """Cocher pour retirer, flèches pour changer l'ordre."""
        chemins = favoris.listes().get(nom, [])
        self.titre.text = "Modifier : " + nom
        if not chemins:
            return self._vide("Cette liste est vide.")
        retirer = BoutonPro(text=f"Retirer de la liste ({len(self._coches)})", variante="danger", height=dp(46))

        def cocher(c, case):
            self._coches.symmetric_difference_update({c})
            case.mettre(c in self._coches)
            retirer.text = f"Retirer de la liste ({len(self._coches)})"

        def enregistrer(liste):
            position = self.defil.scroll_y
            favoris.enregistrer_liste(nom, liste)
            self._afficher()
            self.defil.scroll_y = position

        def deplacer(i, sens):
            j = i + sens
            if 0 <= j < len(chemins):
                liste = list(chemins)
                liste[i], liste[j] = liste[j], liste[i]
                enregistrer(liste)

        def valider(*_):
            if self._coches:
                reste = [c for c in chemins if c not in self._coches]
                self._coches = set()
                enregistrer(reste)
        retirer.bind(on_release=valider)
        self.contenu.add_widget(retirer)

        def rangee(i, c):
            case = _Coche(pos_hint={"center_y": .5})
            case.mettre(c in self._coches)
            r = _Rangee(case, Path(c).stem, Path(c).parent.name)
            r.bind(on_release=lambda *_: cocher(c, case))
            for signe, sens in (("▲", -1), ("▼", 1)):
                b = BoutonPro(text=signe, size_hint_x=None, width=dp(40), height=dp(40), pos_hint={"center_y": .5})
                b.bind(on_release=lambda _w, s=sens: deplacer(i, s))
                r.add_widget(b)
            self.contenu.add_widget(r)
        visibles, suite = self._page(chemins)
        self._lots([lambda i=i, c=c: rangee(i, c) for i, c in enumerate(visibles)] + ([suite] if suite else []))

    def _choisir_morceaux(self, nom):
        """Fenêtre de choix (avec recherche) des morceaux à ajouter."""
        deja = set(favoris.listes().get(nom, []))
        dispo = sorted((x[0] for x in self.index.get("audio", []) if x[0] not in deja),
                       key=lambda c: os.path.basename(c).lower())
        choisis = []
        boite = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        pop = Popup(title="Ajouter des morceaux", content=boite, size_hint=(0.96, 0.9))
        saisie = champ("", "Rechercher")
        boite.add_widget(saisie)
        defil = ScrollView(do_scroll_x=False)
        liste = BoxLayout(orientation="vertical", size_hint_y=None)
        liste.bind(minimum_height=liste.setter("height"))
        defil.add_widget(liste)
        boite.add_widget(defil)
        ajouter = BoutonPro(text="Ajouter (0)", variante="primaire", height=dp(46))

        def cocher(c, case):
            choisis.remove(c) if c in choisis else choisis.append(c)
            case.mettre(c in choisis)
            ajouter.text = f"Ajouter ({len(choisis)})"

        def remplir(*_):
            liste.clear_widgets()
            f = saisie.text.strip().lower()
            trouves = [c for c in dispo if f in os.path.basename(c).lower()]
            for c in trouves[:60]:
                case = _Coche(pos_hint={"center_y": .5})
                case.mettre(c in choisis)
                r = _Rangee(case, Path(c).stem, Path(c).parent.name)
                r.bind(on_release=lambda _w, c=c, k=case: cocher(c, k))
                liste.add_widget(r)
            if not trouves:
                liste.add_widget(Texte(text="Aucun morceau.", color=T.MUTED, size_hint_y=None, height=dp(60)))
            elif len(trouves) > 60:
                liste.add_widget(Texte(text="Tapez un nom pour voir les autres.", color=T.MUTED,
                                       size_hint_y=None, height=dp(40)))

        def valider(*_):
            favoris.ajouter_a_liste(nom, choisis)
            pop.dismiss()
            self._afficher()
        saisie.bind(text=remplir)
        ajouter.bind(on_release=valider)
        boite.add_widget(ajouter)
        boite.add_widget(BoutonPro(text="Annuler", variante="texte", height=dp(40), on_release=lambda *_: pop.dismiss()))
        remplir()
        pop.open()

    def _ajouter_morceau_a(self, chemin):
        boutons = [(n, lambda n=n: favoris.ajouter_a_liste(n, [chemin]), None) for n in list(favoris.listes())[-6:]]
        boutons.append(("Nouvelle liste…", lambda: self._nouvelle_liste([chemin]), "primaire"))
        _fenetre("Ajouter à une liste", boutons, 80 + 52 * len(boutons))
