"""Barre du bas des documents : partager, renommer, PDF en images, supprimer, informations, position."""
import os
import time
from pathlib import Path

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.slider import Slider

import suppression
from ui_pro import T, BoutonPro, Popup, Texte, champ


def nouveau_nom(chemin, nom):
    """Renomme sans écraser ni changer de dossier. Retourne (chemin ou None, message)."""
    p, nom = Path(chemin), nom.strip()
    if not nom or nom in (".", "..") or any(c in nom for c in '/\\:*?"<>|\0'):
        return None, "Nom non valide."
    if not Path(nom).suffix:
        nom += p.suffix
    cible = p.with_name(nom)
    if cible.exists():
        return None, "Un fichier porte déjà ce nom."
    try:
        p.rename(cible)
    except OSError as e:
        return None, f"Impossible de renommer : {e}"
    suppression.rafraichir_media([p, cible])
    return str(cible), "Fichier renommé."


def _demander(titre, contenu, valider, libelle):
    boite = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(10))
    boite.add_widget(contenu)
    boutons = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
    fen = Popup(title=titre, content=boite, size_hint=(0.92, None), height=dp(230))
    for texte, action in (("Annuler", None), (libelle, valider)):
        b = BoutonPro(text=texte, variante="primaire" if action else "doux")
        b.bind(on_release=lambda _b, a=action: (fen.dismiss(), a and a()))
        boutons.add_widget(b)
    boite.add_widget(boutons)
    fen.open()


class OutilsDocument:
    on_renomme = on_supprime = None

    def _installer_outils(self):
        self.position = Slider(min=0, max=100, size_hint_y=None, height=dp(30))
        self.position.bind(on_touch_up=lambda s, t: self._aller_a(s.value) if t.grab_current is s else None)
        actions = BoxLayout(size_hint_y=None, height=dp(48), padding=[dp(6), dp(2)], spacing=dp(4))
        noms = [("Partager", self._partager), ("Renommer", self._renommer), ("Supprimer", self._supprimer),
                ("Infos", self._infos)]
        if self.chemin.lower().endswith(".pdf"):
            noms.insert(2, ("En images", self._en_images))
        for texte, action in noms:
            b = BoutonPro(text=texte, height=dp(44), font_size="11sp")
            b.bind(on_release=lambda _b, a=action: a())
            actions.add_widget(b)
        self.racine.add_widget(self.position, index=1)
        self.racine.add_widget(actions, index=1)

    def _aller_a(self, pourcent):
        r = getattr(self, "r", None)
        if not r or r["genre"] == "binaire":
            return
        if r["genre"] == "pdf":
            self._aller_pdf(round(pourcent / 100 * (self.nb - 1)))
            return
        nb = max(1, -(-len(self._lignes) // self.LIGNES))
        x = min(pourcent / 100 * nb, nb - 1e-6)
        if int(x) != self.page:
            self.page = int(x)
            self._afficher_page()

        def defiler(*_):
            if self.sv.children and self.sv.children[0].height > self.sv.height:
                self.sv.scroll_y = 1 - (x - int(x))
        Clock.schedule_once(defiler, 0.1)

    def _partager(self):
        import partage_android
        try:
            _ok, self.info.text = partage_android.partager([self.chemin])
        except Exception as e:
            self.info.text = f"Partage impossible : {e}"

    def _renommer(self):
        saisie = champ(Path(self.chemin).name)

        def valider():
            ancien = self.chemin
            nouveau, message = nouveau_nom(ancien, saisie.text)
            self.info.text = message
            if nouveau:
                self.chemin, self.lbl_titre.text = nouveau, Path(nouveau).name
                if self.on_renomme:
                    self.on_renomme(ancien, nouveau)
        _demander("Renommer", saisie, valider, "Renommer")

    def _supprimer(self):
        def valider():
            ok, self.info.text = suppression.supprimer(self.chemin)
            if ok:
                if self.on_supprime:
                    self.on_supprime(self.chemin)
                self.fermer()
        _demander("Supprimer ?", Texte(text=Path(self.chemin).name + "\nSuppression définitive.",
                                       halign="center"), valider, "Supprimer")

    def _infos(self):
        try:
            s = os.stat(self.chemin)
        except OSError:
            self.info.text = "Fichier introuvable."
            return
        texte = Label(text="%s\n%.1f Ko\nModifié le %s\n%s" % (
            Path(self.chemin).name, s.st_size / 1024, time.strftime("%d/%m/%Y %H:%M", time.localtime(s.st_mtime)),
            os.path.dirname(self.chemin)), font_size="12sp", color=T.TEXT, halign="center")
        texte.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        _demander("Informations", texte, lambda: None, "OK")

    def _en_images(self):
        """Une page par image PNG, une page par image à l'écran pour ne pas figer longtemps."""
        if getattr(self, "_export", False):
            return
        from ui_apercu import _rendre_pdf_android
        source = Path(self.chemin)
        dossier = source.with_name(source.stem + "_images")
        i = 2
        while dossier.exists():
            dossier, i = source.with_name(f"{source.stem}_images_{i}"), i + 1
        self._export, faits = True, []

        def page(n):
            try:
                image, total = _rendre_pdf_android(str(source), n)
                dossier.mkdir(exist_ok=True)
                cible = dossier / ("page_%03d.png" % (n + 1))
                image.save(cible)
                faits.append(cible)
            except Exception as e:
                self._export, self.info.text = False, f"Export impossible : {str(e)[:100]}"
                return
            if n + 1 < min(total, 200):
                self.info.text = f"Export : page {n + 1} / {total}"
                Clock.schedule_once(lambda *_: page(n + 1), 0.05)
                return
            self._export = False
            suppression.rafraichir_media(faits)
            self.info.text = f"{len(faits)} image(s) dans {dossier.name}" + (" (200 pages max)" if total > 200 else "")
        self.info.text = "Export…"
        Clock.schedule_once(lambda *_: page(0), 0.1)
