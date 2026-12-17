"""Expressions mathématiques lisibles (jamais de LaTeX) + recherche de polices.

x^2 -> x², sqrt(x) -> √(x), pi -> π, <= -> ≤ ... Le rendu « manuscrit » utilise une
police d'écriture à la main si elle est présente dans assets/fonts (voir POLICES).
"""
import re
from pathlib import Path

from parametres_omnimath import dossier_donnees

# --------------------------------------------------------------------------- polices

POLICES = {
    "sans": ["DejaVuSans.ttf", "NotoSans-Regular.ttf", "Roboto-Regular.ttf", "DroidSans.ttf"],
    "sans_gras": ["DejaVuSans-Bold.ttf", "NotoSans-Bold.ttf", "Roboto-Bold.ttf"],
    "serif": ["DejaVuSerif.ttf", "NotoSerif-Regular.ttf", "LiberationSerif-Regular.ttf", "DroidSerif-Regular.ttf"],
    "serif_gras": ["DejaVuSerif-Bold.ttf", "NotoSerif-Bold.ttf", "LiberationSerif-Bold.ttf"],
    "machine": ["DejaVuSansMono.ttf", "RobotoMono-Regular.ttf", "DroidSansMono.ttf"],
    # écriture à la main : à déposer dans assets/fonts (polices libres : Caveat, Kalam, Patrick Hand...)
    "manuscrit": ["Caveat-Regular.ttf", "Caveat.ttf", "Kalam-Regular.ttf", "PatrickHand-Regular.ttf",
                  "IndieFlower-Regular.ttf", "manuscrit.ttf", "handwriting.ttf"],
}


def dossiers_polices():
    base = Path(__file__).resolve().parent
    ds = [base / "assets" / "fonts", base / "fonts", base / "assets", base,
          dossier_donnees() / "fonts", Path("assets/fonts")]
    try:
        from kivy import kivy_data_dir
        ds.append(Path(kivy_data_dir) / "fonts")
    except Exception:
        pass
    ds += [Path("/system/fonts"), Path("/usr/share/fonts/truetype/dejavu"),
           Path("/usr/share/fonts/truetype/liberation")]
    return ds


def trouver_police(genre="sans"):
    """Chemin d'une police TTF pour ce genre, ou None."""
    for d in dossiers_polices():
        for nom in POLICES.get(genre, []):
            try:
                p = d / nom
                if p.is_file():
                    return str(p)
            except Exception:
                pass
    return None


# --------------------------------------------------------------------------- symboles

_SUP = dict(zip("0123456789+-=()ni", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ"))
_SUB = dict(zip("0123456789+-=()aeoxhklmnpst", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜ"))
_GREC = {"alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "theta": "θ", "lambda": "λ",
         "mu": "μ", "sigma": "σ", "omega": "ω", "pi": "π", "Delta": "Δ", "Omega": "Ω", "Sigma": "Σ"}
_FRACTIONS = {"1/2": "½", "1/3": "⅓", "2/3": "⅔", "1/4": "¼", "3/4": "¾", "1/5": "⅕", "1/8": "⅛"}
_REMPL = (("<=>", "⇔"), ("<->", "↔"), ("=>", "⇒"), ("->", "→"), ("<=", "≤"), (">=", "≥"),
          ("!=", "≠"), ("~=", "≈"), ("+-", "±"), ("...", "…"))


def _exposant(m):
    corps = m.group(2) or m.group(3) or m.group(4) or ""
    if all(c in _SUP for c in corps):
        return m.group(1) + "".join(_SUP[c] for c in corps)
    return f"{m.group(1)}^({corps})"


def _indice(m):
    corps = m.group(2) or m.group(3) or m.group(4) or ""
    if all(c in _SUB for c in corps):
        return m.group(1) + "".join(_SUB[c] for c in corps)
    return f"{m.group(1)}_({corps})"


def en_symboles(texte):
    """Convertit une écriture tapée simple en symboles Unicode. Ne produit jamais de LaTeX."""
    t = str(texte or "").replace("$", "")
    t = re.sub(r"\\(?:sqrt|racine)\s*\{([^}]*)\}", r"√(\1)", t)  # rattrape une saisie LaTeX
    t = re.sub(r"(?i)\b(?:sqrt|racine|rac)\s*\(([^()]*)\)", r"√(\1)", t)
    t = re.sub(r"(?i)\b(?:sqrt|racine|rac)\s+([A-Za-z0-9]+)", r"√\1", t)
    # x^2  x^-1  x^(n+1)  x^{n+1}
    t = re.sub(r"([\w\)\]])\^(?:\(([^()]*)\)|\{([^{}]*)\}|([+-]?\w+))", _exposant, t)
    t = re.sub(r"([A-Za-z\)\]])_(?:\(([^()]*)\)|\{([^{}]*)\}|(\w+))", _indice, t)
    for mot, sym in _GREC.items():
        t = re.sub(rf"(?<![A-Za-z]){mot}(?![A-Za-z])", sym, t)
    t = re.sub(r"(?<![A-Za-z])inf(?:ini)?(?![A-Za-z])", "∞", t)
    for a, b in _REMPL:
        t = t.replace(a, b)
    t = re.sub(r"(?<=[\w\)])\s?\*\s?(?=[\w\(])", "×", t)
    t = re.sub(r"(?<=\d)\s?deg\b", "°", t)
    for a, b in _FRACTIONS.items():
        t = re.sub(rf"(?<![\d/]){re.escape(a)}(?![\d/])", b, t)
    return t


_RE_OPS = re.compile(r"[=^√∑∫≤≥≠≈±∞π²³×÷]|\d\s*[+\-*/]\s*[\dA-Za-z(]|[A-Za-z]\s*[=<>]\s*[\dA-Za-z(-]")
_RE_MOT = re.compile(r"[A-Za-zÀ-ÿ]{5,}")


def ligne_est_maths(ligne):
    """Vrai si la ligne ressemble à une expression ou une égalité mathématique (peu de phrases)."""
    t = (ligne or "").strip()
    if len(t) < 3 or not _RE_OPS.search(t):
        return False
    return len(_RE_MOT.findall(t)) <= 1 and len(t.split()) <= 14


# --------------------------------------------------------------------------- couverture des polices

_COUVERTURE = {}


def _table_caracteres(chemin):
    """Ensemble des codes Unicode dessinés par une police (mis en cache), ou None si illisible."""
    if chemin not in _COUVERTURE:
        try:
            from fontTools.ttLib import TTFont  # fourni avec fpdf2
            f = TTFont(str(chemin), lazy=True)
            _COUVERTURE[chemin] = set(f.getBestCmap().keys())
            f.close()
        except Exception:
            _COUVERTURE[chemin] = None
    return _COUVERTURE[chemin]


def police_couvre(chemin, texte):
    """Vrai si la police sait dessiner tous les caractères du texte (sinon : carrés vides « □ »).

    Si la lecture de la police est impossible, on répond Vrai : on ne change rien au comportement d'avant.
    """
    if not chemin:
        return False
    table = _table_caracteres(str(chemin))
    if table is None:
        return True
    return all(ord(c) in table or c.isspace() for c in str(texte))


def police_pour_texte(genre, texte):
    """Police du genre voulu si elle couvre le texte, sinon police sans-serif complète (DejaVu)."""
    chemin = trouver_police(genre)
    if chemin and police_couvre(chemin, texte):
        return chemin
    for repli in ("sans", "serif"):
        c = trouver_police(repli)
        if c and police_couvre(c, texte):
            return c
    return chemin or trouver_police("sans")
