# -*- coding: utf-8 -*-
"""Fenêtre « Compte en ligne » de KoraStudio : Google, email + mot de passe, code de vérification.

Utilisation (dans korastudio.py, voir README_DEPLOIEMENT.md) :
    from ecran_compte import ouvrir_compte
    ouvrir_compte()
"""
import threading
import webbrowser

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout

from kivy.uix.scrollview import ScrollView

from serveur_en_ligne import ClientKora, ErreurServeur
from ui_pro import T, BoutonPro, Popup, Texte, champ

_client = None


def client(dossier):
    global _client
    if _client is None:
        _client = ClientKora(dossier)
    return _client


def en_arriere_plan(travail, succes, echec):
    """Exécute travail() dans un thread, puis rappelle succes/echec dans le thread de l'interface."""
    def run():
        try:
            res = travail()
        except ErreurServeur as e:
            Clock.schedule_once(lambda _dt, e=e: echec(e), 0)
        except Exception as e:  # noqa: BLE001
            Clock.schedule_once(lambda _dt, e=e: echec(ErreurServeur("erreur", str(e))), 0)
        else:
            Clock.schedule_once(lambda _dt: succes(res), 0)
    threading.Thread(target=run, daemon=True).start()


class FenetreCompte(Popup):
    def __init__(self, dossier, **kw):
        self.cl = client(dossier)
        self._etape = "accueil"
        self._email = ""
        self._attente_google = False
        super().__init__(title="Compte en ligne", size_hint=(0.92, None), height=dp(420), auto_dismiss=True, **kw)
        self.on_dismiss = self._fermee
        self._afficher()

    # ------------------------------------------------------------ utilitaires d'affichage
    def _fermee(self, *_):
        self._attente_google = False

    def _champ(self, indice, mdp=False, texte=""):
        return champ(texte, indice, password=mdp, write_tab=False)

    def _bouton(self, texte, action, h=48, style=None):
        b = BoutonPro(text=texte, height=dp(h), variante=style)
        b.bind(on_release=lambda *_: action())
        return b

    def _msg(self, texte, erreur=False):
        self.lbl.text = texte
        self.lbl.color = T.WARN if erreur else T.OK

    def _afficher(self):
        racine = BoxLayout(orientation="vertical", spacing=dp(10), padding=[dp(8), dp(10)], size_hint_y=None)
        racine.bind(minimum_height=racine.setter("height"))
        self.lbl = Texte(text="", halign="center", font_size="13sp")
        etape = self._etape
        if self.cl.connecte and etape == "accueil":
            etape = "profil"
        getattr(self, "_ui_" + etape)(racine)
        racine.add_widget(self.lbl)
        defil = ScrollView(do_scroll_x=False)
        defil.add_widget(racine)

        def ajuster(*_):
            self.height = min(racine.height + dp(80), Window.height * 0.9)
        racine.bind(height=ajuster)
        self.content = defil
        ajuster()

    def _aller(self, etape):
        self._etape = etape
        self._afficher()

    # ------------------------------------------------------------ étapes
    def _ui_accueil(self, r):
        r.add_widget(Texte(text="Sauvegardez vos réglages, partagez des fichiers par lien et vérifiez vos "
                                "signatures. L'application reste utilisable sans compte.",
                           color=T.MUTED, halign="center", font_size="13sp"))
        r.add_widget(self._bouton("Continuer avec Google", self._google, 50, "primaire"))
        r.add_widget(Texte(text="ou avec votre e-mail", color=T.MUTED, halign="center", font_size="12sp"))
        self.t_email = self._champ("Adresse email", texte=self.cl.etat.get("email", ""))
        self.t_mdp = self._champ("Mot de passe (8 caractères min.)", mdp=True)
        r.add_widget(self.t_email)
        r.add_widget(self.t_mdp)
        r.add_widget(self._bouton("Se connecter", self._connexion))
        r.add_widget(self._bouton("Créer un compte", lambda: self._aller("inscription")))
        r.add_widget(self._bouton("Mot de passe oublié", lambda: self._aller("oubli"), 38, "texte"))

    def _ui_inscription(self, r):
        self.t_nom = self._champ("Votre nom (facultatif)")
        self.t_email = self._champ("Adresse email", texte=self._email)
        self.t_mdp = self._champ("Mot de passe (8 caractères min.)", mdp=True)
        for w in (self.t_nom, self.t_email, self.t_mdp):
            r.add_widget(w)
        r.add_widget(self._bouton("Recevoir le code par email", self._inscrire))
        r.add_widget(self._bouton("Retour", lambda: self._aller("accueil"), 38, "texte"))

    def _ui_code(self, r):
        r.add_widget(Texte(text=f"Un code à 6 chiffres a été envoyé à\n{self._email}", halign="center"))
        self.t_code = self._champ("Code à 6 chiffres")
        r.add_widget(self.t_code)
        r.add_widget(self._bouton("Valider", self._valider_code))
        r.add_widget(self._bouton("Retour", lambda: self._aller("accueil"), 38, "texte"))

    def _ui_oubli(self, r):
        self.t_email = self._champ("Adresse email", texte=self._email)
        r.add_widget(self.t_email)
        r.add_widget(self._bouton("Envoyer un code", self._demander_reset))
        r.add_widget(self._bouton("Retour", lambda: self._aller("accueil"), 38, "texte"))

    def _ui_reset(self, r):
        self.t_code = self._champ("Code reçu par email")
        self.t_mdp = self._champ("Nouveau mot de passe (8 caractères min.)", mdp=True)
        r.add_widget(self.t_code)
        r.add_widget(self.t_mdp)
        r.add_widget(self._bouton("Changer le mot de passe", self._valider_reset))
        r.add_widget(self._bouton("Retour", lambda: self._aller("accueil"), 38, "texte"))

    def _ui_profil(self, r):
        e = self.cl.etat
        r.add_widget(Texte(text=e.get("nom") or "Mon compte", bold=True, font_size="17sp", halign="center"))
        r.add_widget(Texte(text=e.get("email", ""), color=T.MUTED, font_size="13sp", halign="center"))
        r.add_widget(Texte(text="Connecté", color=T.OK, bold=True, font_size="12sp", halign="center"))
        r.add_widget(self._bouton("Sauvegarder mes réglages", self._sauvegarder, 48, "primaire"))
        r.add_widget(self._bouton("Restaurer mes réglages", self._restaurer))
        r.add_widget(self._bouton("Se déconnecter", self._deconnecter, 44, "danger"))

    # ------------------------------------------------------------ actions
    def _connecte(self, _u=None):
        en_arriere_plan(self.cl.envoyer_file, lambda _r: None, lambda _e: None)
        self._aller("profil")

    def _occupe(self, texte):
        self._msg(texte)

    def _echec(self, e):
        self._msg(e.message, erreur=True)

    def _connexion(self):
        email, mdp = self.t_email.text.strip(), self.t_mdp.text
        self._email = email
        self._occupe("Connexion…")

        def echec(e):
            if e.code == "non_verifie":
                self._aller("code")
                self._msg(e.message)
            else:
                self._echec(e)
        en_arriere_plan(lambda: self.cl.connexion(email, mdp), self._connecte, echec)

    def _inscrire(self):
        self._email = self.t_email.text.strip()
        nom, mdp, email = self.t_nom.text.strip(), self.t_mdp.text, self._email
        self._occupe("Création du compte…")
        en_arriere_plan(lambda: self.cl.inscription(email, mdp, nom),
                        lambda j: (self._aller("code"), self._msg(j.get("message", ""))), self._echec)

    def _valider_code(self):
        code = self.t_code.text.strip()
        self._occupe("Vérification…")
        en_arriere_plan(lambda: self.cl.verifier(self._email, code), self._connecte, self._echec)

    def _demander_reset(self):
        self._email = self.t_email.text.strip()
        email = self._email
        self._occupe("Envoi…")
        en_arriere_plan(lambda: self.cl.mdp_oublie(email),
                        lambda j: (self._aller("reset"), self._msg(j.get("message", ""))), self._echec)

    def _valider_reset(self):
        code, mdp = self.t_code.text.strip(), self.t_mdp.text
        self._occupe("Modification…")
        en_arriere_plan(lambda: self.cl.mdp_reinit(self._email, code, mdp),
                        lambda j: (self._aller("accueil"), self._msg(j.get("message", ""))), self._echec)

    def _google(self):
        etat, url = self.cl.google_nouvel_etat()
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            pass
        self._attente_google = True
        self._msg("Terminez la connexion dans le navigateur, puis revenez ici…")
        essais = [0]

        def regarder(_dt):
            if not self._attente_google:
                return False
            essais[0] += 1
            if essais[0] > 90:       # ~3 minutes
                self._attente_google = False
                self._msg("Délai dépassé, réessayez.", erreur=True)
                return False
            en_arriere_plan(lambda: self.cl.google_attendre(etat), fini, lambda _e: None)
            return True

        def fini(u):
            if u:
                self._attente_google = False
                Clock.unschedule(regarder)
                self._connecte()
        Clock.schedule_interval(regarder, 2)

    def _sauvegarder(self):
        from parametres_omnimath import charger_parametres_app
        self._occupe("Sauvegarde…")
        en_arriere_plan(lambda: self.cl.sync_envoyer("reglages", charger_parametres_app()),
                        lambda _j: self._msg("Réglages sauvegardés en ligne."), self._echec)

    def _restaurer(self):
        self._occupe("Restauration…")

        def ok(j):
            from parametres_omnimath import sauvegarder_parametres_app
            sauvegarder_parametres_app(j["contenu"])
            self._msg("Réglages restaurés. Redémarrez l'application pour tout appliquer.")
        en_arriere_plan(lambda: self.cl.sync_recevoir("reglages"), ok, self._echec)

    def _deconnecter(self):
        en_arriere_plan(self.cl.deconnexion, lambda _r: self._aller("accueil"), self._echec)


def ouvrir_compte(dossier=None):
    if dossier is None:
        from parametres_omnimath import dossier_donnees
        dossier = str(dossier_donnees())
    FenetreCompte(dossier).open()
