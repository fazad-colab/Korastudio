"""Accords de KoraStudio : textes (copiés de https://fazad-colab.github.io/Omnimath.dev/documents.html)
et enregistrement de l'acceptation de l'utilisateur.

Pour exiger une nouvelle acceptation après une modification des documents : changer ACCORDS_VERSION
(on y met la date « Dernière mise à jour » du site). Sans interface graphique : testable seul.
"""
import json
import os
import time
from pathlib import Path

ACCORDS_VERSION = "2026-12-26"
URL_DOCUMENTS = "https://fazad-colab.github.io/Omnimath.dev/documents.html"
CONTACT = "Omnimath.dev@gmail.com"
_FICHIER = "accords_korastudio.json"

# ("h", titre de section) / ("p", paragraphe) / ("li", puce)
DOCUMENTS = [
    {
        "id": "cgu", "court": "Conditions d'utilisation",
        "titre": "Conditions Générales d'Utilisation — KoraStudio",
        "url": "https://fazad-colab.github.io/Omnimath.dev/korastudio-cgu.html",
        "maj": "26 décembre 2026",
        "corps": [
            ("p", "Éditeur : Omnimath (Omnimath.dev). Développement et administration : fazad-colab. "
                  "Contact : Omnimath.dev@gmail.com."),
            ("p", "L'installation et l'utilisation de KoraStudio impliquent l'acceptation pleine et entière des "
                  "présentes Conditions Générales d'Utilisation."),
            ("h", "1. Objet de l'application"),
            ("p", "KoraStudio est un atelier numérique et éducatif permettant notamment :"),
            ("li", "La numérisation fidèle de documents et la reconnaissance d'écriture mathématique."),
            ("li", "La création, l'organisation et l'exportation de fiches de révision, documents PDF et fichiers "
                   "multimédias."),
            ("li", "La lecture vocale de textes et le partage de ressources pédagogiques."),
            ("h", "2. Propriété des contenus de l'utilisateur"),
            ("li", "Vous conservez l'entière propriété intellectuelle et la responsabilité des documents, images, "
                   "textes et fichiers que vous importez, numérisez ou créez."),
            ("li", "Vous vous engagez à ne pas utiliser l'application pour numériser, reproduire ou diffuser des "
                   "contenus illicites ou portant atteinte aux droits d'auteur de tiers."),
            ("h", "3. Propriété intellectuelle de KoraStudio"),
            ("p", "Le code source, le moteur, l'interface, les icônes, les polices sous licence et l'identité "
                  "visuelle de KoraStudio et Omnimath.dev sont la propriété exclusive de fazad-colab (sous réserve "
                  "des licences open source des bibliothèques tierces, détaillées dans le fichier License). Toute "
                  "décompilation, copie non autorisée ou redistribution commerciale est interdite."),
            ("h", "4. Sauvegarde et limitation de responsabilité"),
            ("li", "Des outils de classement et une corbeille interne aident à éviter les suppressions accidentelles. "
                   "Il vous appartient toutefois de sauvegarder vos documents importants."),
            ("li", "Omnimath.dev ne saurait être tenu responsable d'une perte de données due à une désinstallation, "
                   "une panne de l'appareil ou une mauvaise manipulation."),
            ("h", "5. Droit applicable"),
            ("p", "Les présentes CGU sont régies par le droit de l'Union des Comores. En cas de litige, une solution "
                  "amiable sera recherchée avant toute saisine des juridictions compétentes de Moroni."),
        ],
    },
    {
        "id": "confidentialite", "court": "Politique de confidentialité",
        "titre": "Politique de Confidentialité — KoraStudio",
        "url": "https://fazad-colab.github.io/Omnimath.dev/korastudio-confidentialite.html",
        "maj": "26 décembre 2026",
        "corps": [
            ("p", "Éditeur : Omnimath (Omnimath.dev). Développé par fazad-colab. Contact : Omnimath.dev@gmail.com."),
            ("h", "1. Cadre juridique"),
            ("p", "Le traitement des données personnelles respecte la Loi n° 14-029/AU du 26 juin 2014 portant "
                  "protection des données à caractère personnel en Union des Comores, ainsi que les règles de "
                  "confidentialité de Google Play."),
            ("h", "2. Données et fichiers traités"),
            ("li", "Compte et profil : identifiants de connexion, nom, adresse e-mail, identifiant d'appareil et "
                   "paramètres nécessaires à l'authentification et à la synchronisation."),
            ("li", "Documents et médias : images numérisées, documents importés, PDF générés, fiches de révision, "
                   "audio et vidéo traités localement, éléments de la corbeille."),
            ("li", "Reconnaissance mathématique et synthèse vocale : textes et formules analysés pour la "
                   "numérisation et la lecture à voix haute."),
            ("li", "Données techniques : version de l'application, journaux techniques et vérification des mises à jour."),
            ("h", "3. Traitement local et services en ligne"),
            ("li", "La conversion, le multimédia (FFmpeg), la génération de PDF, la lecture vocale et la "
                   "bibliothèque fonctionnent sur votre appareil."),
            ("li", "La connexion en ligne sert au compte, aux mises à jour et aux partages ou invitations que vous "
                   "lancez. Le serveur est hébergé sur PythonAnywhere."),
            ("h", "4. Autorisations et accès Android"),
            ("li", "Appareil photo : KoraStudio ouvre l'application photo du téléphone pour numériser vos documents."),
            ("li", "Stockage et médias, dont l'accès à tous les fichiers : pour importer vos fichiers, enregistrer "
                   "vos exports et gérer votre bibliothèque."),
            ("li", "Internet : compte, synchronisation et mises à jour."),
            ("li", "Maintien en éveil : pour que les traitements longs ne soient pas interrompus."),
            ("h", "5. Non-partage"),
            ("p", "Vos documents vous appartiennent. Omnimath.dev et fazad-colab ne vendent, ne louent et "
                  "n'exploitent jamais leur contenu à des fins publicitaires ou commerciales."),
            ("h", "6. Conservation et suppression"),
            ("p", "Vos fichiers locaux restent sous votre contrôle, avec une corbeille pour les restaurer ou les "
                  "supprimer. Pour l'accès, la rectification ou la suppression de votre compte et de vos données, "
                  "écrivez à Omnimath.dev@gmail.com."),
        ],
    },
    {
        "id": "securite", "court": "Politique de sécurité",
        "titre": "Politique de Sécurité — KoraStudio",
        "url": "https://fazad-colab.github.io/Omnimath.dev/korastudio-securite.html",
        "maj": "26 décembre 2026",
        "corps": [
            ("p", "Éditeur : Omnimath (Omnimath.dev). Administrateur unique : fazad-colab. Contact sécurité : "
                  "Omnimath.dev@gmail.com."),
            ("h", "1. Communications réseau"),
            ("li", "Les communications entre KoraStudio et ses serveurs (authentification, vérification de version, "
                   "échanges en ligne) sont chiffrées via HTTPS / TLS."),
            ("h", "2. Fichiers locaux"),
            ("li", "Vos documents, numérisations et exports sont enregistrés sur votre appareil. Les exports placés "
                   "dans les dossiers partagés (par exemple Téléchargements) peuvent être lus par d'autres "
                   "applications autorisées."),
            ("li", "Le traitement multimédia et documentaire (PDF, FFmpeg, reconnaissance manuscrite) s'exécute "
                   "localement."),
            ("h", "3. Comptes et administration"),
            ("li", "Les mots de passe ne sont jamais conservés en clair."),
            ("li", "Le serveur et son administration sont gérés exclusivement par fazad-colab, avec un contrôle "
                   "d'accès strict."),
            ("h", "4. Signalement de vulnérabilité"),
            ("p", "Signalez toute faille ou dysfonctionnement critique, de manière confidentielle, à "
                  "Omnimath.dev@gmail.com."),
        ],
    },
    {
        "id": "accord", "court": "Accord de confidentialité",
        "titre": "Accord de confidentialité et de non-divulgation — KoraStudio",
        "url": "https://fazad-colab.github.io/Omnimath.dev/korastudio-accord.html",
        "maj": "26 décembre 2026",
        "corps": [
            ("p", "Entre les soussignés : fazad-colab, fondateur, développeur unique et administrateur exclusif "
                  "d'Omnimath (Omnimath.dev) et du logiciel KoraStudio, domicilié à Moroni, Union des Comores, "
                  "joignable à Omnimath.dev@gmail.com, ci-après « l'Éditeur » ou « la Partie Divulgatrice », "
                  "d'une part,"),
            ("p", "Et : le Destinataire (testeur bêta / partenaire / conseiller), d'autre part."),
            ("h", "Article 1 — Objet de l'accord"),
            ("p", "L'Éditeur est l'auteur, le propriétaire exclusif et l'unique administrateur de l'application "
                  "KoraStudio et de son moteur logiciel. Dans le cadre d'un bêta-test, d'une présentation technique "
                  "ou d'un partenariat, il communique au Destinataire des informations strictement confidentielles. "
                  "Le présent accord fixe les règles de leur protection et de leur non-divulgation."),
            ("h", "Article 2 — Informations confidentielles"),
            ("p", "Sont strictement confidentielles toutes les informations transmises par fazad-colab ou "
                  "Omnimath.dev, notamment :"),
            ("li", "Les versions non publiées de KoraStudio (fichiers APK, fonctionnalités en développement, "
                   "interfaces)."),
            ("li", "Le moteur KoraStudio, les algorithmes de numérisation fidèle, de reconnaissance mathématique "
                   "manuscrite, de traitement PDF/média et l'architecture logicielle."),
            ("li", "Les paramètres internes, accès serveurs, fichiers de configuration et stratégies de déploiement."),
            ("h", "Article 3 — Engagements du Destinataire"),
            ("li", "Garder le secret absolu : ne divulguer, publier ou transférer aucune information confidentielle "
                   "à un tiers (y compris sur Internet ou les réseaux sociaux) sans autorisation écrite préalable "
                   "de fazad-colab."),
            ("li", "Usage exclusif : utiliser ces informations uniquement dans le cadre de l'article 1."),
            ("li", "Rétro-ingénierie interdite : ne pas copier, extraire, décompiler ni tenter d'accéder au code "
                   "source ou aux serveurs."),
            ("h", "Article 4 — Propriété intellectuelle et restitution"),
            ("p", "fazad-colab (Omnimath.dev) demeure l'unique propriétaire du projet KoraStudio. À la fin du test "
                  "ou sur simple demande, le Destinataire supprime immédiatement tous les APK, captures d'écran et "
                  "documents liés aux informations confidentielles."),
            ("h", "Article 5 — Durée et droit applicable"),
            ("p", "L'accord prend effet à sa signature et reste valable cinq (5) ans. Il est régi par le droit de "
                  "l'Union des Comores, sous la compétence des juridictions de Moroni."),
        ],
    },
]


