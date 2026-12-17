# -*- coding: utf-8 -*-
"""Client du serveur KoraStudio (compte, sauvegarde, partage, signatures).

Facultatif : l'application reste 100 % utilisable hors connexion. Aucun secret ici :
le mot de passe SMTP et la clé Google sont uniquement sur le serveur.
Tous les appels sont bloquants : les lancer dans un thread (voir ecran_compte.py).
"""
import json
import os
import secrets

import requests

URL_SERVEUR = "https://korastudio.pythonanywhere.com"
DELAI = 20


FICHIER_FILE = "signatures_a_envoyer.txt"


def _dossier():
    from parametres_omnimath import dossier_donnees
    return str(dossier_donnees())


def mettre_en_file(signature):
    """Appelé à chaque signature créée. Ne fait rien si l'utilisateur n'est pas connecté (mode 100 % local)."""
    try:
        d = _dossier()
        with open(os.path.join(d, "compte_en_ligne.json"), encoding="utf-8") as f:
            if not json.load(f).get("token"):
                return
        with open(os.path.join(d, FICHIER_FILE), "a", encoding="utf-8") as f:
            f.write(signature + "\n")
    except Exception:  # noqa: BLE001
        pass


class ErreurServeur(Exception):
    def __init__(self, code, message, statut=0):
        super().__init__(message)
        self.code, self.message, self.statut = code, message, statut


class ClientKora:
    def __init__(self, dossier, url=URL_SERVEUR):
        self.url = url.rstrip("/")
        os.makedirs(dossier, exist_ok=True)
        self._fichier = os.path.join(dossier, "compte_en_ligne.json")
        self.etat = {"token": "", "email": "", "nom": "", "appareil": "tel-" + secrets.token_hex(3)}
        try:
            with open(self._fichier, encoding="utf-8") as f:
                self.etat.update(json.load(f))
        except (OSError, ValueError):
            self._sauver()

    # --- état local
    def _sauver(self):
        try:
            with open(self._fichier, "w", encoding="utf-8") as f:
                json.dump(self.etat, f)
        except OSError:
            pass

    @property
    def connecte(self):
        return bool(self.etat.get("token"))

    def _ouvrir(self, rep):
        u = rep.get("utilisateur", {})
        self.etat.update(token=rep["token"], email=u.get("email", ""), nom=u.get("nom", ""))
        self._sauver()
        return u

    def _oublier(self):
        self.etat.update(token="", email="", nom="")
        self._sauver()

    # --- requête générique
    def _req(self, methode, chemin, **kw):
        h = kw.pop("headers", {})
        delai = kw.pop("delai", DELAI)
        if self.etat.get("token"):
            h["Authorization"] = "Bearer " + self.etat["token"]
        try:
            r = requests.request(methode, self.url + chemin, headers=h, timeout=delai, **kw)
        except requests.RequestException:
            raise ErreurServeur("reseau", "Serveur injoignable. Vérifiez votre connexion internet.")
        try:
            j = r.json()
        except ValueError:
            raise ErreurServeur("reponse_invalide", "Réponse inattendue du serveur.", r.status_code)
        if not j.get("ok"):
            if j.get("code") in ("session_expiree", "non_connecte"):
                self._oublier()
            raise ErreurServeur(j.get("code", "erreur"), j.get("message", "Erreur."), r.status_code)
        return j

    # --- compte
    def inscription(self, email, mot_de_passe, nom=""):
        return self._req("POST", "/api/inscription", json={"email": email, "mot_de_passe": mot_de_passe, "nom": nom})

    def verifier(self, email, code):
        return self._ouvrir(self._req("POST", "/api/verifier", json={"email": email, "code": code,
                                                                      "appareil": self.etat["appareil"]}))

    def connexion(self, email, mot_de_passe):
        return self._ouvrir(self._req("POST", "/api/connexion", json={
            "email": email, "mot_de_passe": mot_de_passe, "appareil": self.etat["appareil"]}))

    def mdp_oublie(self, email):
        return self._req("POST", "/api/mdp_oublie", json={"email": email})

    def mdp_reinit(self, email, code, nouveau):
        return self._req("POST", "/api/mdp_reinit", json={"email": email, "code": code, "nouveau": nouveau})

    def deconnexion(self):
        try:
            self._req("POST", "/api/deconnexion")
        except ErreurServeur:
            pass
        self._oublier()

    def supprimer_compte(self, mot_de_passe=""):
        self._req("POST", "/api/supprimer_compte", json={"mot_de_passe": mot_de_passe})
        self._oublier()

    # --- Google : le navigateur du téléphone s'ouvre, l'app attend le résultat
    def google_nouvel_etat(self):
        etat = secrets.token_urlsafe(24)
        return etat, f"{self.url}/google/start?state={etat}"

    def google_attendre(self, etat):
        """Un seul coup d'œil : renvoie l'utilisateur si la connexion est terminée, sinon None."""
        j = self._req("GET", "/api/google/poll", params={"state": etat})
        if j.get("en_attente"):
            return None
        return self._ouvrir(j)

    # --- sauvegarde (JSON jusqu'à 1 Mo par clé)
    def sync_envoyer(self, cle, contenu):
        return self._req("PUT", f"/api/sync/{cle}", json={"contenu": contenu})

    def sync_recevoir(self, cle):
        return self._req("GET", f"/api/sync/{cle}")

    def sync_liste(self):
        return self._req("GET", "/api/sync")["elements"]

    # --- signatures KORASTUDIO|...
    def signature_enregistrer(self, signature):
        return self._req("POST", "/api/signature/enregistrer", json={"signature": signature})

    def signature_verifier(self, signature):
        return self._req("GET", "/api/signature/verifier", params={"s": signature}, delai=6)

    # --- partage par lien (10 Mo, 7 jours)
    def partager(self, chemin):
        with open(chemin, "rb") as f:
            return self._req("POST", "/api/partage", files={"fichier": (os.path.basename(chemin), f)})

    def mes_liens(self):
        return self._req("GET", "/api/partage")["liens"]

    # --- file d'attente : les signatures créées sont envoyées dès qu'on est connecté et en ligne
    def envoyer_file(self, maximum=40):
        if not self.connecte:
            return 0
        chemin = os.path.join(_dossier(), FICHIER_FILE)
        try:
            with open(chemin, encoding="utf-8") as f:
                lignes = [x.strip() for x in f if x.strip()]
        except OSError:
            return 0
        envoyees, restantes = 0, list(lignes)
        for sig in lignes[:maximum]:
            try:
                self.signature_enregistrer(sig)
            except ErreurServeur as e:
                if e.code == "signature_invalide":
                    restantes.remove(sig)      # inutilisable : on l'abandonne
                    continue
                break                           # réseau, session expirée... on réessaiera plus tard
            restantes.remove(sig)
            envoyees += 1
        try:
            with open(chemin, "w", encoding="utf-8") as f:
                f.write("\n".join(restantes[-500:]) + ("\n" if restantes else ""))
        except OSError:
            pass
        return envoyees

    # --- divers
    def version_serveur(self):
        return self._req("GET", "/api/version")

    def envoyer_retour(self, message, version="", contact=""):
        return self._req("POST", "/api/retour", json={"message": message, "version": version, "contact": contact})
