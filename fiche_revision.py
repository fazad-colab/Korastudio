"""Passerelle vers Arène des Maths : transforme un cours scanné en fiche de révision.

Repère les définitions, propriétés, théorèmes, exemples, méthodes et formules dans le texte lu
(hors ligne, sans IA : mots-clés et forme des lignes). Produit une fiche claire et des cartes de
révision (recto / verso) enregistrées en JSON, que l'application Arène des Maths pourra importer.
"""
import json
import re
import unicodedata
from pathlib import Path

from maths_manuscrit import en_symboles, ligne_est_maths

SECTIONS = [
    ("Définitions", ("definition", "def")),
    ("Propriétés et théorèmes", ("propriete", "theoreme", "proposition", "corollaire", "lemme", "regle")),
    ("Méthodes", ("methode", "technique", "astuce", "rappel")),
    ("Exemples", ("exemple", "application")),
    ("Exercices", ("exercice", "probleme", "question")),
    ("À retenir", ("remarque", "attention", "a retenir", "retenir", "notation")),
]
_RE_DEBUT = re.compile(r"^\s*(?:[-•*]\s*)?([A-Za-zÀ-ÿ' ]{3,22}?)\s*(?:n°\s*)?\d*\s*[:.)\-–]\s*(.*)$")


def _joli(t):
    """Symboles seulement sur les morceaux « mathématiques » : « l'infini » reste en toutes lettres."""
    return " ".join(en_symboles(m) if re.search(r"[\^_*]|<=|>=|!=|->|sqrt", m) else m for m in str(t).split(" "))


def _sans_accent(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def _section_de(ligne):
    """(titre_section, reste_de_la_ligne) si la ligne ouvre un bloc, sinon None."""
    m = _RE_DEBUT.match(ligne)
    if not m:
        mot = _sans_accent(ligne.strip().split(" ")[0] if ligne.strip() else "")
        m2 = re.match(r"^([A-Za-zÀ-ÿ]+)\s*(?:n°)?\s*\d*\s*(.*)$", ligne.strip())
        if not m2:
            return None
        cle, reste = _sans_accent(m2.group(1)), m2.group(2)
    else:
        cle, reste = _sans_accent(m.group(1).strip()), m.group(2)
    for titre, mots in SECTIONS:
        if any(cle == mot or cle.startswith(mot) for mot in mots):
            return titre, reste or ""
    return None


def analyser(texte, maxi_lignes_bloc=8):
    """Retourne {section: [blocs]} et la liste des formules repérées."""
    blocs = {t: [] for t, _ in SECTIONS}
    formules, courant, lignes_bloc = [], None, 0
    for brute in str(texte or "").splitlines():
        ligne = brute.strip()
        if not ligne:
            courant = None
            continue
        debut = _section_de(ligne)
        if debut:
            titre, reste = debut
            blocs[titre].append(ligne if not reste else ligne)
            courant, lignes_bloc = titre, 1
        elif courant and lignes_bloc < maxi_lignes_bloc:
            blocs[courant][-1] += " " + ligne
            lignes_bloc += 1
        if ligne_est_maths(ligne):
            f = en_symboles(ligne)
            if f not in formules:
                formules.append(f)
    return blocs, formules


def construire_fiche(titre, texte):
    """Retourne (texte_de_la_fiche, cartes, statistiques)."""
    blocs, formules = analyser(texte)
    sorties = [f"Fiche de révision : {titre}".strip(), ""]
    cartes, n_blocs = [], 0
    for section, _mots in SECTIONS:
        if not blocs[section]:
            continue
        sorties.append(section)
        for b in blocs[section]:
            sorties.append("- " + _joli(b))
            n_blocs += 1
            if section in ("Définitions", "Propriétés et théorèmes"):
                mots = re.split(r"[:.]", b, maxsplit=1)
                recto = (mots[0] if len(mots) > 1 and len(mots[0]) < 60 else " ".join(b.split()[:8])).strip()
                cartes.append({"type": section, "recto": recto, "verso": _joli(b)})
        sorties.append("")
    if formules:
        sorties.append("Formules repérées")
        sorties += ["- " + f for f in formules[:40]]
        sorties.append("")
        for f in formules[:20]:
            cartes.append({"type": "Formule", "recto": "Formule à retenir", "verso": f})
    if n_blocs == 0 and not formules:
        sorties += ["Aucune définition ni formule repérée dans ce document.",
                    "Astuce : les cours qui commencent leurs paragraphes par « Définition : », « Propriété : » "
                    "ou « Exemple : » donnent les meilleures fiches."]
    return "\n".join(sorties), cartes, {"blocs": n_blocs, "formules": len(formules), "cartes": len(cartes)}


def ecrire_cartes(cartes, chemin_pdf):
    """Écrit le JSON des cartes à côté du PDF de la fiche. Retourne son chemin ou None."""
    if not cartes:
        return None
    p = Path(str(chemin_pdf)).with_suffix(".cartes.json")
    try:
        p.write_text(json.dumps({"schema": 1, "source": "KoraStudio", "cartes": cartes},
                                ensure_ascii=False, indent=1), encoding="utf-8")
        return str(p)
    except Exception:
        return None