def document(ident):
    return next(d for d in DOCUMENTS if d["id"] == ident)


def vers_markup(doc, escape):
    """Texte du document au format de Label(markup=True). escape = kivy.utils.escape_markup."""
    lignes = []
    for genre, texte in doc["corps"]:
        t = escape(texte)
        if genre == "h":
            lignes.append(f"\n[b][size=16sp]{t}[/size][/b]")
        elif genre == "li":
            lignes.append(f"•  {t}")
        else:
            lignes.append(t)
    lignes.append(f"\n[color=9a95b5]Dernière mise à jour : {escape(doc['maj'])}[/color]")
    return "\n".join(lignes)


# --------------------------------------------------------------------------- acceptation
def _chemin(dossier):
    return Path(dossier) / _FICHIER


def lire_acceptation(dossier):
    """Dictionnaire enregistré, ou None."""
    try:
        data = json.loads(_chemin(dossier).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def accords_valides(dossier):
    """Vrai seulement si TOUS les documents de la version actuelle ont été acceptés."""
    a = lire_acceptation(dossier)
    if not a or a.get("version") != ACCORDS_VERSION:
        return False
    return set(a.get("documents", [])) >= {d["id"] for d in DOCUMENTS}


def enregistrer_acceptation(dossier, ids=None, version_app=""):
    ids = list(ids) if ids is not None else [d["id"] for d in DOCUMENTS]
    if set(ids) < {d["id"] for d in DOCUMENTS}:
        raise ValueError("tous les documents doivent être acceptés")
    contenu = {"version": ACCORDS_VERSION, "documents": ids, "application": str(version_app),
               "date": time.strftime("%Y-%m-%d %H:%M:%S")}
    p = _chemin(dossier)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(contenu, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)             # écriture atomique : jamais de fichier à moitié écrit
    return contenu


def retirer_acceptation(dossier):
    try:
        _chemin(dossier).unlink()
    except FileNotFoundError:
        pass
